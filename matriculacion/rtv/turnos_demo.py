"""Doble en memoria de TurnoRepository para pruebas unitarias sin base de datos.

Usa los mismos turnos que `matriculacion.turnos.demo.TURNOS_DEMO`, que la demo persiste.
"""

from matriculacion.dominio import Turno
from matriculacion.turnos.demo import TURNOS_DEMO


TURNOS = {turno.id: turno for turno in TURNOS_DEMO}


class TurnosDemo:
    def obtener(self, turno_id: str) -> Turno | None:
        return TURNOS.get(turno_id)
