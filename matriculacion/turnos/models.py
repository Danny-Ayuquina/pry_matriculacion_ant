"""Persistencia de horarios, cupos y turnos en el esquema portal."""

from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from matriculacion.consulta_pago.models import TramiteRegistro


class HorarioCentro(models.Model):
    """Franja de un centro. `inicio` se guarda en UTC; `ocupados` nunca supera `capacidad`."""

    centro_id = models.CharField(max_length=64)
    inicio = models.DateTimeField()
    capacidad = models.PositiveSmallIntegerField()
    ocupados = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "horario_centro"
        constraints = [
            models.UniqueConstraint(fields=["centro_id", "inicio"], name="horario_centro_inicio_unico"),
            models.CheckConstraint(condition=Q(capacidad__gt=0), name="horario_capacidad_positiva"),
            models.CheckConstraint(condition=Q(ocupados__lte=F("capacidad")), name="horario_sin_sobrecupo"),
        ]


class TurnoRegistro(models.Model):
    """Un turno activo por trámite, es decir, por placa y periodo (R17)."""

    id = models.CharField(primary_key=True, max_length=64)
    tramite = models.OneToOneField(TramiteRegistro, on_delete=models.PROTECT, related_name="turno")
    horario = models.ForeignKey(HorarioCentro, on_delete=models.PROTECT, related_name="turnos")
    reservado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "turno"
