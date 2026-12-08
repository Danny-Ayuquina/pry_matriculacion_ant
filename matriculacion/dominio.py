from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo


ZONA_TURNOS = ZoneInfo("America/Guayaquil")


class Rol(StrEnum):
    TITULAR = "titular"
    INSPECTOR = "inspector"
    EMISOR = "emisor"
    AUDITOR = "auditor"


class Pago(StrEnum):
    PENDIENTE = "pendiente"
    SIN_DEUDA = "sin_deuda"
    CONFIRMADO = "confirmado"


class RTV(StrEnum):
    PENDIENTE = "pendiente"
    APROBADA = "aprobada"
    RECHAZADA = "rechazada"


@dataclass(frozen=True)
class Actor:
    id: str
    roles: frozenset[Rol]


@dataclass(frozen=True)
class Tramite:
    id: str
    titular_id: str
    placa: str
    periodo: int
    pago: Pago = Pago.PENDIENTE
    rtv: RTV = RTV.PENDIENTE


@dataclass(frozen=True)
class Turno:
    id: str
    tramite_id: str
    centro_id: str
    inicio: datetime

    def __post_init__(self):
        if self.inicio.utcoffset() is None:
            raise ValueError("El inicio del turno requiere zona horaria.")
        object.__setattr__(self, "inicio", self.inicio.astimezone(UTC))

    @property
    def inicio_local(self) -> datetime:
        return self.inicio.astimezone(ZONA_TURNOS)


def validar_reserva(actor: Actor, tramite: Tramite) -> None:
    if Rol.TITULAR not in actor.roles or actor.id != tramite.titular_id:
        raise PermissionError("Solo el titular del trámite puede reservar.")
    if tramite.pago not in (Pago.SIN_DEUDA, Pago.CONFIRMADO):
        raise ValueError("El trámite tiene valores pendientes.")


def validar_revision(actor: Actor, tramite: Tramite, turno: Turno) -> None:
    if Rol.INSPECTOR not in actor.roles or Rol.EMISOR in actor.roles:
        raise PermissionError("Registrar la RTV requiere el rol exclusivo de Inspector frente a Emisor.")
    if turno.tramite_id != tramite.id:
        raise ValueError("El turno no corresponde al trámite.")


def validar_emision(actor: Actor, tramite: Tramite) -> None:
    if Rol.EMISOR not in actor.roles or Rol.INSPECTOR in actor.roles:
        raise PermissionError("Emitir requiere el rol exclusivo de Emisor frente a Inspector.")
    if tramite.pago not in (Pago.SIN_DEUDA, Pago.CONFIRMADO) or tramite.rtv != RTV.APROBADA:
        raise ValueError("La emisión requiere pagos al día y RTV aprobada.")
