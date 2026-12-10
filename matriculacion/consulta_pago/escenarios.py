"""Carga persistida de los tres escenarios que consumen turnos y emisión."""

from decimal import Decimal

from django.apps import apps
from django.db import transaction

from matriculacion.dominio import Pago, Tramite

from .datos_demo import ESCENARIOS, PERIODO_DEMO
from .models import PagoSimulado, TramiteRegistro
from .repositorios import PagoSimuladoDjango, TramiteRepositorioDjango
from .simulados import PrefecturaSimulada, SriSimulado


# Avance legítimo de la demo: un trámite pendiente puede quedar confirmado.
AVANCES = {Pago.PENDIENTE: {Pago.PENDIENTE, Pago.CONFIRMADO}}


class ReinicioDemoInvalido(ValueError):
    """El reinicio encontró datos distintos de los escenarios sintéticos."""


def _borrar_escenarios(titular_id: str) -> None:
    placas = {escenario.tramite_id: escenario.placa for escenario in ESCENARIOS}
    registros = list(TramiteRegistro.objects.select_for_update().filter(pk__in=placas).order_by("pk"))
    for tramite in registros:
        if (tramite.titular_id, tramite.placa, tramite.periodo) != (
            titular_id, placas[tramite.pk], PERIODO_DEMO,
        ):
            raise ReinicioDemoInvalido(f"El trámite {tramite.pk} no coincide con el escenario de demostración.")

    tramites = TramiteRegistro.objects.filter(pk__in=[tramite.pk for tramite in registros])
    if apps.is_installed("matriculacion.rtv"):
        revisiones = apps.get_model("rtv", "RevisionRegistro")
        revisiones.objects.filter(tramite_id__in=tramites.values("pk")).delete()
    if apps.is_installed("matriculacion.turnos"):
        from matriculacion.turnos.repositorios import liberar_turnos

        liberar_turnos(tramites.values_list("pk", flat=True))
    if apps.is_installed("matriculacion.emision"):
        # Los documentos simulados se borran; la bitácora no, porque solo admite inserciones.
        documentos = apps.get_model("emision", "DocumentoEmitido")
        documentos.objects.filter(tramite_id__in=tramites.values("pk")).delete()
    PagoSimulado.objects.filter(tramite_id__in=tramites.values("pk")).delete()
    tramites.delete()


def cargar_escenarios(titular_id: str, reiniciar: bool = False) -> dict[str, Tramite]:
    """Crea o reutiliza tramite-demo-1 (sin deuda), -2 (pendiente) y -3 (confirmado).

    Sin `reiniciar` conserva el avance de la demo (pagos y RTV registrados). Con `reiniciar`
    limpia revisiones, turnos, documentos y pagos de la demo y devuelve los cupos.
    """
    tramites, pagos = TramiteRepositorioDjango(), PagoSimuladoDjango()
    sri, prefectura = SriSimulado(), PrefecturaSimulada()
    resultado = {}
    with transaction.atomic():
        if reiniciar:
            _borrar_escenarios(titular_id)
        for escenario in ESCENARIOS:
            monto = sri.consultar_pendiente(escenario.placa, PERIODO_DEMO) + prefectura.consultar_pendiente(
                escenario.placa, PERIODO_DEMO
            )
            inicial = Pago.PENDIENTE if monto > Decimal("0") else Pago.SIN_DEUDA
            tramite = tramites.abrir(
                Tramite(escenario.tramite_id, titular_id, escenario.placa, PERIODO_DEMO, inicial), monto
            )
            if escenario.clave_pago:
                pagos.confirmar(tramite.id, escenario.clave_pago)
            resultado[escenario.tramite_id] = tramites.obtener(tramite.id)
            if resultado[escenario.tramite_id].pago not in AVANCES.get(escenario.pago, {escenario.pago}):
                raise RuntimeError(f"{escenario.tramite_id} quedó en un estado no previsto.")
    return resultado
