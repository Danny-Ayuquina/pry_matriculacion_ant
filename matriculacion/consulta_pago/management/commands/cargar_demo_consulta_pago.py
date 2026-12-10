from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.deletion import ProtectedError

from matriculacion.dominio import Rol
from matriculacion.consulta_pago.datos_demo import CUENTA_TITULAR_AJENO, CUENTA_TITULAR_DEMO
from matriculacion.consulta_pago.escenarios import ReinicioDemoInvalido, cargar_escenarios


class Command(BaseCommand):
    help = (
        "Carga cuentas sintéticas de titular y los tres escenarios de consulta y pago. "
        "Conserva el avance de la demo salvo que se indique --reiniciar."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reiniciar", action="store_true",
            help="Reinicia los trámites de la demo y limpia sus pagos y revisiones.",
        )

    def handle(self, *args, **opciones):
        with transaction.atomic():
            grupo, _ = Group.objects.get_or_create(name=Rol.TITULAR.value)
            cuentas = {}
            for nombre in (CUENTA_TITULAR_DEMO, CUENTA_TITULAR_AJENO):
                usuario, creado = User.objects.get_or_create(username=nombre)
                if creado:
                    usuario.set_unusable_password()
                    usuario.save()
                usuario.groups.add(grupo)
                cuentas[nombre] = usuario
            try:
                tramites = cargar_escenarios(str(cuentas[CUENTA_TITULAR_DEMO].pk), reiniciar=opciones["reiniciar"])
            except ReinicioDemoInvalido as error:
                raise CommandError(str(error)) from error
            except ProtectedError as error:
                raise CommandError(
                    "El reinicio se canceló porque hay registros vinculados fuera de consulta, pago y RTV."
                ) from error
        for tramite in tramites.values():
            self.stdout.write(f"{tramite.id}\t{tramite.placa}\t{tramite.periodo}\t{tramite.pago}\t{tramite.rtv}")
