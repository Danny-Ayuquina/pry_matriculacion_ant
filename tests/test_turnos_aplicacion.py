"""Casos de uso de turnos con dobles que respetan los puertos (sin base de datos): R16, R17."""

from dataclasses import replace
from datetime import UTC, date, datetime
from unittest import TestCase

from matriculacion.consulta_pago.aplicacion import DatoInvalido, TramiteNoEncontrado
from matriculacion.consulta_pago.datos_demo import tramites_demo
from matriculacion.dominio import RTV, ZONA_TURNOS, Actor, Rol
from matriculacion.turnos.aplicacion import (
    AgendarTurno,
    ConsultarHorarios,
    ConsultarTurno,
    CupoNoDisponible,
    Horario,
    HorarioNoEncontrado,
    TurnoExistente,
    TurnoNoEncontrado,
    interpretar_horario,
)


TITULAR = Actor("1", frozenset({Rol.TITULAR}))
AJENO = Actor("2", frozenset({Rol.TITULAR}))
INSPECTOR = Actor("3", frozenset({Rol.INSPECTOR}))
AHORA = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
NOCHE = datetime(2026, 12, 10, 20, 30, tzinfo=ZONA_TURNOS)


class Dobles:
    """TramiteRepository y AgendaRepository en memoria con cupos por horario."""

    def __init__(self, capacidad=2):
        self.tramites = tramites_demo(TITULAR.id)
        self.cupos = {("centro-demo", NOCHE): capacidad, ("centro-demo", NOCHE.replace(hour=9)): capacidad}
        self.turnos = {}

    def obtener(self, tramite_id):
        return self.tramites.get(tramite_id)

    def de_tramite(self, tramite_id):
        return next((t for t in self.turnos.values() if t.tramite_id == tramite_id), None)

    def reservar(self, turno):
        clave = (turno.centro_id, turno.inicio)
        if clave not in self.cupos:
            raise HorarioNoEncontrado(clave)
        if self.de_tramite(turno.tramite_id):
            raise TurnoExistente("ya existe")
        if self.cupos[clave] == 0:
            return False
        self.cupos[clave] -= 1
        self.turnos[turno.id] = turno
        return True

    def horarios(self, centro_id, desde, hasta):
        return [
            Horario(c, inicio, libres) for (c, inicio), libres in sorted(self.cupos.items(), key=lambda x: x[0][1])
            if c == centro_id and desde <= inicio < hasta
        ]


