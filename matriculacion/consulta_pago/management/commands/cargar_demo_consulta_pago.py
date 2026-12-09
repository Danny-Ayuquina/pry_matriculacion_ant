from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand
from django.db import transaction

from matriculacion.dominio import Rol
from matriculacion.consulta_pago.datos_demo import CUENTA_TITULAR_AJENO, CUENTA_TITULAR_DEMO
from matriculacion.consulta_pago.escenarios import cargar_escenarios


class Command(BaseCommand):
    help = (
        "Carga cuentas sintéticas de titular y los tres escenarios de consulta y pago. "
        "Conserva el avance de la demo salvo que se indique --reiniciar."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reiniciar", action="store_true",
            help="Borra pagos y trámites de los escenarios y los deja en su estado inicial.",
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
            tramites = cargar_escenarios(str(cuentas[CUENTA_TITULAR_DEMO].pk), reiniciar=opciones["reiniciar"])
        for tramite in tramites.values():
            self.stdout.write(f"{tramite.id}\t{tramite.placa}\t{tramite.periodo}\t{tramite.pago}\t{tramite.rtv}")
