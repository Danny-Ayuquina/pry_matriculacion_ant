"use strict";

const elemento = (id) => document.getElementById(id);
const estadosPago = { pendiente: "Pago pendiente", sin_deuda: "Sin valores pendientes", confirmado: "Pago confirmado" };
const estadosRTV = { pendiente: "Pendiente", aprobada: "Aprobada", rechazada: "Rechazada" };
const usd = new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD" });
const horaEcuador = new Intl.DateTimeFormat("es-EC", {
    timeZone: "America/Guayaquil", dateStyle: "medium", timeStyle: "short"
});

function nodo(etiqueta, texto) {
    const nuevo = document.createElement(etiqueta);
    nuevo.textContent = texto;
    return nuevo;
}

function mensaje(destino, texto, error = false) {
    const salida = elemento(destino);
    salida.classList.toggle("resultado-error", error);
    salida.replaceChildren(nodo("p", texto));
}

function ficha(destino, pares) {
    const lista = document.createElement("dl");
    for (const [nombre, valor] of pares) {
        lista.append(nodo("dt", nombre), nodo("dd", valor));
    }
    const salida = elemento(destino);
    salida.classList.remove("resultado-error");
    salida.replaceChildren(lista);
}

function escuchar(id, evento, destino, ejecutar) {
    elemento(id)?.addEventListener(evento, async (e) => {
        e.preventDefault();
        try {
            await ejecutar(e);
        } catch (error) {
            mensaje(destino, error.message, true);
        }
    });
}

async function api(ruta, { datos, clave, ausente = false } = {}) {
    const headers = { Accept: "application/json" };
    const opciones = { headers, credentials: "same-origin", cache: "no-store" };
    if (datos !== undefined) {
        const token = document.querySelector("input[name=csrfmiddlewaretoken]");
        if (!token) throw new Error("Vuelve a iniciar sesión para continuar.");
        headers["X-CSRFToken"] = token.value;
        if (clave) headers["Idempotency-Key"] = clave;
        opciones.method = "POST";
        opciones.body = new URLSearchParams(datos);
    }
    const respuesta = await fetch(ruta, opciones);
    if (respuesta.status === 404 && ausente) return null;
    const json = await respuesta.json().catch(() => null);
    if (!respuesta.ok || json === null) {
        const mensaje = respuesta.status === 401
            ? "Tu sesión terminó. Vuelve a ingresar al portal."
            : "No se pudo completar la solicitud.";
        throw new Error(json?.error || mensaje);
    }
    return json;
}

function valorRequerido(id, aviso) {
    const valor = elemento(id).value.trim();
    if (!valor) throw new Error(aviso);
    return valor;
}

function rutaTramite(id, operacion) {
    return `/tramites/${encodeURIComponent(id)}/${operacion}/`;
}

function mostrarRTV(destino, rtv) {
    ficha(destino, [
        ["Resultado", estadosRTV[rtv.resultado] || rtv.resultado],
        ["Próximo paso", rtv.requiere_nueva_revision ? "Solicitar una nueva revisión" : "Según el estado del trámite"],
        ...(rtv.observaciones?.length ? [["Observaciones", rtv.observaciones.join(" · ")]] : [])
    ]);
}

function mostrarDocumento(destino, documento) {
    ficha(destino, [
        ["Referencia", documento.referencia],
        ["Vehículo", documento.placa],
        ["Período", documento.periodo],
        ["Emitido", horaEcuador.format(new Date(documento.emitido_en))],
        ["Validez", documento.leyenda]
    ]);
}

escuchar("buscar-placa", "submit", "resultado-placa", async (e) => {
    const { value: placa } = elemento("placa-publica");
    const vehiculo = await api(`${e.currentTarget.getAttribute("action")}?placa=${encodeURIComponent(placa.trim())}`);
    ficha("resultado-placa", [
        ["Marca", vehiculo.marca], ["Modelo", vehiculo.modelo], ["Año", vehiculo.anio],
        ["Clase", vehiculo.clase], ["Vigencia", vehiculo.vigencia]
    ]);
});

