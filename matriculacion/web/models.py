from django.conf import settings
from django.db import models


class CredencialTOTP(models.Model):
    """Secreto TOTP del personal operativo (Inspector, Emisor, Auditor) para MFA (RS01, R29)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="credencial_totp",
    )
    secreto_base32 = models.CharField(max_length=64)
    habilitado = models.BooleanField(default=True)
    ultimo_paso_usado = models.BigIntegerField(null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "portal_credencial_totp"


class RegistroIntentosAcceso(models.Model):
    """Contador de intentos fallidos y bloqueo temporal para login y verificación TOTP (RS01, R29)."""

    clave = models.CharField(max_length=128, unique=True)
    intentos = models.PositiveIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "portal_registro_intentos"
