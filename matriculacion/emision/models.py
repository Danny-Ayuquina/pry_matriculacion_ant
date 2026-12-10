"""Documento emitido (ANT simulada) y bitácora de eventos, en el esquema portal."""

from django.db import models
from django.db.models import Q
from django.utils import timezone

from matriculacion.consulta_pago.models import TramiteRegistro


class DocumentoEmitido(models.Model):
    """Comprobante de demostración: siempre marcado como simulación y uno por trámite.

    El Emisor queda identificado en el evento `documento_emitido` de la bitácora.
    """

    referencia = models.CharField(primary_key=True, max_length=32)
    tramite = models.OneToOneField(TramiteRegistro, on_delete=models.PROTECT, related_name="documento")
    emitido_en = models.DateTimeField(default=timezone.now)
    simulacion = models.BooleanField(default=True)

    class Meta:
        db_table = "documento_emitido"
        constraints = [models.CheckConstraint(condition=Q(simulacion=True), name="documento_solo_simulacion")]


class EventoBitacora(models.Model):
    """Evento básico de auditoría. Sin clave foránea: el registro sobrevive al reinicio de la demo.

    Un trigger de la migración rechaza UPDATE y DELETE (solo inserciones).
    """

    tipo = models.CharField(max_length=32)
    tramite_id = models.CharField(max_length=64, db_index=True)
    actor_id = models.CharField(max_length=64)
    ocurrido_en = models.DateTimeField()

    class Meta:
        db_table = "bitacora_evento"
        ordering = ["ocurrido_en", "id"]
