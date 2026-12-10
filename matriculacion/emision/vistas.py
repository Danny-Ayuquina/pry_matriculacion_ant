"""Adaptador de entrada Django de emisión y bitácora."""

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.consulta_pago.vistas import _error, _formulario_con_campos, con_actor

from .aplicacion import ConsultarBitacora, ConsultarDocumento, DocumentoNoEncontrado, EmitirDocumento
from .repositorios import BitacoraDjango, EmisionAntSimulada, detalle_documento, inspector_de


LEYENDA = "SIMULACIÓN DE DEMOSTRACIÓN · SIN VALIDEZ LEGAL"


def _comprobante(documento) -> dict:
    """Comprobante simulado: vehículo, periodo y referencia, sin datos del titular."""
    registro = detalle_documento(documento.referencia)
    return {
        "referencia": registro.referencia,
        "tramite_id": registro.tramite_id,
        "documento": "Documento anual de circulación",
        "placa": registro.tramite.placa,
        "periodo": registro.tramite.periodo,
        "emitido_en": timezone.localtime(registro.emitido_en).isoformat(),
        "simulacion": registro.simulacion,
        "leyenda": LEYENDA,
    }


@require_POST
@con_actor
def emitir(request, actor, tramite_id):
    if not _formulario_con_campos(request, set()):
        return _error(400, "La solicitud contiene campos no admitidos.")
    caso = EmitirDocumento(
        TramiteRepositorioDjango(), EmisionAntSimulada(), BitacoraDjango(), inspector_de, timezone.now,
        transaction.atomic,
    )
    try:
        comprobante = _comprobante(caso.ejecutar(actor, tramite_id))
    except DocumentoNoEncontrado:
        return _error(409, "El comprobante ya no está disponible. Vuelve a consultar el trámite.")
    return JsonResponse(comprobante, status=201)


@require_safe
@con_actor
def documento(request, actor, tramite_id):
    try:
        emitido = ConsultarDocumento(TramiteRepositorioDjango(), EmisionAntSimulada()).ejecutar(actor, tramite_id)
        comprobante = _comprobante(emitido)
    except DocumentoNoEncontrado:
        return _error(404, "El trámite no tiene documento emitido.")
    return JsonResponse(comprobante)


@require_safe
@con_actor
def bitacora(request, actor, tramite_id):
    eventos = ConsultarBitacora(BitacoraDjango(), timezone.now).ejecutar(actor, tramite_id)
    return JsonResponse({
        "tramite_id": tramite_id,
        "eventos": [
            {"tipo": e.tipo, "actor_id": e.actor_id, "ocurrido_en": timezone.localtime(e.ocurrido_en).isoformat()}
            for e in eventos
        ],
    })
