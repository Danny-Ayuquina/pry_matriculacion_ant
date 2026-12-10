from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.dominio import Rol
from matriculacion.emision.aplicacion import EmitirDocumento
from matriculacion.emision.repositorios import BitacoraDjango, EmisionAntSimulada, inspector_de
from matriculacion.web.seguridad import actor_de_usuario


class Command(BaseCommand):
    help = (
        "Carga la demo de RTV (tramite-demo-1 aprobada, tramite-demo-3 rechazada) y la cuenta auditor-demo. "
        "Con --emitir, emisor-demo emite el comprobante simulado de tramite-demo-1."
    )

    def add_arguments(self, parser):
        parser.add_argument("--emitir", action="store_true")

    def handle(self, *args, **opciones):
        call_command("cargar_demo_rtv", "--con-resultados", stdout=self.stdout)
        auditor, creado = User.objects.get_or_create(username="auditor-demo")
        if creado:
            auditor.set_unusable_password()
            auditor.save()
        auditor.groups.add(Group.objects.get_or_create(name=Rol.AUDITOR.value)[0])
        if not opciones["emitir"]:
            return
        emisor = actor_de_usuario(User.objects.get(username="emisor-demo"))
        caso = EmitirDocumento(
            TramiteRepositorioDjango(), EmisionAntSimulada(), BitacoraDjango(), inspector_de, timezone.now,
            transaction.atomic,
        )
        documento = caso.ejecutar(emisor, "tramite-demo-1")
        self.stdout.write(f"{documento.tramite_id}\t{documento.referencia}\tsimulación")