class AgendarTurnoTests(TestCase):
    def setUp(self):
        self.dobles = Dobles()
        self.agendar = AgendarTurno(self.dobles, self.dobles, lambda: AHORA)

    def test_r16_deuda_pendiente_no_crea_turno(self):
        with self.assertRaises(ValueError):
            self.agendar.ejecutar(TITULAR, "tramite-demo-2", "centro-demo", NOCHE)
        self.assertEqual(self.dobles.turnos, {})

    def test_tramite_habilitado_reserva_un_cupo(self):
        for tramite_id in ("tramite-demo-1", "tramite-demo-3"):
            with self.subTest(tramite_id=tramite_id):
                turno = self.agendar.ejecutar(TITULAR, tramite_id, "centro-demo", NOCHE)
                self.assertEqual(turno.tramite_id, tramite_id)
                self.assertTrue(turno.id.startswith("turno-"))
        self.assertEqual(self.dobles.cupos[("centro-demo", NOCHE)], 0)

    def test_solo_el_titular_del_tramite_reserva(self):
        for actor in (AJENO, INSPECTOR):
            with self.subTest(actor=actor), self.assertRaises(PermissionError):
                self.agendar.ejecutar(actor, "tramite-demo-1", "centro-demo", NOCHE)
        with self.assertRaises(TramiteNoEncontrado):
            self.agendar.ejecutar(TITULAR, "tramite-nada", "centro-demo", NOCHE)

    def test_r17_cupo_agotado_y_un_turno_por_tramite(self):
        dobles = Dobles(capacidad=1)
        agendar = AgendarTurno(dobles, dobles, lambda: AHORA)
        primero = agendar.ejecutar(TITULAR, "tramite-demo-1", "centro-demo", NOCHE)
        with self.assertRaises(CupoNoDisponible):
            agendar.ejecutar(TITULAR, "tramite-demo-3", "centro-demo", NOCHE)
        # Un reintento del mismo horario devuelve el turno original; otro horario es un conflicto.
        self.assertEqual(agendar.ejecutar(TITULAR, "tramite-demo-1", "centro-demo", NOCHE), primero)
        with self.assertRaises(TurnoExistente):
            agendar.ejecutar(TITULAR, "tramite-demo-1", "centro-demo", NOCHE.replace(hour=9))
        self.assertEqual(len(dobles.turnos), 1)

    def test_rechaza_horarios_pasados_sin_zona_o_con_rtv_registrada(self):
        with self.assertRaises(DatoInvalido):
            self.agendar.ejecutar(TITULAR, "tramite-demo-1", "centro-demo", datetime(2026, 12, 10, 6, 0, tzinfo=UTC))
        with self.assertRaises(DatoInvalido):
            self.agendar.ejecutar(TITULAR, "tramite-demo-1", "centro-demo", datetime(2026, 12, 10, 20, 30))
        with self.assertRaises(DatoInvalido):
            self.agendar.ejecutar(TITULAR, "tramite-demo-1", "Centro Demo", NOCHE)
        self.dobles.tramites["tramite-demo-1"] = replace(self.dobles.tramites["tramite-demo-1"], rtv=RTV.APROBADA)
        with self.assertRaises(ValueError):
            self.agendar.ejecutar(TITULAR, "tramite-demo-1", "centro-demo", NOCHE)
        with self.assertRaises(HorarioNoEncontrado):
            self.agendar.ejecutar(TITULAR, "tramite-demo-3", "centro-demo", NOCHE.replace(hour=11))

    def test_hora_local_de_ecuador_se_interpreta_antes_de_pasar_a_utc(self):
        inicio = interpretar_horario("2026-12-10", "20:30")
        self.assertEqual(inicio, NOCHE)
        turno = self.agendar.ejecutar(TITULAR, "tramite-demo-1", "centro-demo", inicio)
        self.assertEqual(turno.inicio.isoformat(), "2026-12-11T01:30:00+00:00")
        self.assertEqual(turno.inicio_local.isoformat(), "2026-12-10T20:30:00-05:00")
        for fecha, hora in (("10/12/2026", "20:30"), ("2026-12-10", "8:30"), ("2026-12-10", "20:30:15")):
            with self.subTest(fecha=fecha, hora=hora), self.assertRaises(DatoInvalido):
                interpretar_horario(fecha, hora)


class ConsultasDeTurnoTests(TestCase):
    def setUp(self):
        self.dobles = Dobles()
        AgendarTurno(self.dobles, self.dobles, lambda: AHORA).ejecutar(TITULAR, "tramite-demo-1", "centro-demo", NOCHE)

    def test_turno_visible_para_el_dueno_y_el_inspector(self):
        consultar = ConsultarTurno(self.dobles, self.dobles)
        for actor in (TITULAR, INSPECTOR):
            with self.subTest(actor=actor):
                turno, placa = consultar.ejecutar(actor, "tramite-demo-1")
                self.assertEqual((turno.inicio_local, placa), (NOCHE, "DEMO-001"))
        for actor in (AJENO, Actor("4", frozenset({Rol.EMISOR}))):
            with self.subTest(actor=actor), self.assertRaises(PermissionError):
                consultar.ejecutar(actor, "tramite-demo-1")
        with self.assertRaises(TurnoNoEncontrado):
            consultar.ejecutar(TITULAR, "tramite-demo-3")

    def test_horarios_del_dia_local_solo_futuros_y_para_titulares(self):
        consultar = ConsultarHorarios(self.dobles, lambda: datetime(2026, 12, 10, 15, 0, tzinfo=UTC))
        horarios = consultar.ejecutar(TITULAR, "centro-demo", date(2026, 12, 10))
        # 09:00 local ya pasó; 20:30 local cae el 11 en UTC pero pertenece al día 10 en Ecuador.
        self.assertEqual([(h.inicio_local, h.disponibles) for h in horarios], [(NOCHE, 1)])
        self.assertEqual(consultar.ejecutar(TITULAR, "centro-demo", date(2026, 12, 11)), [])
        with self.assertRaises(PermissionError):
            consultar.ejecutar(INSPECTOR, "centro-demo", date(2026, 12, 10))
