"use strict";

const elemento = (id) => document.getElementById(id);
const estadosPago = {
    pendiente: "Pago pendiente",
    sin_deuda: "Sin valores pendientes",
    confirmado: "Pago confirmado",
};
const estadosRTV = {
    pendiente: "Pendiente",
    aprobada: "Aprobada",
    rechazada: "Rechazada",
};
const usd = new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD" });
const horaEcuador = new Intl.DateTimeFormat("es-EC", {
    timeZone: "America/Guayaquil",
    dateStyle: "medium",
    timeStyle: "short",
});
const relojEcuadorFormato = new Intl.DateTimeFormat("es-EC", {
    timeZone: "America/Guayaquil",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
});

const nodoReloj = elemento("reloj-ecuador");
if (nodoReloj) {
    const actualizarReloj = () => {
        nodoReloj.textContent = `ECT ${relojEcuadorFormato.format(new Date())}`;
    };
    actualizarReloj();
    setInterval(actualizarReloj, 1000);
}

function nodo(etiqueta, texto, clase) {
    const nuevo = document.createElement(etiqueta);
    nuevo.textContent = texto;
    if (clase) nuevo.className = clase;
    return nuevo;
}

function insignia(texto, variante = "info") {
    return nodo("span", texto, `badge badge-${variante}`);
}

function mensaje(destino, texto, error = false) {
    const salida = elemento(destino);
    if (!salida) return;
    salida.classList.toggle("resultado-error", error);
    salida.replaceChildren(nodo("p", texto));
}

function ficha(destino, pares) {
    const lista = document.createElement("dl");
    for (const [nombre, valor, claseValor] of pares) {
        const dd = document.createElement("dd");
        if (claseValor) dd.className = claseValor;
        if (valor instanceof Node) dd.append(valor);
        else dd.textContent = valor;
        lista.append(nodo("dt", nombre), dd);
    }
    const salida = elemento(destino);
    if (!salida) return;
    salida.classList.remove("resultado-error");
    salida.replaceChildren(lista);
}