if (elemento("panel-titular")) {
    const selector = elemento("tramite-titular");
    const botonPago = elemento("confirmar-pago");
    const botonHorarios = elemento("buscar-horarios");
    const botonTurno = elemento("confirmar-turno");
    const horas = elemento("hora-turno");
    const clavesPago = new Map();

    function limpiarHorarios() {
        horas.replaceChildren(new Option("Busca los horarios de la fecha", ""));
        horas.disabled = true;
        botonTurno.disabled = true;
        elemento("resultado-horarios").replaceChildren();
    }

    async function actualizarTramite() {
        const id = selector.value;
        botonPago.disabled = true;
        botonHorarios.disabled = true;
        limpiarHorarios();
        for (const [destino, texto] of [
            ["estado-pago", "Selecciona un trámite para ver sus valores."],
            ["estado-turno", "Selecciona un trámite para consultar su turno."],
            ["estado-rtv", "Selecciona un trámite para consultar su RTV."],
            ["estado-documento", "El comprobante aparece cuando un Emisor finaliza el trámite."]
        ]) mensaje(destino, id ? "Consultando…" : texto);
        if (!id) return;

        const [valores, turno, rtv, documento] = await Promise.all([
            api(rutaTramite(id, "valores")),
            api(rutaTramite(id, "turno"), { ausente: true }),
            api(rutaTramite(id, "rtv")),
            api(rutaTramite(id, "documento"), { ausente: true })
        ]);
        if (selector.value !== id) return;

        ficha("estado-pago", [
            ["Estado", estadosPago[valores.pago]],
            ...valores.valores.map(({ concepto, monto }) => [concepto, usd.format(Number(monto))]),
            ["Total del trámite", usd.format(Number(valores.total))]
        ]);
        botonPago.disabled = valores.pago !== "pendiente";
        botonHorarios.disabled = valores.pago === "pendiente" || Boolean(turno) || rtv.resultado !== "pendiente";
        if (turno) {
            ficha("estado-turno", [
                ["Centro", turno.centro], ["Horario", horaEcuador.format(new Date(turno.inicio_local))],
                ["Referencia", turno.turno_id]
            ]);
        } else {
            mensaje("estado-turno", valores.pago === "pendiente"
                ? "Confirma el pago simulado para habilitar la reserva."
                : "Este trámite aún no tiene un turno reservado.");
        }
        mostrarRTV("estado-rtv", rtv);
        if (documento) mostrarDocumento("estado-documento", documento);
        else mensaje("estado-documento", "Aún no se ha emitido el comprobante.");
    }

    escuchar("tramite-titular", "change", "resultado-tramite", actualizarTramite);
    escuchar("actualizar-tramite", "click", "resultado-tramite", actualizarTramite);
    escuchar("abrir-tramite", "submit", "resultado-tramite", async (e) => {
        const datos = new FormData(e.currentTarget);
        const tramite = await api(e.currentTarget.getAttribute("action"), { datos });
        if (![...selector.options].some((opcion) => opcion.value === tramite.tramite_id)) {
            selector.add(new Option(`${tramite.placa} · ${tramite.periodo} · ${tramite.tramite_id}`, tramite.tramite_id));
        }
        selector.value = tramite.tramite_id;
        mensaje("resultado-tramite", "Trámite seleccionado.");
        await actualizarTramite();
    });
    escuchar("confirmar-pago", "click", "resultado-tramite", async () => {
        const id = valorRequerido("tramite-titular", "Selecciona un trámite.");
        if (!clavesPago.has(id)) clavesPago.set(id, crypto.randomUUID());
        botonPago.disabled = true;
        try {
            await api(rutaTramite(id, "pago"), { datos: {}, clave: clavesPago.get(id) });
        } catch (error) {
            if (selector.value === id) botonPago.disabled = false;
            throw error;
        }
        mensaje("resultado-tramite", "Pago simulado confirmado.");
        await actualizarTramite();
    });

    for (const campo of ["fecha-turno", "centro-turno"]) {
        elemento(campo).addEventListener("change", limpiarHorarios);
    }
    horas.addEventListener("change", () => { botonTurno.disabled = !horas.value; });
    escuchar("buscar-horarios", "click", "resultado-horarios", async () => {
        const fecha = valorRequerido("fecha-turno", "Selecciona una fecha.");
        const centro = valorRequerido("centro-turno", "Selecciona el centro.");
        const id = selector.value;
        limpiarHorarios();
        const { horarios } = await api(`/centros/${encodeURIComponent(centro)}/horarios/?fecha=${encodeURIComponent(fecha)}`);
        if (selector.value !== id || elemento("fecha-turno").value !== fecha || elemento("centro-turno").value !== centro) return;
        const conCupo = horarios.filter(({ disponibles }) => disponibles > 0);
        horas.replaceChildren(new Option("Selecciona una hora", ""));
        for (const hora of conCupo) horas.add(new Option(`${hora.hora} · ${hora.disponibles} disponibles`, hora.hora));
        horas.disabled = conCupo.length === 0;
        mensaje("resultado-horarios", conCupo.length ? "Horarios disponibles para la fecha seleccionada." : "No hay cupos para esa fecha.");
    });
    escuchar("reservar-turno", "submit", "resultado-horarios", async (e) => {
        const id = valorRequerido("tramite-titular", "Selecciona un trámite.");
        valorRequerido("hora-turno", "Selecciona la hora de la reserva.");
        const datos = new FormData(e.currentTarget);
        botonTurno.disabled = true;
        try {
            await api(rutaTramite(id, "turno"), { datos });
        } catch (error) {
            botonTurno.disabled = !horas.value;
            throw error;
        }
        mensaje("resultado-tramite", "Turno reservado.");
        await actualizarTramite();
    });
}

