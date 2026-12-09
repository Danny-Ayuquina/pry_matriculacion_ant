"""Adaptadores simulados de ANT, Registro Civil, SRI y Prefectura sobre datos sintéticos."""

from collections.abc import Callable, Iterable
from decimal import Decimal

from matriculacion.puertos import VehiculoPublico

from .datos_demo import VEHICULOS, VehiculoSimulado


class _Registro:
    def __init__(self, vehiculos: Iterable[VehiculoSimulado] = VEHICULOS):
        self._vehiculos = {v.placa: v for v in vehiculos}


class AntSimulado(_Registro):
    """ConsultaVehiculoPort. Solo copia los cinco campos públicos del vehículo."""

    def consultar_publico(self, placa: str) -> VehiculoPublico | None:
        v = self._vehiculos.get(placa)
        if v is None:
            return None
        return VehiculoPublico(v.marca, v.modelo, v.anio, v.clase, v.vigencia)


class IdentidadSimulada(_Registro):
    """IdentidadPort. Compara la cuenta del actor con el titular registrado de la placa."""

    def __init__(self, cuenta_de: Callable[[str], str | None], vehiculos: Iterable[VehiculoSimulado] = VEHICULOS):
        super().__init__(vehiculos)
        self._cuenta_de = cuenta_de

    def es_titular(self, titular_id: str, placa: str) -> bool:
        v = self._vehiculos.get(placa)
        return v is not None and self._cuenta_de(titular_id) == v.cuenta_titular


class SriSimulado(_Registro):
    """ImpuestoPort."""

    def consultar_pendiente(self, placa: str, periodo: int) -> Decimal:
        v = self._vehiculos.get(placa)
        return v.impuesto if v else Decimal("0.00")


class PrefecturaSimulada(_Registro):
    """PrefecturaPort."""

    def consultar_pendiente(self, placa: str, periodo: int) -> Decimal:
        v = self._vehiculos.get(placa)
        return v.tasa_prefectura if v else Decimal("0.00")
