"""Casos de uso de emisión y auditoría. Python puro: no depende de Django."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from datetime import datetime
from typing import Protocol

from matriculacion.consulta_pago.aplicacion import TramiteNoEncontrado, validar_tramite_id
from matriculacion.dominio import Actor, Rol, validar_emision
from matriculacion.puertos import BitacoraPort, Documento, EmisionPort, EventoAuditoria, TramiteRepository


# Tipos de evento. El evento guarda solo los cuatro campos de EventoAuditoria, sin datos personales (R34).
DOCUMENTO_EMITIDO = "documento_emitido"
EMISION_RECHAZADA = "emision_rechazada"
BITACORA_CONSULTADA = "bitacora_consultada"


class DocumentoYaEmitido(Exception):
    """Otra emisión del mismo trámite terminó primero."""


class DocumentoNoEncontrado(LookupError):
    """El trámite aún no tiene documento."""


class RegistroEmision(EmisionPort, Protocol):
    def emitir(self, tramite) -> Documento:
        """Registra la emisión en la ANT simulada. Vuelve a validar pago y RTV con la fila bloqueada;
        DocumentoYaEmitido si el trámite ya tiene documento."""
        ...

    def obtener(self, tramite_id: str) -> Documento | None: ...


class BitacoraLegible(BitacoraPort, Protocol):
    def eventos(self, tramite_id: str) -> list[EventoAuditoria]: ...


class EmitirDocumento:
    """El Emisor genera el comprobante simulado si el pago está al día y la RTV aprobada (R26, R28)."""

    def __init__(
        self,
        tramites: TramiteRepository,
        emision: RegistroEmision,
        bitacora: BitacoraPort,
        inspector_de: Callable[[str], str | None],
        ahora: Callable[[], datetime],
        transaccion: Callable[[], AbstractContextManager] = nullcontext,
    ):
        self._tramites = tramites
        self._emision = emision
        self._bitacora = bitacora
        self._inspector_de = inspector_de
        self._ahora = ahora
        self._transaccion = transaccion

    def _evento(self, tipo: str, tramite_id: str, actor: Actor) -> None:
        self._bitacora.registrar(EventoAuditoria(tipo, tramite_id, actor.id, self._ahora()))

    def ejecutar(self, actor: Actor, tramite_id: str) -> Documento:
        tramite = self._tramites.obtener(validar_tramite_id(tramite_id))
        if tramite is None:
            raise TramiteNoEncontrado(tramite_id)
        try:
            validar_emision(actor, tramite)
            # Separación de funciones sobre el trámite: quien registró la RTV no emite (RS15).
            if self._inspector_de(tramite.id) == actor.id:
                raise PermissionError("Quien registró la RTV no puede emitir el documento.")
        except (PermissionError, ValueError):
            # El intento rechazado queda en la bitácora antes de devolver el error.
            self._evento(EMISION_RECHAZADA, tramite.id, actor)
            raise

        previo = self._emision.obtener(tramite.id)
        if previo is not None:
            return previo
        with self._transaccion():
            # Documento y evento se confirman juntos: no hay emisión sin registro (R27).
            try:
                documento = self._emision.emitir(tramite)
            except DocumentoYaEmitido:
                previo = self._emision.obtener(tramite.id)
                if previo is None:
                    raise DocumentoNoEncontrado(tramite.id) from None
                return previo
            self._evento(DOCUMENTO_EMITIDO, tramite.id, actor)
        return documento


class ConsultarDocumento:
    """El titular dueño y el Emisor ven el comprobante emitido."""

    def __init__(self, tramites: TramiteRepository, emision: RegistroEmision):
        self._tramites = tramites
        self._emision = emision

    def ejecutar(self, actor: Actor, tramite_id: str) -> Documento:
        tramite = self._tramites.obtener(validar_tramite_id(tramite_id))
        dueno = tramite is not None and Rol.TITULAR in actor.roles and actor.id == tramite.titular_id
        if not (dueno or Rol.EMISOR in actor.roles):
            raise PermissionError("No tiene acceso a este documento.")
        if tramite is None:
            raise TramiteNoEncontrado(tramite_id)
        documento = self._emision.obtener(tramite.id)
        if documento is None:
            raise DocumentoNoEncontrado(tramite_id)
        return documento


class ConsultarBitacora:
    """Solo el Auditor lee la bitácora, y su lectura también queda registrada (R35)."""

    def __init__(self, bitacora: BitacoraLegible, ahora: Callable[[], datetime]):
        self._bitacora = bitacora
        self._ahora = ahora

    def ejecutar(self, actor: Actor, tramite_id: str) -> list[EventoAuditoria]:
        if Rol.AUDITOR not in actor.roles:
            raise PermissionError("Solo el Auditor consulta la bitácora.")
        validar_tramite_id(tramite_id)
        eventos = self._bitacora.eventos(tramite_id)
        self._bitacora.registrar(EventoAuditoria(BITACORA_CONSULTADA, tramite_id, actor.id, self._ahora()))
        return eventos
