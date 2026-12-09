"""Adaptador de entrada Django del tramo de consulta y pago."""

from dataclasses import asdict
from functools import wraps

from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from matriculacion.web.seguridad import actor_de_usuario

from .aplicacion import (
    AbrirTramite,
    ConfirmarPago,
    ConsultarValores,
    ConsultarVehiculoPublico,
    DatoInvalido,
    TramiteNoEncontrado,
)
from .repositorios import PagoSimuladoDjango, TramiteRepositorioDjango
from .simulados import AntSimulado, IdentidadSimulada, PrefecturaSimulada, SriSimulado


CAMPOS_TECNICOS = {"csrfmiddlewaretoken"}
TIPOS_FORMULARIO = {"application/x-www-form-urlencoded", "multipart/form-data"}


def _cuenta_de(titular_id: str) -> str | None:
    if not titular_id.isdigit():
        return None
    return get_user_model().objects.filter(pk=titular_id, is_active=True).values_list("username", flat=True).first()


def _identidad() -> IdentidadSimulada:
    return IdentidadSimulada(_cuenta_de)


def _error(estado: int, mensaje: str) -> JsonResponse:
    return JsonResponse({"error": mensaje}, status=estado)


def _formulario_con_campos(request, permitidos: set[str]) -> bool:
    """Lista blanca: rechaza cuerpos no de formulario y cualquier campo no previsto (R06).

    Los formularios ya los leyó Django al validar CSRF; se revisan solo con POST y FILES,
    sin volver a leer el cuerpo. Otros tipos no se parsean y su cuerpo debe venir vacío.
    """
    if request.content_type not in TIPOS_FORMULARIO:
        return not request.body
    return set(request.POST) <= permitidos | CAMPOS_TECNICOS and not request.FILES


def con_actor(vista):
    """Verifica primero la sesión y traduce los errores del caso de uso según el contrato."""

    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        try:
            actor = actor_de_usuario(request.user)
        except PermissionError:
            return _error(401, "Se requiere una sesión activa.")
        try:
            return vista(request, actor, *args, **kwargs)
        except PermissionError:
            return _error(403, "No tiene acceso a este recurso.")
        except TramiteNoEncontrado:
            return _error(404, "Trámite no encontrado.")
        except DatoInvalido as error:
            return _error(400, str(error))
        except ValueError as error:
            return _error(409, str(error))

    return envoltura


@require_safe
def consulta_publica(request):
    try:
        vehiculo = ConsultarVehiculoPublico(AntSimulado()).ejecutar(request.GET.get("placa", ""))
    except DatoInvalido as error:
        return _error(400, str(error))
    if vehiculo is None:
        return _error(404, "No se encontró un vehículo con esa placa.")
    return JsonResponse(asdict(vehiculo))


@require_POST
@con_actor
def abrir_tramite(request, actor):
    if not _formulario_con_campos(request, {"placa"}):
        return _error(400, "La solicitud contiene campos no admitidos.")
    tramite = AbrirTramite(
        _identidad(), SriSimulado(), PrefecturaSimulada(), TramiteRepositorioDjango(),
        lambda: timezone.localdate().year,
    ).ejecutar(actor, request.POST.get("placa", ""))
    return JsonResponse(
        {"tramite_id": tramite.id, "placa": tramite.placa, "periodo": tramite.periodo, "pago": tramite.pago},
        status=201,
    )


@require_safe
@con_actor
def valores_tramite(request, actor, tramite_id):
    detalle = ConsultarValores(
        _identidad(), SriSimulado(), PrefecturaSimulada(), TramiteRepositorioDjango()
    ).ejecutar(actor, tramite_id)
    return JsonResponse({
        "tramite_id": detalle.tramite_id,
        "placa": detalle.placa,
        "periodo": detalle.periodo,
        "valores": [{"concepto": v.concepto, "monto": str(v.monto)} for v in detalle.valores],
        "total": str(detalle.total),
        "pago": detalle.pago,
    })


@require_POST
@con_actor
def confirmar_pago(request, actor, tramite_id):
    # El pago simulado solo recibe la clave de idempotencia: ningún dato de tarjeta (R06).
    if not _formulario_con_campos(request, set()):
        return _error(400, "El pago simulado no admite datos adicionales.")
    pago = ConfirmarPago(_identidad(), TramiteRepositorioDjango(), PagoSimuladoDjango()).ejecutar(
        actor, tramite_id, request.headers.get("Idempotency-Key", "")
    )
    return JsonResponse({"tramite_id": tramite_id, "pago": pago})
