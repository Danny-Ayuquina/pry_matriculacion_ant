"""Adaptador de entrada Django de la revisión técnica."""

from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.consulta_pago.vistas import _error, _formulario_con_campos, con_actor
from matriculacion.dominio import RTV
from matriculacion.turnos.repositorios import TurnoRepositorioDjango

from .aplicacion import DEFECTOS, ConsultarRTV, RegistrarRTV, TurnoNoEncontrado
from .repositorios import RevisionRepositorioDjango


def _turnos():
    """TurnoRepository persistido del módulo de turnos."""
    return TurnoRepositorioDjango()


def _estado(tramite) -> dict:
    return {
        "tramite_id": tramite.id,
        "resultado": tramite.rtv,
        "requiere_nueva_revision": tramite.rtv == RTV.RECHAZADA,
    }


@require_POST
@con_actor
def registrar_rtv(request, actor, turno_id):
    if not _formulario_con_campos(request, {"resultado", "observaciones"}):
        return _error(400, "La solicitud contiene campos no admitidos.")
    caso = RegistrarRTV(_turnos(), TramiteRepositorioDjango(), RevisionRepositorioDjango(), timezone.now)
    try:
        tramite = caso.ejecutar(
            actor, turno_id, request.POST.get("resultado", ""), request.POST.get("observaciones", "")
        )
    except TurnoNoEncontrado:
        return _error(404, "Turno no encontrado.")
    return JsonResponse(_estado(tramite), status=201)


@require_safe
@con_actor
def consultar_rtv(request, actor, tramite_id):
    tramite, revision = ConsultarRTV(TramiteRepositorioDjango(), RevisionRepositorioDjango()).ejecutar(
        actor, tramite_id
    )
    codigos = revision.observaciones if revision else ()
    return JsonResponse({**_estado(tramite), "observaciones": [DEFECTOS[c] for c in codigos]})