const formRTV = elemento("registrar-rtv");
if (formRTV) {
    formRTV.addEventListener("change", () => {
        elemento("defectos-rtv").hidden = formRTV.elements.resultado.value !== "rechazada";
    });
    escuchar("registrar-rtv", "submit", "resultado-inspector", async (e) => {
        const turno = valorRequerido("turno-inspector", "Selecciona un turno.");
        const form = new FormData(e.currentTarget);
        const resultado = form.get("resultado");
        const defectos = resultado === "rechazada" ? form.getAll("defectos") : [];
        if (resultado === "rechazada" && !defectos.length) throw new Error("Selecciona al menos un defecto.");
        const rtv = await api(`/turnos/${encodeURIComponent(turno)}/rtv/`, {
            datos: { resultado, observaciones: defectos.join(",") }
        });
        mostrarRTV("resultado-inspector", await api(rutaTramite(rtv.tramite_id, "rtv")));
    });
    escuchar("consultar-rtv-inspector", "click", "resultado-inspector", async () => {
        valorRequerido("turno-inspector", "Selecciona un turno.");
        const tramite = elemento("turno-inspector").selectedOptions[0].dataset.tramite;
        mostrarRTV("resultado-inspector", await api(rutaTramite(tramite, "rtv")));
    });
}

escuchar("consultar-rtv-emisor", "click", "resultado-emisor", async () => {
    const id = valorRequerido("tramite-emisor", "Selecciona un trámite.");
    mostrarRTV("resultado-emisor", await api(rutaTramite(id, "rtv")));
});
escuchar("emitir-documento", "submit", "resultado-emisor", async () => {
    const id = valorRequerido("tramite-emisor", "Selecciona un trámite.");
    mostrarDocumento("resultado-emisor", await api(rutaTramite(id, "emision"), { datos: {} }));
});

escuchar("consultar-bitacora", "submit", "resultado-auditor", async () => {
    const id = valorRequerido("tramite-auditor", "Escribe el identificador del trámite.");
    const { eventos } = await api(rutaTramite(id, "bitacora"));
    if (!eventos.length) {
        mensaje("resultado-auditor", "Este trámite aún no tiene eventos previos.");
        return;
    }
    const tabla = document.createElement("table");
    tabla.append(nodo("caption", `Eventos de ${id}`));
    const encabezados = tabla.createTHead().insertRow();
    for (const titulo of ["Evento", "Actor interno", "Hora de Ecuador"]) {
        const celda = nodo("th", titulo);
        celda.scope = "col";
        encabezados.append(celda);
    }
    const cuerpo = tabla.createTBody();
    for (const evento of eventos) {
        const fila = cuerpo.insertRow();
        for (const valor of [
            evento.tipo.replaceAll("_", " "), evento.actor_id, horaEcuador.format(new Date(evento.ocurrido_en))
        ]) fila.append(nodo("td", valor));
    }
    const salida = elemento("resultado-auditor");
    salida.classList.remove("resultado-error");
    salida.replaceChildren(tabla);
});
