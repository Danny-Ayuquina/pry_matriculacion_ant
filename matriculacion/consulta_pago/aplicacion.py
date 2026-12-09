"""Casos de uso de consulta y pago. Python puro: no depende de Django."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import uuid4

from matriculacion.dominio import Actor, Pago, Rol, Tramite
from matriculacion.puertos import (
    ConsultaVehiculoPort,
    IdentidadPort,
    ImpuestoPort,
    PagoPort,
    PrefecturaPort,
    TramiteRepository,
    VehiculoPublico,
)


FORMATO_PLACA = re.compile(r"[A-Z]{3,4}-\d{3,4}")
FORMATO_CLAVE = re.compile(r"[A-Za-z0-9_-]{16,64}")
FORMATO_TRAMITE = re.compile(r"[a-z0-9-]{1,64}")
CERO = Decimal("0.00")


class DatoInvalido(ValueError):
    """Dato de entrada con formato incorrecto. La web lo presenta como 400."""


class TramiteNoEncontrado(LookupError):
    """El trámite no existe en la persistencia."""


class RegistroTramites(TramiteRepository, Protocol):
    def abrir(self, tramite: Tramite, monto_pendiente: Decimal) -> Tramite:
        """Crea el trámite de la placa y periodo o devuelve el existente."""
        ...


@dataclass(frozen=True)
class Valor:
    concepto: str
    monto: Decimal


@dataclass(frozen=True)
class ValoresTramite:
    tramite_id: str
    placa: str
    periodo: int
    valores: tuple[Valor, ...]
    pago: Pago

    @property
    def total(self) -> Decimal:
        return sum((valor.monto for valor in self.valores), CERO)


def normalizar_placa(placa: str) -> str:
    normalizada = placa.strip().upper()
    if not FORMATO_PLACA.fullmatch(normalizada):
        raise DatoInvalido("Formato de placa no válido.")
    return normalizada


def validar_tramite_id(tramite_id: str) -> str:
    if not FORMATO_TRAMITE.fullmatch(tramite_id):
        raise DatoInvalido("Identificador de trámite no válido.")
    return tramite_id


def validar_clave(clave: str) -> str:
    if not FORMATO_CLAVE.fullmatch(clave):
        raise DatoInvalido("La clave de idempotencia debe tener de 16 a 64 caracteres alfanuméricos, - o _.")
    return clave


def exigir_titular(actor: Actor, identidad: IdentidadPort, tramite: Tramite) -> None:
    """Dueño según el portal y titularidad confirmada por la entidad simulada."""
    if (
        Rol.TITULAR not in actor.roles
        or actor.id != tramite.titular_id
        or not identidad.es_titular(actor.id, tramite.placa)
    ):
        raise PermissionError("Solo el titular puede acceder a este trámite.")


def valores_pendientes(
    impuesto: ImpuestoPort, prefectura: PrefecturaPort, placa: str, periodo: int
) -> tuple[Valor, ...]:
    valores = (
        Valor("Impuesto vehicular (SRI)", impuesto.consultar_pendiente(placa, periodo)),
        Valor("Tasa vial (Prefectura)", prefectura.consultar_pendiente(placa, periodo)),
    )
    if any(valor.monto < CERO for valor in valores):
        raise ValueError("Una entidad devolvió un valor negativo.")
    return valores


class ConsultarVehiculoPublico:
    """Consulta pública por placa: solo la vista reducida del vehículo (R08)."""

    def __init__(self, consulta: ConsultaVehiculoPort):
        self._consulta = consulta

    def ejecutar(self, placa: str) -> VehiculoPublico | None:
        return self._consulta.consultar_publico(normalizar_placa(placa))


class AbrirTramite:
    """Abre el trámite del periodo y fija la condición de pago inicial en el servidor."""

    def __init__(
        self,
        identidad: IdentidadPort,
        impuesto: ImpuestoPort,
        prefectura: PrefecturaPort,
        tramites: RegistroTramites,
        periodo_actual: Callable[[], int],
    ):
        self._identidad = identidad
        self._impuesto = impuesto
        self._prefectura = prefectura
        self._tramites = tramites
        self._periodo_actual = periodo_actual

    def ejecutar(self, actor: Actor, placa: str) -> Tramite:
        placa = normalizar_placa(placa)
        if Rol.TITULAR not in actor.roles or not self._identidad.es_titular(actor.id, placa):
            raise PermissionError("Solo el titular del vehículo puede abrir el trámite.")
        periodo = self._periodo_actual()
        total = sum(
            (v.monto for v in valores_pendientes(self._impuesto, self._prefectura, placa, periodo)), CERO
        )
        pago = Pago.PENDIENTE if total > CERO else Pago.SIN_DEUDA
        tramite = Tramite(f"tramite-{uuid4()}", actor.id, placa, periodo, pago)
        return self._tramites.abrir(tramite, total)


class ConsultarValores:
    """El titular ve sus valores dentro de su trámite."""

    def __init__(
        self,
        identidad: IdentidadPort,
        impuesto: ImpuestoPort,
        prefectura: PrefecturaPort,
        tramites: TramiteRepository,
    ):
        self._identidad = identidad
        self._impuesto = impuesto
        self._prefectura = prefectura
        self._tramites = tramites

    def ejecutar(self, actor: Actor, tramite_id: str) -> ValoresTramite:
        tramite = self._tramites.obtener(validar_tramite_id(tramite_id))
        if tramite is None:
            raise TramiteNoEncontrado(tramite_id)
        exigir_titular(actor, self._identidad, tramite)
        valores = valores_pendientes(self._impuesto, self._prefectura, tramite.placa, tramite.periodo)
        return ValoresTramite(tramite.id, tramite.placa, tramite.periodo, valores, tramite.pago)


class ConfirmarPago:
    """Confirma el pago simulado con una clave de idempotencia (R06, R13)."""

    def __init__(self, identidad: IdentidadPort, tramites: TramiteRepository, pagos: PagoPort):
        self._identidad = identidad
        self._tramites = tramites
        self._pagos = pagos

    def ejecutar(self, actor: Actor, tramite_id: str, clave_idempotencia: str) -> Pago:
        validar_clave(clave_idempotencia)
        tramite = self._tramites.obtener(validar_tramite_id(tramite_id))
        if tramite is None:
            raise TramiteNoEncontrado(tramite_id)
        exigir_titular(actor, self._identidad, tramite)
        if tramite.pago == Pago.SIN_DEUDA:
            raise ValueError("El trámite no tiene valores pendientes.")
        return self._pagos.confirmar(tramite.id, clave_idempotencia)


class LeerCondicionPago:
    """Operación de servidor que consumen turnos y emisión."""

    def __init__(self, pagos: PagoPort):
        self._pagos = pagos

    def ejecutar(self, tramite_id: str) -> Pago:
        return self._pagos.consultar(validar_tramite_id(tramite_id))
