from io import StringIO
from secrets import token_urlsafe

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


CUENTAS = {
    "titular-demo": "titular",
    "titular-ajeno": "titular",
    "inspector-demo": "inspector",
    "emisor-demo": "emisor",
    "auditor-demo": "auditor",
}


class Command(BaseCommand):
    help = "Prepara los escenarios sintéticos del portal y crea claves aleatorias para las cuentas demo."

    def add_arguments(self, parser):
        parser.add_argument("--rotar-claves", action="store_true", help="Reemplaza las claves de las cuentas demo.")

    def handle(self, *args, **opciones):
        generadas = {}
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

        self.stdout.write("Datos sintéticos cargados en PostgreSQL.")
        if generadas:
            self.stdout.write("Usuario\tClave local generada")
            for nombre, clave in generadas.items():
                self.stdout.write(f"{nombre}\t{clave}")
        else:
            self.stdout.write("Las claves existentes se conservaron. Usa --rotar-claves para cambiarlas.")
