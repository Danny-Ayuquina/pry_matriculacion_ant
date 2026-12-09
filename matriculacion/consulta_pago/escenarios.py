"""Carga persistida de los tres escenarios que consumen turnos y emisión."""

from decimal import Decimal

from matriculacion.dominio import Pago, Tramite

from .datos_demo import ESCENARIOS, PERIODO_DEMO
from .repositorios import PagoSimuladoDjango, TramiteRepositorioDjango
from .simulados import PrefecturaSimulada, SriSimulado


def cargar_escenarios(titular_id: str) -> dict[str, Tramite]:
    """Crea o reutiliza tramite-demo-1 (sin deuda), -2 (pendiente) y -3 (confirmado)."""
    tramites, pagos = TramiteRepositorioDjango(), PagoSimuladoDjango()
    sri, prefectura = SriSimulado(), PrefecturaSimulada()
    resultado = {}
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
        if resultado[escenario.tramite_id].pago != escenario.pago:
            raise RuntimeError(f"{escenario.tramite_id} no quedó en {escenario.pago}.")
    return resultado
