"""Persistencia del resultado de la revisión técnica en el esquema portal."""

from django.db import models
from django.db.models import Q
from django.utils import timezone

from matriculacion.consulta_pago.models import TramiteRegistro
from matriculacion.dominio import RTV


class RevisionRegistro(models.Model):
    # Un resultado por trámite; la reinspección queda para un avance posterior.
    tramite = models.OneToOneField(TramiteRegistro, on_delete=models.PROTECT, related_name="revision")
    turno_id = models.CharField(max_length=64, unique=True)
    resultado = models.CharField(max_length=12, choices=[(r.value, r.value) for r in (RTV.APROBADA, RTV.RECHAZADA)])
    observaciones = models.JSONField(default=list, blank=True)
    inspector_id = models.CharField(max_length=64)
    registrada_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "revision_tecnica"
        constraints = [
            models.CheckConstraint(
                condition=Q(resultado=RTV.APROBADA.value, observaciones=[])
                | (Q(resultado=RTV.RECHAZADA.value) & ~Q(observaciones=[])),
                name="revision_resultado_y_observaciones",
            ),
        ]
