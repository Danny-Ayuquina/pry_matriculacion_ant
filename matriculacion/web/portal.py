from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from matriculacion.consulta_pago.models import TramiteRegistro
from matriculacion.dominio import Rol
from matriculacion.emision.models import EventoBitacora
from matriculacion.rtv.aplicacion import DEFECTOS
from matriculacion.turnos.demo import CENTROS
from matriculacion.turnos.models import TurnoRegistro

from .seguridad import actor_de_usuario


ROLES_VISIBLES = {
    Rol.TITULAR: "Titular",
    Rol.INSPECTOR: "Inspector",
    Rol.EMISOR: "Emisor",
    Rol.AUDITOR: "Auditor",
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
        contexto.update(
            propios=tramites.filter(titular_id=actor.id),
            centros=CENTROS.items(),
            hoy=timezone.localdate(),
        )
    if Rol.INSPECTOR in roles:
        contexto.update(
            turnos=TurnoRegistro.objects.select_related("tramite", "horario").order_by("horario__inicio", "pk"),
            defectos=DEFECTOS.items(),
        )
    if Rol.EMISOR in roles:
        contexto["para_emision"] = tramites
    if Rol.AUDITOR in roles:
        contexto["auditados"] = EventoBitacora.objects.order_by("tramite_id").values_list(
            "tramite_id", flat=True
        ).distinct()
    return render(request, "portal/panel.html", contexto)
