from io import StringIO
from secrets import token_urlsafe

import qrcode
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from matriculacion.web.models import CredencialTOTP
from matriculacion.web.totp import codigo_totp, generar_secreto_base32, uri_otpauth


CUENTAS = {
    "titular-demo": "titular",
    "titular-ajeno": "titular",
    "inspector-demo": "inspector",
    "emisor-demo": "emisor",
    "auditor-demo": "auditor",
}
CUENTAS_CON_TOTP = {"titular-demo", "inspector-demo", "emisor-demo", "auditor-demo"}


class Command(BaseCommand):
    help = "Prepara los escenarios sintéticos del portal y crea claves y secretos TOTP para las cuentas demo."

    def add_arguments(self, parser):
        parser.add_argument("--rotar-claves", action="store_true", help="Reemplaza las claves y secretos TOTP demo.")
        parser.add_argument("--qr", action="store_true", help="Muestra en consola el código QR TOTP de cada cuenta.")

    def handle(self, *args, **opciones):
        generadas = {}
        totps = {}
        with transaction.atomic():
            call_command("cargar_demo_turnos", stdout=StringIO())
            call_command("cargar_demo_emision", emitir=True, stdout=StringIO())
            for nombre, rol in CUENTAS.items():
                cuenta = get_user_model().objects.select_for_update().get(username=nombre)
                grupos = set(cuenta.groups.values_list("name", flat=True))
                if not cuenta.is_active or cuenta.is_staff or cuenta.is_superuser or grupos != {rol}:
                    raise CommandError(f"La cuenta {nombre} no tiene la configuración de demo esperada.")
                if opciones["rotar_claves"] or not cuenta.has_usable_password():
                    clave = token_urlsafe(18)
                    cuenta.set_password(clave)
                    cuenta.save(update_fields=["password"])
                    generadas[nombre] = clave
                if nombre in CUENTAS_CON_TOTP:
                    credencial, creada = CredencialTOTP.objects.select_for_update().get_or_create(
                        user=cuenta,
                        defaults={"secreto_base32": generar_secreto_base32(), "habilitado": True},
                    )
                    if not creada and opciones["rotar_claves"]:
                        credencial.secreto_base32 = generar_secreto_base32()
                        credencial.habilitado = True
                        credencial.ultimo_paso_usado = None
                        credencial.save(update_fields=["secreto_base32", "habilitado", "ultimo_paso_usado", "actualizado_en"])
                    totps[nombre] = credencial.secreto_base32

        self.stdout.write("Datos sintéticos cargados en PostgreSQL.")
        if generadas:
            self.stdout.write("Usuario\tClave local generada")
            for nombre, clave in generadas.items():
                self.stdout.write(f"{nombre}\t{clave}")
        else:
            self.stdout.write("Las claves existentes se conservaron. Usa --rotar-claves para cambiarlas.")
        if totps:
            self.stdout.write("Authenticator (MFA TOTP) · Usa --qr para mostrar códigos QR escaneables")
            for nombre, secreto in totps.items():
                self.stdout.write(f"MFA {nombre}: {secreto} (código actual: {codigo_totp(secreto)})")
                if opciones["qr"]:
                    uri = uri_otpauth(secreto, nombre)
                    self.stdout.write(f"URI {nombre}: {uri}")
                    qr = qrcode.QRCode(border=2)
                    qr.add_data(uri)
                    qr.make(fit=True)
                    buffer = StringIO()
                    qr.print_ascii(out=buffer, invert=True)
                    self.stdout.write(buffer.getvalue())
