"""Centros, horarios y turnos sintéticos para pruebas y demostración."""

from datetime import date, datetime, time, timedelta

from django.db import transaction

from matriculacion.dominio import ZONA_TURNOS, Turno

from .aplicacion import TurnoExistente
from .models import HorarioCentro
from .repositorios import TurnoRepositorioDjango


CENTRO_DEMO = "centro-demo"
CENTROS = {CENTRO_DEMO: "Centro de Revisión Norte · Carapungo"}
CAPACIDAD_DEMO = 2
# Incluye una franja nocturna: a las 20:30 de Ecuador ya es el día siguiente en UTC.
HORAS_DEMO = (time(8), time(9), time(10), time(11), time(14), time(15), time(20, 30))

_INICIO_DEMO = datetime(2026, 12, 9, 9, 0, tzinfo=ZONA_TURNOS)

# Turnos fijos que usa la demo de RTV (aprobada en tramite-demo-1, rechazada en tramite-demo-3).
TURNOS_DEMO = (
    Turno("turno-demo-1", "tramite-demo-1", CENTRO_DEMO, _INICIO_DEMO),
    Turno("turno-demo-3", "tramite-demo-3", CENTRO_DEMO, _INICIO_DEMO.replace(hour=10)),
)


def asegurar_horario(centro_id: str, inicio: datetime, capacidad: int = CAPACIDAD_DEMO) -> HorarioCentro:
    horario, _ = HorarioCentro.objects.get_or_create(
        centro_id=centro_id, inicio=inicio, defaults={"capacidad": capacidad}
    )
    return horario


def cargar_horarios(desde: date, dias: int, centro_id: str = CENTRO_DEMO) -> int:
    """Crea las franjas de `dias` días locales desde `desde`. No modifica franjas existentes."""
    creadas = 0
    with transaction.atomic():
        for desplazamiento in range(dias):
            dia = desde + timedelta(days=desplazamiento)
            for hora in HORAS_DEMO:
                _, creada = HorarioCentro.objects.get_or_create(
                    centro_id=centro_id,
                    inicio=datetime.combine(dia, hora, tzinfo=ZONA_TURNOS),
                    defaults={"capacidad": CAPACIDAD_DEMO},
                )
                creadas += creada
    return creadas


def cargar_turnos_demo() -> dict[str, Turno]:
    """Reserva turno-demo-1 y turno-demo-3 si sus trámites aún no tienen turno.

    Requiere los trámites de `cargar_escenarios`. Escribe en el repositorio sin pasar por
    AgendarTurno porque son turnos de una fecha fija ya cumplida para la demo de RTV.
    """
    repositorio = TurnoRepositorioDjango()
    resultado = {}
    with transaction.atomic():
        for turno in TURNOS_DEMO:
            asegurar_horario(turno.centro_id, turno.inicio)
            if repositorio.de_tramite(turno.tramite_id) is None:
                try:
                    repositorio.reservar(turno)
                except TurnoExistente:
                    pass
            resultado[turno.tramite_id] = repositorio.de_tramite(turno.tramite_id)
    return resultado
