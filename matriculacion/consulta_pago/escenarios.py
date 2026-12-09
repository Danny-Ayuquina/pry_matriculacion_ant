"""Carga persistida de los tres escenarios que consumen turnos y emisión."""

from decimal import Decimal

from django.db import transaction

from matriculacion.dominio import Pago, Tramite

from .datos_demo import ESCENARIOS, PERIODO_DEMO
from .models import PagoSimulado, TramiteRegistro
from .repositorios import PagoSimuladoDjango, TramiteRepositorioDjango
from .simulados import PrefecturaSimulada, SriSimulado


# Avance legítimo de la demo: un trámite pendiente puede quedar confirmado.
AVANCES = {Pago.PENDIENTE: {Pago.PENDIENTE, Pago.CONFIRMADO}}


def cargar_escenarios(titular_id: str, reiniciar: bool = False) -> dict[str, Tramite]:
    """Crea o reutiliza tramite-demo-1 (sin deuda), -2 (pendiente) y -3 (confirmado).

    Sin `reiniciar` conserva el avance de la demo (pagos y RTV registrados). Con `reiniciar`
    borra los pagos y trámites de los escenarios y los vuelve a crear en su estado inicial.
    """
    tramites, pagos = TramiteRepositorioDjango(), PagoSimuladoDjango()
    sri, prefectura = SriSimulado(), PrefecturaSimulada()
    resultado = {}
    with transaction.atomic():
        if reiniciar:
            ids = [e.tramite_id for e in ESCENARIOS]
            PagoSimulado.objects.filter(tramite_id__in=ids).delete()
            TramiteRegistro.objects.filter(pk__in=ids).delete()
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
