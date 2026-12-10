"""Datos sintéticos de consulta y pago. Las placas y cuentas son deliberadamente ficticias (R42)."""

from dataclasses import dataclass
from decimal import Decimal

from matriculacion.dominio import Pago, Tramite


PERIODO_DEMO = 2026
CUENTA_TITULAR_DEMO = "titular-demo"
CUENTA_TITULAR_AJENO = "titular-ajeno"


@dataclass(frozen=True)
class VehiculoSimulado:
    placa: str
    marca: str
    modelo: str
    anio: int
    clase: str
    vigencia: str
    cuenta_titular: str
    impuesto: Decimal
    tasa_prefectura: Decimal


VEHICULOS = (
    VehiculoSimulado("DEMO-001", "Marca Demo", "Modelo Uno", 2020, "Automóvil", "2026-12-31",
                     CUENTA_TITULAR_DEMO, Decimal("0.00"), Decimal("0.00")),
    VehiculoSimulado("DEMO-002", "Marca Demo", "Modelo Dos", 2018, "Camioneta", "2026-12-31",
                     CUENTA_TITULAR_DEMO, Decimal("85.40"), Decimal("12.00")),
    VehiculoSimulado("DEMO-003", "Marca Demo", "Modelo Tres", 2022, "Automóvil", "2026-12-31",
                     CUENTA_TITULAR_DEMO, Decimal("120.00"), Decimal("8.50")),
    VehiculoSimulado("DEMO-004", "Marca Demo", "Modelo Cuatro", 2019, "Motocicleta", "2026-12-31",
                     CUENTA_TITULAR_AJENO, Decimal("40.00"), Decimal("0.00")),
    VehiculoSimulado("PBA-4821", "Chevrolet", "Sail 1.5", 2021, "Automóvil", "2026-12-31",
                     CUENTA_TITULAR_DEMO, Decimal("64.50"), Decimal("12.00")),
    VehiculoSimulado("PCQ-9104", "Toyota", "Hilux 4x4", 2020, "Camioneta", "2026-12-31",
                     CUENTA_TITULAR_DEMO, Decimal("112.00"), Decimal("18.00")),
    VehiculoSimulado("GBA-3317", "Kia", "Sportage R", 2022, "SUV", "2026-12-31",
                     CUENTA_TITULAR_DEMO, Decimal("0.00"), Decimal("0.00")),
)


@dataclass(frozen=True)
class Escenario:
    tramite_id: str
    placa: str
    pago: Pago
    clave_pago: str | None = None


# Escenarios que consumen turnos (Pablo) y emisión (Sebastián).
ESCENARIOS = (
    Escenario("tramite-demo-1", "DEMO-001", Pago.SIN_DEUDA),
    Escenario("tramite-demo-2", "DEMO-002", Pago.PENDIENTE),
    Escenario("tramite-demo-3", "DEMO-003", Pago.CONFIRMADO, "clave-demo-tramite-3"),
)


def tramites_demo(titular_id: str) -> dict[str, Tramite]:
    """Dobles de dominio de los tres escenarios para pruebas unitarias sin base de datos."""
    return {
        e.tramite_id: Tramite(e.tramite_id, titular_id, e.placa, PERIODO_DEMO, e.pago)
        for e in ESCENARIOS
    }
