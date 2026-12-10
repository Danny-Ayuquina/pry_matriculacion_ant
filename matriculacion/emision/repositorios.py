"""Adaptadores ORM de EmisionPort (ANT simulada) y BitacoraPort."""

from secrets import token_hex

from django.db import transaction

from matriculacion.consulta_pago.models import TramiteRegistro
from matriculacion.dominio import RTV, Pago, Tramite
from matriculacion.puertos import Documento, EventoAuditoria
from matriculacion.rtv.repositorios import RevisionRepositorioDjango

from .aplicacion import DocumentoNoEncontrado, DocumentoYaEmitido
from .models import DocumentoEmitido, EventoBitacora


class EmisionAntSimulada:
    """EmisionPort. Registra la emisión en la ANT simulada, persistida por ahora en portal."""

    def emitir(self, tramite: Tramite) -> Documento:
        with transaction.atomic():
            # Bloquea el trámite y vuelve a comprobar pago y RTV en la persistencia (RS07, R26).
            registro = TramiteRegistro.objects.select_for_update().filter(pk=tramite.id).first()
            if registro is None:
                raise LookupError("Trámite inexistente.")
            if DocumentoEmitido.objects.filter(tramite=registro).exists():
                raise DocumentoYaEmitido(tramite.id)
            if registro.pago not in (Pago.SIN_DEUDA, Pago.CONFIRMADO) or registro.rtv != RTV.APROBADA:
                raise ValueError("La emisión requiere pagos al día y RTV aprobada.")
            documento = DocumentoEmitido.objects.create(
                referencia=f"SIM-{registro.periodo}-{token_hex(6).upper()}",
                tramite=registro,
            )
            return Documento(documento.referencia, registro.pk)

    def obtener(self, tramite_id: str) -> Documento | None:
        referencia = DocumentoEmitido.objects.filter(tramite_id=tramite_id).values_list("referencia", flat=True).first()
        return Documento(referencia, tramite_id) if referencia else None


class BitacoraDjango:
    """BitacoraPort. Solo inserta y lee; la base rechaza cualquier modificación."""

    def registrar(self, evento: EventoAuditoria) -> None:
        EventoBitacora.objects.create(
            tipo=evento.tipo, tramite_id=evento.tramite_id, actor_id=evento.actor_id, ocurrido_en=evento.ocurrido_en
        )

    def eventos(self, tramite_id: str) -> list[EventoAuditoria]:
        return [
            EventoAuditoria(e.tipo, e.tramite_id, e.actor_id, e.ocurrido_en)
            for e in EventoBitacora.objects.filter(tramite_id=tramite_id)
        ]


def inspector_de(tramite_id: str) -> str | None:
    """Inspector que registró la RTV del trámite, leído con el contrato de RTV."""
    revision = RevisionRepositorioDjango().obtener(tramite_id)
    return revision.inspector_id if revision else None


def detalle_documento(referencia: str) -> DocumentoEmitido:
    try:
        return DocumentoEmitido.objects.select_related("tramite").get(pk=referencia)
    except DocumentoEmitido.DoesNotExist as error:
        raise DocumentoNoEncontrado(referencia) from error
