"""Doble de TurnoRepository con turnos sintéticos, hasta integrar la persistencia de turnos."""

from datetime import datetime

from matriculacion.dominio import ZONA_TURNOS, Turno


_INICIO = datetime(2026, 12, 9, 9, 0, tzinfo=ZONA_TURNOS)

TURNOS = {
    turno.id: turno
    for turno in (
        Turno("turno-demo-1", "tramite-demo-1", "centro-demo", _INICIO),
        Turno("turno-demo-3", "tramite-demo-3", "centro-demo", _INICIO.replace(hour=10)),
    )
}


class TurnosDemo:
    def obtener(self, turno_id: str) -> Turno | None:
        return TURNOS.get(turno_id)