function escuchar(id, evento, destino, ejecutar) {
    elemento(id)?.addEventListener(evento, async (e) => {
        e.preventDefault();
        const disparador = e.submitter || (evento === "click" ? e.currentTarget : null);
        if (disparador && disparador.tagName === "BUTTON") {
            disparador.setAttribute("aria-busy", "true");
        }
        try {
            await ejecutar(e);
        } catch (error) {
            mensaje(destino, error.message, true);
        } finally {
            if (disparador && disparador.tagName === "BUTTON") {
                disparador.removeAttribute("aria-busy");
            }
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
        const textoError = respuesta.status === 401
            ? "Tu sesión terminó. Vuelve a ingresar al portal."
            : "No se pudo completar la solicitud.";
        throw new Error(json?.error || textoError);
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

function insigniaRTV(resultado) {
    const variante = resultado === "aprobada" ? "ok" : resultado === "rechazada" ? "error" : "pendiente";
    return insignia(estadosRTV[resultado] || resultado, variante);
}

function mostrarRTV(destino, rtv) {
    const proximo = rtv.resultado === "aprobada"
        ? "Listo para validación de emisión"
        : rtv.requiere_nueva_revision
            ? "Corregir fallas observadas"
            : "Acudir al centro en el horario reservado";
    const pares = [
        ["Resultado", insigniaRTV(rtv.resultado)],
        ["Próximo paso", proximo],
    ];
    if (rtv.observaciones?.length) {
        pares.push(["Observaciones", rtv.observaciones.join(" · ")]);
    }
    ficha(destino, pares);
}

function mostrarDocumento(destino, documento) {
    const salida = elemento(destino);
    if (!salida) return;
    salida.classList.remove("resultado-error");

    const tarjeta = document.createElement("div");
    tarjeta.className = "comprobante-oficial";

    const cabecera = document.createElement("div");
    cabecera.className = "comprobante-cabecera";
    cabecera.append(
        nodo("strong", documento.documento || "Documento anual de circulación"),
        insignia("Emitido", "ok")
    );

    const lista = document.createElement("dl");
    const pares = [
        ["Referencia", documento.referencia, "mono"],
        ["Vehículo", documento.placa, "mono"],
        ["Período", String(documento.periodo), "mono"],
        ["Emitido", horaEcuador.format(new Date(documento.emitido_en)), "mono"],
        ["Validez", documento.leyenda, ""],
    ];
    for (const [nombre, valor, claseValor] of pares) {
        const dd = nodo("dd", valor, claseValor);
        lista.append(nodo("dt", nombre), dd);
    }

    tarjeta.append(cabecera, lista);
    salida.replaceChildren(tarjeta);
}

// Login: alternar visibilidad de contraseña
const toggleClave = elemento("toggle-clave");
if (toggleClave) {
    const formLogin = elemento("form-login");
    const campoClave = formLogin?.querySelector("input[type=password], input[name=password]");
    const campoUsuario = formLogin?.querySelector("input[name=username]");
    if (campoUsuario) campoUsuario.setAttribute("autocomplete", "username");
    if (campoClave) campoClave.setAttribute("autocomplete", "current-password");
    toggleClave.addEventListener("click", () => {
        if (!campoClave) return;
        const mostrar = campoClave.type === "password";
        campoClave.type = mostrar ? "text" : "password";
        toggleClave.textContent = mostrar ? "Ocultar" : "Mostrar";
        toggleClave.setAttribute("aria-pressed", String(mostrar));
        toggleClave.setAttribute("aria-label", mostrar ? "Ocultar contraseña" : "Mostrar contraseña");
    });
}

// Consulta pública
const formBuscarPlaca = elemento("buscar-placa");
if (formBuscarPlaca) {
    const inputPlaca = elemento("placa-publica");
    inputPlaca?.addEventListener("input", () => {
        inputPlaca.value = inputPlaca.value.toUpperCase();
    });

    for (const chip of document.querySelectorAll("[data-placa-demo]")) {
        chip.addEventListener("click", () => {
            if (!inputPlaca) return;
            inputPlaca.value = chip.dataset.placaDemo;
            formBuscarPlaca.requestSubmit();
        });
    }

    escuchar("buscar-placa", "submit", "resultado-placa", async (e) => {
        const placa = valorRequerido("placa-publica", "Ingresa una placa para consultar.").toUpperCase();
        const cta = elemento("cta-post-consulta");
        try {
            const vehiculo = await api(
                `${e.currentTarget.getAttribute("action")}?placa=${encodeURIComponent(placa)}`
            );
            ficha("resultado-placa", [
                ["Estado", insignia("Datos públicos ANT", "info")],
                ["Marca", vehiculo.marca],
                ["Modelo", vehiculo.modelo],
                ["Año", String(vehiculo.anio), "mono"],
                ["Clase", vehiculo.clase],
                ["Vigencia", vehiculo.vigencia, "mono"],
            ]);
            if (cta) {
                cta.hidden = false;
                try { sessionStorage.setItem("portal_placa_pendiente", placa); } catch {}
            }
        } catch (error) {
            if (cta) cta.hidden = true;
            throw error;
        }
    });
}

// Panel del Titular
if (elemento("panel-titular")) {
    const selector = elemento("tramite-titular");
    const badgePlaca = elemento("badge-placa-activa");
    const botonPago = elemento("confirmar-pago");
    const botonHorarios = elemento("buscar-horarios");
    const botonTurno = elemento("confirmar-turno");
    const botonImprimir = elemento("imprimir-documento");
    const horas = elemento("hora-turno");
    const inputPlacaPropia = elemento("placa-propia");
    const clavesPago = new Map();

    inputPlacaPropia?.addEventListener("input", () => {
        inputPlacaPropia.value = inputPlacaPropia.value.toUpperCase();
    });

    for (const chip of document.querySelectorAll("[data-placa-abrir]")) {
        chip.addEventListener("click", () => {
            if (!inputPlacaPropia) return;
            inputPlacaPropia.value = chip.dataset.placaAbrir;
            inputPlacaPropia.focus();
        });
    }

    function limpiarHorarios() {
        horas.replaceChildren(new Option("Busca los horarios de la fecha", ""));
        horas.disabled = true;
        botonTurno.disabled = true;
        elemento("resultado-horarios").replaceChildren();
    }

    function actualizarStepper(valores, turno, rtv, documento) {
        const pasos = document.querySelectorAll("#stepper-titular .step");
        const guia = elemento("guia-siguiente-paso");
        const modulos = document.querySelectorAll(".modulo-etapa[data-etapa]");
        for (const m of modulos) m.removeAttribute("data-activa");

        if (!pasos.length || !guia) return;

        if (!valores) {
            for (const paso of pasos) paso.removeAttribute("data-estado");
            guia.textContent = "Selecciona o abre un trámite para ver su progreso y el siguiente paso.";
            return;
        }

        const pagoOk = valores.pago !== "pendiente";
        const turnoOk = Boolean(turno);
        const rtvAprobada = rtv.resultado === "aprobada";
        const rtvRechazada = rtv.resultado === "rechazada";
        const emitido = Boolean(documento);

        const estados = {
            1: "completado",
            2: pagoOk ? "completado" : "actual",
            3: turnoOk ? "completado" : (pagoOk && rtv.resultado === "pendiente" ? "actual" : "pendiente"),
            4: rtvAprobada ? "completado" : (rtvRechazada ? "observado" : (turnoOk ? "actual" : "pendiente")),
            5: emitido ? "completado" : (pagoOk && rtvAprobada ? "actual" : "pendiente"),
        };

        for (const paso of pasos) {
            const num = Number(paso.dataset.step);
            const estado = estados[num];
            if (estado === "pendiente") paso.removeAttribute("data-estado");
            else paso.dataset.estado = estado;
        }

        let etapaActiva = null;
        if (emitido || (rtvAprobada && pagoOk)) etapaActiva = "5";
        else if (rtvRechazada || turnoOk) etapaActiva = "4";
        else if (pagoOk) etapaActiva = "3";
        else etapaActiva = "2";

        const moduloActivo = document.querySelector(`.modulo-etapa[data-etapa="${etapaActiva}"]`);
        if (moduloActivo) moduloActivo.dataset.activa = "true";

        if (emitido) {
            guia.textContent = "Trámite completado: tu comprobante anual ya fue emitido y puedes imprimirlo o guardarlo en PDF.";
        } else if (rtvRechazada) {
            guia.textContent = "RTV rechazada: revisa las observaciones encontradas en la etapa 4.";
        } else if (rtvAprobada && pagoOk) {
            guia.textContent = "Pago al día y RTV aprobada: pendiente de emisión por un funcionario Emisor (etapa 5).";
        } else if (turnoOk) {
            guia.textContent = `Turno confirmado para ${horaEcuador.format(new Date(turno.inicio_local))}. Acude al centro para tu revisión técnica (etapa 4).`;
        } else if (pagoOk) {
            guia.textContent = "Pago al día: selecciona centro, fecha y horario para reservar tu turno (etapa 3).";
        } else {
            guia.textContent = `Tienes valores pendientes (${usd.format(Number(valores.total))}): confirma el pago simulado para habilitar la reserva de turno (etapa 2).`;
        }
    }

    async function actualizarTramite() {
        const id = selector.value;
        const opcion = selector.selectedOptions[0];
        if (badgePlaca) {
            if (id && opcion?.dataset.placa) {
                badgePlaca.textContent = `${opcion.dataset.placa} · ${opcion.dataset.periodo || ""}`.replace(/ · $/, "");
                badgePlaca.hidden = false;
            } else {
                badgePlaca.hidden = true;
            }
        }

        botonPago.disabled = true;
        botonHorarios.disabled = true;
        if (botonImprimir) botonImprimir.hidden = true;
        limpiarHorarios();

        for (const [destino, texto] of [
            ["estado-pago", "Selecciona un trámite para ver sus valores."],
            ["estado-turno", "Selecciona un trámite para consultar su turno."],
            ["estado-rtv", "Selecciona un trámite para consultar su RTV."],
            ["estado-documento", "El comprobante aparece cuando un Emisor finaliza el trámite."],
        ]) mensaje(destino, id ? "Consultando…" : texto);

        if (!id) {
            actualizarStepper(null);
            return;
        }

        const [valores, turno, rtv, documento] = await Promise.all([
            api(rutaTramite(id, "valores")),
            api(rutaTramite(id, "turno"), { ausente: true }),
            api(rutaTramite(id, "rtv")),
            api(rutaTramite(id, "documento"), { ausente: true }),
        ]);
        if (selector.value !== id) return;

        actualizarStepper(valores, turno, rtv, documento);

        const variantePago = valores.pago === "pendiente" ? "pendiente" : "ok";
        ficha("estado-pago", [
            ["Estado", insignia(estadosPago[valores.pago] || valores.pago, variantePago)],
            ...valores.valores.map(({ concepto, monto }) => [concepto, usd.format(Number(monto)), "mono"]),
            ["Total del trámite", usd.format(Number(valores.total)), "mono"],
        ]);
        botonPago.disabled = valores.pago !== "pendiente";

        const puedeAgendar = valores.pago !== "pendiente" && !turno && rtv.resultado === "pendiente";
        botonHorarios.disabled = !puedeAgendar;

        if (turno) {
            ficha("estado-turno", [
                ["Estado", insignia("Turno reservado", "ok")],
                ["Centro", turno.centro],
                ["Horario", horaEcuador.format(new Date(turno.inicio_local)), "mono"],
                ["Referencia", turno.turno_id, "mono"],
            ]);
        } else if (rtv.resultado !== "pendiente") {
            mensaje("estado-turno", "La revisión técnica ya fue registrada; no corresponde agendar un nuevo turno.");
        } else {
            mensaje("estado-turno", valores.pago === "pendiente"
                ? "Confirma el pago simulado para habilitar la reserva de turno."
                : "Este trámite aún no tiene un turno reservado. Busca horarios disponibles abajo.");
        }

        mostrarRTV("estado-rtv", rtv);

        if (documento) {
            mostrarDocumento("estado-documento", documento);
            if (botonImprimir) botonImprimir.hidden = false;
        } else {
            mensaje("estado-documento", "Aún no se ha emitido el comprobante.");
        }
    }

    botonImprimir?.addEventListener("click", () => window.print());
    escuchar("tramite-titular", "change", "resultado-tramite", actualizarTramite);
    escuchar("actualizar-tramite", "click", "resultado-tramite", actualizarTramite);

    escuchar("abrir-tramite", "submit", "resultado-tramite", async (e) => {
        const placa = valorRequerido("placa-propia", "Ingresa la placa de tu vehículo.").toUpperCase();
        const datos = new FormData(e.currentTarget);
        datos.set("placa", placa);
        const tramite = await api(e.currentTarget.getAttribute("action"), { datos });
        if (![...selector.options].some((opcion) => opcion.value === tramite.tramite_id)) {
            const nuevaOpcion = new Option(`${tramite.placa} · ${tramite.periodo} · (${tramite.tramite_id})`, tramite.tramite_id);
            nuevaOpcion.dataset.placa = tramite.placa;
            nuevaOpcion.dataset.periodo = String(tramite.periodo);
            selector.add(nuevaOpcion);
        }
        selector.value = tramite.tramite_id;
        mensaje("resultado-tramite", `Trámite ${tramite.tramite_id} (${tramite.placa}) seleccionado.`);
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
        mensaje("resultado-tramite", "Pago simulado confirmado correctamente.");
        await actualizarTramite();
    });

    for (const campo of ["fecha-turno", "centro-turno"]) {
        elemento(campo).addEventListener("change", limpiarHorarios);
    }
    horas.addEventListener("change", () => {
        botonTurno.disabled = !horas.value;
    });

    escuchar("buscar-horarios", "click", "resultado-horarios", async () => {
        const fecha = valorRequerido("fecha-turno", "Selecciona una fecha.");
        const centro = valorRequerido("centro-turno", "Selecciona el centro.");
        const id = selector.value;
        limpiarHorarios();
        const { horarios } = await api(`/centros/${encodeURIComponent(centro)}/horarios/?fecha=${encodeURIComponent(fecha)}`);
        if (selector.value !== id || elemento("fecha-turno").value !== fecha || elemento("centro-turno").value !== centro) return;
        const conCupo = horarios.filter(({ disponibles }) => disponibles > 0);
        horas.replaceChildren(new Option("Selecciona una hora", ""));
        for (const hora of conCupo) {
            horas.add(new Option(`${hora.hora} · ${hora.disponibles} cupos disponibles`, hora.hora));
        }
        horas.disabled = conCupo.length === 0;
        mensaje(
            "resultado-horarios",
            conCupo.length ? `${conCupo.length} horarios con cupo disponible para la fecha.` : "No hay cupos disponibles para esa fecha."
        );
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
        mensaje("resultado-tramite", "Turno reservado correctamente.");
        await actualizarTramite();
    });

    let placaPendiente = "";
    try {
        placaPendiente = (sessionStorage.getItem("portal_placa_pendiente") || "").trim().toUpperCase();
        if (placaPendiente) sessionStorage.removeItem("portal_placa_pendiente");
    } catch {}

    if (placaPendiente) {
        const opcionExistente = [...selector.options].find((o) => o.dataset.placa === placaPendiente);
        if (opcionExistente) {
            selector.value = opcionExistente.value;
            mensaje("resultado-tramite", `Trámite activo seleccionado para ${placaPendiente}.`);
            actualizarTramite().catch((err) => mensaje("resultado-tramite", err.message, true));
        } else if (inputPlacaPropia) {
            inputPlacaPropia.value = placaPendiente;
            mensaje("resultado-tramite", `Placa ${placaPendiente} lista para abrir trámite.`);
            if (selector.options.length > 1) {
                selector.selectedIndex = 1;
                actualizarTramite().catch((err) => mensaje("resultado-tramite", err.message, true));
            }
        }
    } else if (selector.options.length > 1 && !selector.value) {
        selector.selectedIndex = 1;
        actualizarTramite().catch((err) => mensaje("resultado-tramite", err.message, true));
    }
}

// Panel del Inspector
const formRTV = elemento("registrar-rtv");
if (formRTV) {
    const selectTurno = elemento("turno-inspector");
    const bloqueDefectos = elemento("defectos-rtv");
    const contadorDefectos = elemento("contador-defectos");
    const itemsBandeja = document.querySelectorAll("#bandeja-turnos .turno-item");

    function marcarBandeja(turnoId) {
        for (const item of itemsBandeja) {
            item.classList.toggle("seleccionado", item.dataset.turnoId === turnoId);
        }
    }

    function actualizarDefectosUI() {
        const esRechazo = formRTV.elements.resultado.value === "rechazada";
        bloqueDefectos.hidden = !esRechazo;
        if (contadorDefectos) {
            const marcados = formRTV.querySelectorAll('input[name="defectos"]:checked').length;
            contadorDefectos.textContent = marcados === 1 ? "(1 seleccionado)" : `(${marcados} seleccionados)`;
        }
    }

    async function consultarTurnoSeleccionado() {
        marcarBandeja(selectTurno.value);
        if (!selectTurno.value) {
            elemento("resultado-inspector").replaceChildren();
            return;
        }
        try {
            const tramite = selectTurno.selectedOptions[0].dataset.tramite;
            mostrarRTV("resultado-inspector", await api(rutaTramite(tramite, "rtv")));
        } catch (error) {
            mensaje("resultado-inspector", error.message, true);
        }
    }

    for (const item of itemsBandeja) {
        item.addEventListener("click", () => {
            selectTurno.value = item.dataset.turnoId;
            consultarTurnoSeleccionado();
        });
    }

    formRTV.addEventListener("change", actualizarDefectosUI);
    selectTurno?.addEventListener("change", consultarTurnoSeleccionado);

    escuchar("registrar-rtv", "submit", "resultado-inspector", async (e) => {
        const turno = valorRequerido("turno-inspector", "Selecciona un turno.");
        const form = new FormData(e.currentTarget);
        const resultado = form.get("resultado");
        const defectos = resultado === "rechazada" ? form.getAll("defectos") : [];
        if (resultado === "rechazada" && !defectos.length) {
            throw new Error("Selecciona al menos un defecto para registrar el rechazo.");
        }
        const rtv = await api(`/turnos/${encodeURIComponent(turno)}/rtv/`, {
            datos: { resultado, observaciones: defectos.join(",") },
        });
        mostrarRTV("resultado-inspector", await api(rutaTramite(rtv.tramite_id, "rtv")));
    });

    escuchar("consultar-rtv-inspector", "click", "resultado-inspector", async () => {
        valorRequerido("turno-inspector", "Selecciona un turno.");
        const tramite = selectTurno.selectedOptions[0].dataset.tramite;
        mostrarRTV("resultado-inspector", await api(rutaTramite(tramite, "rtv")));
    });
}

// Panel del Emisor
const selectEmisor = elemento("tramite-emisor");
if (selectEmisor) {
    const bloqueReq = elemento("requisitos-emisor");
    const reqPago = elemento("req-pago");
    const reqRtv = elemento("req-rtv");
    const reqEstado = elemento("req-estado");
    const botonEmitir = elemento("boton-emitir-documento");
    const botonImprimirEmisor = elemento("imprimir-documento-emisor");

    function actualizarChecklistEmisor() {
        const opcion = selectEmisor.selectedOptions[0];
        if (!opcion || !opcion.value) {
            if (bloqueReq) bloqueReq.hidden = true;
            if (botonEmitir) botonEmitir.disabled = false;
            if (botonImprimirEmisor) botonImprimirEmisor.hidden = true;
            return;
        }
        const pago = opcion.dataset.pago;
        const rtv = opcion.dataset.rtv;
        const emitido = opcion.dataset.emitido === "true";
        const pagoOk = pago === "sin_deuda" || pago === "confirmado";
        const rtvOk = rtv === "aprobada";

        if (bloqueReq) bloqueReq.hidden = false;
        if (reqPago) {
            reqPago.className = pagoOk ? "req-ok" : "req-pendiente";
            reqPago.textContent = pagoOk ? "Pago al día o sin valores pendientes" : "Pago pendiente (requerido antes de emitir)";
        }
        if (reqRtv) {
            reqRtv.className = rtvOk ? "req-ok" : (rtv === "rechazada" ? "req-error" : "req-pendiente");
            reqRtv.textContent = rtvOk
                ? "Revisión técnica vehicular (RTV) aprobada"
                : (rtv === "rechazada" ? "RTV rechazada (no cumple requisito)" : "RTV pendiente de aprobación");
        }
        if (reqEstado) {
            reqEstado.className = emitido ? "req-ok" : (pagoOk && rtvOk ? "req-ok" : "req-pendiente");
            reqEstado.textContent = emitido
                ? "Comprobante ya emitido (puedes consultarlo o imprimirlo)"
                : (pagoOk && rtvOk ? "Listo para emitir comprobante anual" : "A la espera de requisitos previos");
        }
        if (botonEmitir) botonEmitir.disabled = emitido || !(pagoOk && rtvOk);
        if (botonImprimirEmisor) botonImprimirEmisor.hidden = !emitido;
    }

    selectEmisor.addEventListener("change", async () => {
        actualizarChecklistEmisor();
        const opcion = selectEmisor.selectedOptions[0];
        if (!opcion || !opcion.value) {
            elemento("resultado-emisor").replaceChildren();
            return;
        }
        if (opcion.dataset.emitido === "true") {
            try {
                mostrarDocumento("resultado-emisor", await api(rutaTramite(opcion.value, "documento")));
            } catch (error) {
                mensaje("resultado-emisor", error.message, true);
            }
        } else {
            try {
                mostrarRTV("resultado-emisor", await api(rutaTramite(opcion.value, "rtv")));
            } catch (error) {
                mensaje("resultado-emisor", error.message, true);
            }
        }
    });

    botonImprimirEmisor?.addEventListener("click", () => window.print());

    escuchar("consultar-rtv-emisor", "click", "resultado-emisor", async () => {
        const id = valorRequerido("tramite-emisor", "Selecciona un trámite.");
        mostrarRTV("resultado-emisor", await api(rutaTramite(id, "rtv")));
    });

    escuchar("emitir-documento", "submit", "resultado-emisor", async () => {
        const id = valorRequerido("tramite-emisor", "Selecciona un trámite.");
        const doc = await api(rutaTramite(id, "emision"), { datos: {} });
        mostrarDocumento("resultado-emisor", doc);
        const opcion = selectEmisor.selectedOptions[0];
        if (opcion) opcion.dataset.emitido = "true";
        actualizarChecklistEmisor();
    });
}

// Panel del Auditor
const formAuditor = elemento("consultar-bitacora");
if (formAuditor) {
    const inputAuditor = elemento("tramite-auditor");
    for (const chip of document.querySelectorAll("[data-tramite-auditor]")) {
        chip.addEventListener("click", () => {
            if (!inputAuditor) return;
            inputAuditor.value = chip.dataset.tramiteAuditor;
            formAuditor.requestSubmit();
        });
    }

    escuchar("consultar-bitacora", "submit", "resultado-auditor", async () => {
        const id = valorRequerido("tramite-auditor", "Escribe el identificador del trámite.");
        const { eventos } = await api(rutaTramite(id, "bitacora"));
        if (!eventos.length) {
            mensaje("resultado-auditor", "Este trámite aún no tiene eventos previos.");
            return;
        }

        const resumen = document.createElement("div");
        resumen.className = "bitacora-resumen";
        resumen.append(
            nodo("strong", `Bitácora de ${id}`),
            insignia(`${eventos.length} ${eventos.length === 1 ? "evento" : "eventos"}`, "info")
        );

        const linea = document.createElement("ol");
        linea.className = "bitacora-timeline";
        for (const evento of eventos) {
            const item = document.createElement("li");
            item.className = "bitacora-evento";

            const izq = document.createElement("div");
            izq.className = "bitacora-evento-izq";
            izq.append(
                insignia(evento.tipo.replaceAll("_", " "), "info"),
                nodo("span", `actor: ${evento.actor_id}`, "bitacora-actor")
            );

            const der = nodo("span", horaEcuador.format(new Date(evento.ocurrido_en)), "bitacora-hora");
            item.append(izq, der);
            linea.append(item);
        }

        const salida = elemento("resultado-auditor");
        salida.classList.remove("resultado-error");
        salida.replaceChildren(resumen, linea);
    });
}
