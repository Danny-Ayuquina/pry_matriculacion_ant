from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from .dominio import Actor, Pago, RTV, Tramite, Turno


@dataclass(frozen=True)
class VehiculoPublico:
    marca: str
    modelo: str
    anio: int
    clase: str
    vigencia: str


@dataclass(frozen=True)
class Documento:
    referencia: str
    tramite_id: str


@dataclass(frozen=True)
class EventoAuditoria:
    tipo: str
    tramite_id: str
    actor_id: str
    ocurrido_en: datetime


class AgendarTurno(Protocol):
    def ejecutar(self, actor: Actor, tramite_id: str, centro_id: str, inicio: datetime) -> Turno: ...


class RegistrarRTV(Protocol):
    def ejecutar(self, actor: Actor, turno_id: str, resultado: RTV, observaciones: str) -> Tramite: ...


class EmitirDocumento(Protocol):
    def ejecutar(self, actor: Actor, tramite_id: str) -> Documento: ...


class ConsultaVehiculoPort(Protocol):
    def consultar_publico(self, placa: str) -> VehiculoPublico | None: ...


class IdentidadPort(Protocol):
    def es_titular(self, titular_id: str, placa: str) -> bool: ...


class PagoPort(Protocol):
    def consultar(self, tramite_id: str) -> Pago: ...

    def confirmar(self, tramite_id: str, clave_idempotencia: str) -> Pago: ...


class ImpuestoPort(Protocol):
    def consultar_pendiente(self, placa: str, periodo: int) -> Decimal: ...


class PrefecturaPort(Protocol):
    def consultar_pendiente(self, placa: str, periodo: int) -> Decimal: ...


class TramiteRepository(Protocol):
    def obtener(self, tramite_id: str) -> Tramite | None: ...

    def guardar(self, tramite: Tramite) -> None: ...


class TurnoRepository(Protocol):
    def obtener(self, turno_id: str) -> Turno | None: ...

    def reservar(self, turno: Turno) -> bool:
        """Confirma la reserva de forma atómica o devuelve False si no hay cupo."""
        ...


class EmisionPort(Protocol):
    def emitir(self, tramite: Tramite) -> Documento: ...


class BitacoraPort(Protocol):
    def registrar(self, evento: EventoAuditoria) -> None: ...


class NotificacionPort(Protocol):
    def notificar(self, tramite_id: str, evento: str) -> None: ...
