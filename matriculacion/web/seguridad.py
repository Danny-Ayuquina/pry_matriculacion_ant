from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from matriculacion.dominio import Actor, Rol

from .models import CredencialTOTP, RegistroIntentosAcceso


ROLES_CON_MFA = frozenset({Rol.INSPECTOR, Rol.EMISOR, Rol.AUDITOR})
MAX_INTENTOS_FALLIDOS = 5
MINUTOS_BLOQUEO = 15


def actor_de_usuario(usuario) -> Actor:
    """Obtiene el actor de la sesión y de sus grupos registrados en Django."""
    if not usuario.is_authenticated or not usuario.is_active:
        raise PermissionError("Se requiere una sesión activa.")

    nombres = usuario.groups.filter(name__in=[rol.value for rol in Rol]).values_list("name", flat=True)
    return Actor(str(usuario.pk), frozenset(Rol(nombre) for nombre in nombres))


def requiere_mfa(usuario) -> bool:
    """Todo rol del personal requiere MFA obligatorio; otras cuentas lo usan si tienen TOTP habilitado."""
    if not usuario.is_authenticated or not usuario.is_active:
        return False
    if usuario.groups.filter(name__in=[rol.value for rol in ROLES_CON_MFA]).exists():
        return True
    return CredencialTOTP.objects.filter(user=usuario, habilitado=True).exists()


def esta_bloqueado(clave: str, ahora=None):
    """Devuelve la fecha límite de bloqueo si la clave supera el máximo de intentos fallidos."""
    instante = timezone.now() if ahora is None else ahora
    registro = RegistroIntentosAcceso.objects.filter(clave=clave).first()
    if registro and registro.bloqueado_hasta and registro.bloqueado_hasta > instante:
        return registro.bloqueado_hasta
    return None


def registrar_intento_fallido(clave: str, ahora=None) -> tuple[int, object]:
    """Incrementa los intentos fallidos de forma atómica y bloquea tras alcanzar el límite."""
    instante = timezone.now() if ahora is None else ahora
    with transaction.atomic():
        registro, _ = RegistroIntentosAcceso.objects.select_for_update().get_or_create(clave=clave)
        if registro.bloqueado_hasta and registro.bloqueado_hasta <= instante:
            registro.intentos = 0
            registro.bloqueado_hasta = None
        registro.intentos += 1
        if registro.intentos >= MAX_INTENTOS_FALLIDOS:
            registro.bloqueado_hasta = instante + timedelta(minutes=MINUTOS_BLOQUEO)
        registro.save(update_fields=["intentos", "bloqueado_hasta"])
        return registro.intentos, registro.bloqueado_hasta


def limpiar_intentos(clave: str) -> None:
    RegistroIntentosAcceso.objects.filter(clave=clave).delete()
