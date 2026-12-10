from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from matriculacion.turnos.demo import CENTRO_DEMO, cargar_horarios, cargar_turnos_demo


class Command(BaseCommand):
    help = (
        "Carga los trámites de la demo y horarios del centro de demostración desde hoy. "
        "Con --con-turnos reserva también turno-demo-1 y turno-demo-3 para la demo de RTV."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=5, help="Días de horarios a partir de hoy (1 a 30).")
        parser.add_argument("--con-turnos", action="store_true")

    def handle(self, *args, **opciones):
        dias = min(max(opciones["dias"], 1), 30)
        call_command("cargar_demo_consulta_pago", stdout=self.stdout)
        creadas = cargar_horarios(timezone.localdate(), dias)
        self.stdout.write(f"{CENTRO_DEMO}\t{dias} días\t{creadas} franjas nuevas")
        if opciones["con_turnos"]:
            for tramite_id, turno in cargar_turnos_demo().items():
                local = turno.inicio_local
                self.stdout.write(f"{turno.id}\t{tramite_id}\t{local:%Y-%m-%d %H:%M}")
