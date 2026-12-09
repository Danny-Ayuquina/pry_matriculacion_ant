"""Casos de uso de la revisión técnica vehicular. Python puro: no depende de Django."""

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from matriculacion.consulta_pago.aplicacion import DatoInvalido, TramiteNoEncontrado, validar_tramite_id
from matriculacion.dominio import RTV, Actor, Pago, Rol, Tramite, validar_revision
from matriculacion.puertos import TramiteRepository, TurnoRepository


FORMATO_TURNO = re.compile(r"[a-z0-9-]{1,64}")

# Lista cerrada de defectos: sin texto libre no entran datos personales ni de salud (R23).
DEFECTOS = {
    "frenos": "Frenos fuera de tolerancia",
    "luces": "Luces o señalización defectuosas",
    "emisiones": "Emisiones sobre el límite",
    "neumaticos": "Neumáticos en mal estado",
    "direccion": "Holgura en la dirección",
    "suspension": "Suspensión defectuosa",
}


class TurnoNoEncontrado(LookupError):
    """El turno no existe en la persistencia."""


@dataclass(frozen=True)
class Revision:
    tramite_id: str
    turno_id: str
    resultado: RTV
    observaciones: tuple[str, ...]
    inspector_id: str
    registrada_en: datetime


class RevisionRepository(Protocol):
    def registrar(self, revision: Revision) -> Tramite:
        """Guarda la revisión y la RTV del trámite de forma atómica. ValueError si ya existe resultado."""
        ...

    def obtener(self, tramite_id: str) -> Revision | None: ...


def interpretar_observaciones(resultado: RTV, observaciones: str) -> tuple[str, ...]:
    """Recibe códigos de DEFECTOS separados por comas."""
    codigos = tuple(dict.fromkeys(c.strip() for c in observaciones.split(",") if c.strip()))
    if any(codigo not in DEFECTOS for codigo in codigos):
        raise DatoInvalido("Las observaciones solo admiten códigos de la lista de defectos.")
    if resultado == RTV.RECHAZADA and not codigos:
        raise DatoInvalido("El rechazo requiere al menos una observación.")
    if resultado == RTV.APROBADA and codigos:
        raise DatoInvalido("Una revisión aprobada no lleva defectos.")
    return codigos


class RegistrarRTV:
    """El Inspector registra el resultado de un turno existente (RS15, R28)."""

    def __init__(
        self,
        turnos: TurnoRepository,
        tramites: TramiteRepository,
        revisiones: RevisionRepository,
        ahora: Callable[[], datetime],
    ):
        self._turnos = turnos
        self._tramites = tramites
        self._revisiones = revisiones
        self._ahora = ahora

    def ejecutar(self, actor: Actor, turno_id: str, resultado: RTV, observaciones: str) -> Tramite:
        # El rol se comprueba antes de consultar para no revelar qué turnos existen.
        if Rol.INSPECTOR not in actor.roles or Rol.EMISOR in actor.roles:
            raise PermissionError("Registrar la RTV requiere el rol de Inspector.")
        if resultado not in (RTV.APROBADA, RTV.RECHAZADA):
            raise DatoInvalido("El resultado debe ser aprobada o rechazada.")
        codigos = interpretar_observaciones(resultado, observaciones)
        if not FORMATO_TURNO.fullmatch(turno_id):
            raise DatoInvalido("Identificador de turno no válido.")

        turno = self._turnos.obtener(turno_id)
        if turno is None:
            raise TurnoNoEncontrado(turno_id)
        tramite = self._tramites.obtener(turno.tramite_id)
        if tramite is None:
            raise TramiteNoEncontrado(turno.tramite_id)
        validar_revision(actor, tramite, turno)
        if tramite.pago == Pago.PENDIENTE:
            raise ValueError("El trámite tiene valores pendientes.")

        return self._revisiones.registrar(
            Revision(tramite.id, turno.id, RTV(resultado), codigos, actor.id, self._ahora())
        )


class ConsultarRTV:
    """Resultado persistido para el personal de revisión y emisión, y para el titular del trámite."""

    def __init__(self, tramites: TramiteRepository, revisiones: RevisionRepository):
        self._tramites = tramites
        self._revisiones = revisiones

    def ejecutar(self, actor: Actor, tramite_id: str) -> tuple[Tramite, Revision | None]:
        tramite = self._tramites.obtener(validar_tramite_id(tramite_id))
        personal = actor.roles & {Rol.INSPECTOR, Rol.EMISOR}
        dueno = tramite is not None and Rol.TITULAR in actor.roles and actor.id == tramite.titular_id
        if not (personal or dueno):
            raise PermissionError("No tiene acceso a esta revisión.")
        if tramite is None:
            raise TramiteNoEncontrado(tramite_id)
        revision = self._revisiones.obtener(tramite.id)
        # El estado y las observaciones salen de la misma lectura: la RTV pudo registrarse después de leer el trámite.
        if revision is not None:
            tramite = replace(tramite, rtv=revision.resultado)
        return tramite, revision
