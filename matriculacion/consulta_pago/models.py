"""Persistencia del trámite y del pago simulado en el esquema portal."""

from uuid import uuid4

from django.db import models
from django.db.models import Q
from django.utils import timezone

from matriculacion.dominio import RTV, Pago


class TramiteRegistro(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    titular_id = models.CharField(max_length=64)
    placa = models.CharField(max_length=10)
    periodo = models.PositiveSmallIntegerField()
    pago = models.CharField(max_length=12, choices=[(p.value, p.value) for p in Pago])
    rtv = models.CharField(max_length=12, choices=[(r.value, r.value) for r in RTV], default=RTV.PENDIENTE.value)
    monto_pendiente = models.DecimalField(max_digits=10, decimal_places=2)
    abierto_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "tramite"
        constraints = [
            models.UniqueConstraint(fields=["placa", "periodo"], name="tramite_placa_periodo_unico"),
            models.CheckConstraint(condition=Q(pago__in=[p.value for p in Pago]), name="tramite_pago_valido"),
            models.CheckConstraint(condition=Q(rtv__in=[r.value for r in RTV]), name="tramite_rtv_valida"),
            models.CheckConstraint(condition=Q(monto_pendiente__gte=0), name="tramite_monto_no_negativo"),
        ]


class PagoSimulado(models.Model):
    """Intento de pago simulado: clave, concepto, monto y estado. Sin datos de tarjeta (R06)."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tramite = models.ForeignKey(TramiteRegistro, on_delete=models.PROTECT, related_name="pagos")
    clave_idempotencia = models.CharField(max_length=64, unique=True)
    concepto = models.CharField(max_length=64)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(max_length=12, choices=[(Pago.CONFIRMADO.value, Pago.CONFIRMADO.value)])
    registrado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pago_simulado"
        constraints = [
            models.UniqueConstraint(
                fields=["tramite"], condition=Q(estado=Pago.CONFIRMADO.value), name="un_pago_confirmado_por_tramite"
            ),
            models.CheckConstraint(condition=Q(monto__gt=0), name="pago_monto_positivo"),
        ]
