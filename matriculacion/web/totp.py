"""Implementación TOTP (RFC 6238) con biblioteca estándar de Python para MFA del personal (RS01, R29)."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


PASO_SEGUNDOS = 30
DIGITOS_TOTP = 6


def generar_secreto_base32(bytes_entropia: int = 20) -> str:
    """Genera un secreto aleatorio de 160 bits codificado en Base32 sin relleno."""
    return base64.b32encode(secrets.token_bytes(bytes_entropia)).decode("ascii").rstrip("=")


def _decodificar_base32(secreto_base32: str) -> bytes:
    limpio = secreto_base32.strip().replace(" ", "").upper()
    faltante = (-len(limpio)) % 8
    return base64.b32decode(limpio + ("=" * faltante), casefold=True)


def paso_actual(momento: float | None = None, paso: int = PASO_SEGUNDOS) -> int:
    instante = time.time() if momento is None else momento
    return int(instante // paso)


def codigo_totp(
    secreto_base32: str,
    momento: float | None = None,
    paso: int = PASO_SEGUNDOS,
    digitos: int = DIGITOS_TOTP,
) -> str:
    """Calcula el código TOTP de 6 dígitos para el instante dado."""
    return _codigo_en_paso(_decodificar_base32(secreto_base32), paso_actual(momento, paso), digitos)


def _codigo_en_paso(clave: bytes, contador: int, digitos: int = DIGITOS_TOTP) -> str:
    mensaje = struct.pack(">Q", contador)
    resumen = hmac.new(clave, mensaje, hashlib.sha1).digest()
    desplazamiento = resumen[-1] & 0x0F
    binario = struct.unpack(">I", resumen[desplazamiento : desplazamiento + 4])[0] & 0x7FFFFFFF
    return str(binario % (10**digitos)).zfill(digitos)


def verificar_totp(
    secreto_base32: str,
    codigo: str,
    ultimo_paso_usado: int | None = None,
    ventana: int = 1,
    momento: float | None = None,
) -> int | None:
    """Valida el código TOTP con ventana ±1 y rechaza códigos ya usados en el mismo paso o anterior.

    Devuelve el número de paso validado si es correcto, o None si es inválido o repetido.
    """
    limpio = codigo.strip()
    if len(limpio) != DIGITOS_TOTP or not limpio.isdigit():
        return None
    try:
        clave = _decodificar_base32(secreto_base32)
    except ValueError:
        return None
    base = paso_actual(momento)
    for desplazamiento in range(-ventana, ventana + 1):
        paso = base + desplazamiento
        if ultimo_paso_usado is not None and paso <= ultimo_paso_usado:
            continue
        esperado = _codigo_en_paso(clave, paso)
        if hmac.compare_digest(limpio, esperado):
            return paso
    return None


def uri_otpauth(secreto_base32: str, usuario: str, emisor: str = "PortalMatriculacion") -> str:
    etiqueta = quote(f"{emisor}:{usuario}")
    return f"otpauth://totp/{etiqueta}?secret={secreto_base32}&issuer={quote(emisor)}&digits={DIGITOS_TOTP}&period={PASO_SEGUNDOS}"
