"""Casos de uso de turnos. Python puro: no depende de Django."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Protocol
from uuid import uuid4

from matriculacion.consulta_pago.aplicacion import DatoInvalido, TramiteNoEncontrado, validar_tramite_id
from matriculacion.dominio import RTV, ZONA_TURNOS, Actor, Rol, Turno, validar_reserva
from matriculacion.puertos import TramiteRepository, TurnoRepository


FORMATO_CENTRO = re.compile(r"[a-z0-9-]{1,64}")


class HorarioNoEncontrado(LookupError):
    """El centro no ofrece ese horario."""


class TurnoNoEncontrado(LookupError):
    """El trámite no tiene turno."""


class CupoNoDisponible(ValueError):
    """El horario existe pero ya no tiene cupos. La web lo presenta como 409."""


class TurnoExistente(ValueError):
    """El trámite ya tiene un turno activo en otro horario. La web lo presenta como 409."""


@dataclass(frozen=True)
class Horario:
    centro_id: str
    inicio: datetime
    disponibles: int

    @property
    def inicio_local(self) -> datetime:
        return self.inicio.astimezone(ZONA_TURNOS)


class AgendaRepository(TurnoRepository, Protocol):
    def reservar(self, turno: Turno) -> bool:
        """Toma un cupo de forma atómica. False sin cupo; HorarioNoEncontrado sin horario;
        TurnoExistente si el trámite ya tiene turno."""
        ...

    def de_tramite(self, tramite_id: str) -> Turno | None: ...

    def horarios(self, centro_id: str, desde: datetime, hasta: datetime) -> list[Horario]: ...


def validar_centro(centro_id: str) -> str:
    if not FORMATO_CENTRO.fullmatch(centro_id):
        raise DatoInvalido("Identificador de centro no válido.")
    return centro_id


def interpretar_horario(fecha: str, hora: str) -> datetime:
    """Fecha y hora del centro, interpretadas en America/Guayaquil antes de normalizar a UTC."""
    try:
        dia = date.fromisoformat(fecha)
        momento = time.fromisoformat(hora)
    except ValueError as error:
        raise DatoInvalido("La fecha debe ser AAAA-MM-DD y la hora HH:MM.") from error
    if len(hora) != 5 or momento.second or momento.microsecond:
        raise DatoInvalido("La fecha debe ser AAAA-MM-DD y la hora HH:MM.")
    return datetime.combine(dia, momento, tzinfo=ZONA_TURNOS)


def interpretar_fecha(fecha: str) -> date:
    try:
        return date.fromisoformat(fecha)
    except ValueError as error:
        raise DatoInvalido("La fecha debe ser AAAA-MM-DD.") from error


class AgendarTurno:
    """El titular reserva un cupo si el servidor confirma que no tiene valores pendientes (R16, R17)."""

    def __init__(self, tramites: TramiteRepository, turnos: AgendaRepository, ahora: Callable[[], datetime]):
        self._tramites = tramites
        self._turnos = turnos
        self._ahora = ahora

    def ejecutar(self, actor: Actor, tramite_id: str, centro_id: str, inicio: datetime) -> Turno:
        validar_tramite_id(tramite_id)
        validar_centro(centro_id)
        if inicio.utcoffset() is None:
            raise DatoInvalido("El horario requiere zona horaria.")
        tramite = self._tramites.obtener(tramite_id)
        if tramite is None:
            raise TramiteNoEncontrado(tramite_id)
        # La condición de pago se lee de la persistencia, nunca de la petición.
        validar_reserva(actor, tramite)
        if tramite.rtv != RTV.PENDIENTE:
            raise ValueError("El trámite ya tiene un resultado de RTV.")
        if inicio <= self._ahora():
            raise DatoInvalido("El horario debe ser posterior al momento actual.")

        previo = self._turnos.de_tramite(tramite.id)
        if previo is not None:
            return self._mismo_horario(previo, centro_id, inicio)
        turno = Turno(f"turno-{uuid4()}", tramite.id, centro_id, inicio)
        try:
            if self._turnos.reservar(turno):
                return turno
        except TurnoExistente as error:
            conflicto = error
        else:
            conflicto = CupoNoDisponible("El horario ya no tiene cupos disponibles.")

        # Un reintento puede encontrar el cupo lleno porque la otra petición ya lo reservó.
        previo = self._turnos.de_tramite(tramite.id)
        if previo is None:
            raise conflicto
        return self._mismo_horario(previo, centro_id, inicio)

    @staticmethod
    def _mismo_horario(previo: Turno, centro_id: str, inicio: datetime) -> Turno:
        """Un reintento del mismo horario devuelve el turno ya reservado; otro horario es un conflicto."""
        if previo.centro_id == centro_id and previo.inicio == inicio:
            return previo
        raise TurnoExistente("El trámite ya tiene un turno reservado.")


class ConsultarTurno:
    """El titular dueño y el Inspector recuperan el turno de un trámite."""

    def __init__(self, tramites: TramiteRepository, turnos: AgendaRepository):
        self._tramites = tramites
        self._turnos = turnos

    def ejecutar(self, actor: Actor, tramite_id: str) -> tuple[Turno, str]:
        tramite = self._tramites.obtener(validar_tramite_id(tramite_id))
        dueno = tramite is not None and Rol.TITULAR in actor.roles and actor.id == tramite.titular_id
        if not (dueno or Rol.INSPECTOR in actor.roles):
            raise PermissionError("No tiene acceso a este turno.")
        if tramite is None:
            raise TramiteNoEncontrado(tramite_id)
        turno = self._turnos.de_tramite(tramite.id)
        if turno is None:
            raise TurnoNoEncontrado(tramite_id)
        return turno, tramite.placa


class ConsultarHorarios:
    """Horarios futuros de un centro en un día local de Ecuador."""

    def __init__(self, turnos: AgendaRepository, ahora: Callable[[], datetime]):
        self._turnos = turnos
        self._ahora = ahora

    def ejecutar(self, actor: Actor, centro_id: str, fecha: date) -> list[Horario]:
        if Rol.TITULAR not in actor.roles:
            raise PermissionError("Solo un titular consulta horarios para reservar.")
        validar_centro(centro_id)
        desde = datetime.combine(fecha, time.min, tzinfo=ZONA_TURNOS)
        ahora = self._ahora()
        return [
            horario for horario in self._turnos.horarios(centro_id, desde, desde + timedelta(days=1))
            if horario.inicio > ahora
        ]
