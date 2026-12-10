from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from matriculacion.consulta_pago.datos_demo import VEHICULOS
from matriculacion.consulta_pago.models import TramiteRegistro
from matriculacion.dominio import Rol
from matriculacion.emision.models import DocumentoEmitido, EventoBitacora
from matriculacion.rtv.aplicacion import DEFECTOS
from matriculacion.rtv.models import RevisionRegistro
from matriculacion.turnos.demo import CENTROS
from matriculacion.turnos.models import TurnoRegistro

from .seguridad import actor_de_usuario


ROLES_VISIBLES = {
    Rol.TITULAR: "Titular",
    Rol.INSPECTOR: "Inspector",
    Rol.EMISOR: "Emisor",
    Rol.AUDITOR: "Auditor",
}

ETIQUETAS_PAGO = {
    "pendiente": "Pago pendiente",
    "sin_deuda": "Sin valores pendientes",
    "confirmado": "Pago confirmado",
}

ETIQUETAS_RTV = {
    "pendiente": "RTV pendiente",
    "aprobada": "RTV aprobada",
    "rechazada": "RTV rechazada",
}


@require_safe
def publico(request):
    return render(request, "portal/publico.html")


@require_safe
@login_required
@never_cache
def panel(request):
    actor = actor_de_usuario(request.user)
    roles = actor.roles
    contexto = {
        "roles_visibles": [nombre for rol, nombre in ROLES_VISIBLES.items() if rol in roles],
        "es_titular": Rol.TITULAR in roles,
        "es_inspector": Rol.INSPECTOR in roles,
        "es_emisor": Rol.EMISOR in roles,
        "es_auditor": Rol.AUDITOR in roles,
        "funciones_incompatibles": {Rol.INSPECTOR, Rol.EMISOR} <= roles,
    }
    tramites = TramiteRegistro.objects.order_by("placa", "-periodo")
    if Rol.TITULAR in roles:
        propios = list(tramites.filter(titular_id=actor.id))
        placas_abiertas = {t.placa for t in propios}
        usuario = request.user.get_username()
        placas_propias = [v for v in VEHICULOS if v.cuenta_titular == usuario]
        placas_disponibles = [v for v in placas_propias if v.placa not in placas_abiertas]
        for t in propios:
            t.etiqueta_estado = f"{ETIQUETAS_PAGO.get(t.pago, t.pago)} · {ETIQUETAS_RTV.get(t.rtv, t.rtv)}"
        contexto.update(
            propios=propios,
            placas_propias=placas_propias,
            placas_disponibles=placas_disponibles,
            centros=CENTROS.items(),
            hoy=timezone.localdate(),
        )
    if Rol.INSPECTOR in roles:
        turnos = list(TurnoRegistro.objects.select_related("tramite", "horario").order_by("horario__inicio", "pk"))
        revisiones = {
            r.tramite_id: r.resultado
            for r in RevisionRegistro.objects.filter(tramite_id__in=[t.tramite_id for t in turnos])
        }
        for turno in turnos:
            estado = revisiones.get(turno.tramite_id, "pendiente")
            turno.estado_rtv = estado
            turno.etiqueta_rtv = ETIQUETAS_RTV.get(estado, estado)
        contexto.update(
            turnos=turnos,
            defectos=DEFECTOS.items(),
        )
    if Rol.EMISOR in roles:
        lista_emision = list(tramites)
        emitidos = set(
            DocumentoEmitido.objects.filter(tramite_id__in=[t.id for t in lista_emision])
            .values_list("tramite_id", flat=True)
        )
        for t in lista_emision:
            t.ya_emitido = t.id in emitidos
            t.pago_ok = t.pago in {"sin_deuda", "confirmado"}
            t.rtv_ok = t.rtv == "aprobada"
            if t.ya_emitido:
                t.etiqueta_emision = "Emitido"
            elif t.pago_ok and t.rtv_ok:
                t.etiqueta_emision = "Listo para emitir"
            else:
                t.etiqueta_emision = f"{ETIQUETAS_PAGO.get(t.pago, t.pago)} · {ETIQUETAS_RTV.get(t.rtv, t.rtv)}"
        contexto["para_emision"] = lista_emision
    if Rol.AUDITOR in roles:
        contexto["auditados"] = list(
            EventoBitacora.objects.order_by("tramite_id").values_list("tramite_id", flat=True).distinct()
        )
    return render(request, "portal/panel.html", contexto)
