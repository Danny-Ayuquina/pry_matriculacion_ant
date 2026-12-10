"""Adaptador de entrada Django de turnos."""

from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.consulta_pago.vistas import _error, _formulario_con_campos, con_actor

from .aplicacion import (
    AgendarTurno,
    ConsultarHorarios,
    ConsultarTurno,
    HorarioNoEncontrado,
    TurnoNoEncontrado,
    interpretar_fecha,
    interpretar_horario,
)
from .demo import CENTROS
from .repositorios import TurnoRepositorioDjango


def _comprobante(turno, placa: str) -> dict:
    """Comprobante de reserva sin datos personales: centro, fecha, hora y placa (R19)."""
    local = turno.inicio_local
    return {
        "turno_id": turno.id,
        "tramite_id": turno.tramite_id,
        "placa": placa,
        "centro_id": turno.centro_id,
        "centro": CENTROS.get(turno.centro_id, turno.centro_id),
        "fecha": local.date().isoformat(),
        "hora": f"{local:%H:%M}",
        "inicio_local": local.isoformat(),
        "inicio_utc": turno.inicio.isoformat(),
    }


@require_safe
@con_actor
def horarios(request, actor, centro_id):
    fecha = interpretar_fecha(request.GET.get("fecha", ""))
    disponibles = ConsultarHorarios(TurnoRepositorioDjango(), timezone.now).ejecutar(actor, centro_id, fecha)
    return JsonResponse({
        "centro_id": centro_id,
        "fecha": fecha.isoformat(),
        "horarios": [
            {"hora": f"{h.inicio_local:%H:%M}", "inicio_local": h.inicio_local.isoformat(), "disponibles": h.disponibles}
            for h in disponibles
        ],
    })


@require_http_methods(["GET", "HEAD", "POST"])
@con_actor
def turno_del_tramite(request, actor, tramite_id):
    tramites, turnos = TramiteRepositorioDjango(), TurnoRepositorioDjango()
    if request.method == "POST":
        if not _formulario_con_campos(request, {"centro_id", "fecha", "hora"}):
            return _error(400, "La solicitud contiene campos no admitidos.")
        inicio = interpretar_horario(request.POST.get("fecha", ""), request.POST.get("hora", ""))
        try:
            turno = AgendarTurno(tramites, turnos, timezone.now).ejecutar(
                actor, tramite_id, request.POST.get("centro_id", ""), inicio
            )
        except HorarioNoEncontrado:
            return _error(404, "El centro no ofrece ese horario.")
        return JsonResponse(_comprobante(turno, tramites.obtener(turno.tramite_id).placa), status=201)
    try:
        turno, placa = ConsultarTurno(tramites, turnos).ejecutar(actor, tramite_id)
    except TurnoNoEncontrado:
        return _error(404, "El trámite no tiene turno.")
    return JsonResponse(_comprobante(turno, placa))
