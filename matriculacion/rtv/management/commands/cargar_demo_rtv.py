from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.dominio import RTV, Rol
from matriculacion.rtv.aplicacion import RegistrarRTV
from matriculacion.rtv.repositorios import RevisionRepositorioDjango
from matriculacion.turnos.demo import cargar_turnos_demo
from matriculacion.turnos.repositorios import TurnoRepositorioDjango
from matriculacion.web.seguridad import actor_de_usuario


CASOS = (("turno-demo-1", RTV.APROBADA, ""), ("turno-demo-3", RTV.RECHAZADA, "frenos,luces"))


class Command(BaseCommand):
    help = "Crea las cuentas inspector-demo y emisor-demo y, opcionalmente, una RTV aprobada y otra rechazada."

    def add_arguments(self, parser):
        parser.add_argument("--con-resultados", action="store_true")

    def handle(self, *args, **opciones):
        call_command("cargar_demo_consulta_pago", stdout=self.stdout)
        cuentas = {}
        for rol in (Rol.INSPECTOR, Rol.EMISOR):
            usuario, creado = User.objects.get_or_create(username=f"{rol.value}-demo")
            if creado:
                usuario.set_unusable_password()
                usuario.save()
            usuario.groups.add(Group.objects.get_or_create(name=rol.value)[0])
            cuentas[rol] = usuario
        if not opciones["con_resultados"]:
            return
        tramites, revisiones = TramiteRepositorioDjango(), RevisionRepositorioDjango()
        cargar_turnos_demo()
        turnos = TurnoRepositorioDjango()
        registrar = RegistrarRTV(turnos, tramites, revisiones, timezone.now)
        inspector = actor_de_usuario(cuentas[Rol.INSPECTOR])
        for turno_id, resultado, observaciones in CASOS:
            tramite_id = turnos.obtener(turno_id).tramite_id
            if tramites.obtener(tramite_id).rtv == RTV.PENDIENTE:
                registrar.ejecutar(inspector, turno_id, resultado, observaciones)
            self.stdout.write(f"{tramite_id}\t{turno_id}\t{tramites.obtener(tramite_id).rtv}")
