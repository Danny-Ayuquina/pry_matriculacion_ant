"""Cupos y turnos sobre PostgreSQL (servicio db_pruebas): R17 y reinicio de la demo."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier

from django.db import IntegrityError, connection
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from matriculacion.consulta_pago.escenarios import cargar_escenarios
from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.dominio import ZONA_TURNOS, Actor, Pago, Rol, Tramite, Turno
from matriculacion.turnos.aplicacion import AgendarTurno, CupoNoDisponible, TurnoExistente
from matriculacion.turnos.demo import CENTRO_DEMO, asegurar_horario, cargar_turnos_demo
from matriculacion.turnos.models import HorarioCentro, TurnoRegistro
from matriculacion.turnos.repositorios import TurnoRepositorioDjango


TITULAR_ID = "1"
SOLICITUDES = 50


def manana_a_las(hora, minuto=0):
    return datetime.combine(timezone.localdate() + timedelta(days=1), datetime.min.time(), tzinfo=ZONA_TURNOS).replace(
        hour=hora, minute=minuto
    )


class TurnoRepositorioTests(TestCase):
    def setUp(self):
        cargar_escenarios(TITULAR_ID)
        self.repositorio = TurnoRepositorioDjango()
        self.inicio = manana_a_las(9)
        self.horario = asegurar_horario(CENTRO_DEMO, self.inicio, capacidad=1)

    def test_el_ultimo_cupo_se_confirma_una_vez(self):
        self.assertTrue(self.repositorio.reservar(Turno("turno-a", "tramite-demo-1", CENTRO_DEMO, self.inicio)))
        self.assertFalse(self.repositorio.reservar(Turno("turno-b", "tramite-demo-3", CENTRO_DEMO, self.inicio)))
        self.horario.refresh_from_db()
        self.assertEqual((self.horario.ocupados, TurnoRegistro.objects.count()), (1, 1))

    def test_segundo_turno_del_tramite_revierte_el_cupo(self):
        otro = asegurar_horario(CENTRO_DEMO, manana_a_las(10))
        self.repositorio.reservar(Turno("turno-a", "tramite-demo-1", CENTRO_DEMO, self.inicio))
        with self.assertRaises(TurnoExistente):
            self.repositorio.reservar(Turno("turno-b", "tramite-demo-1", CENTRO_DEMO, otro.inicio))
        otro.refresh_from_db()
        self.assertEqual(otro.ocupados, 0)

    def test_la_base_impide_el_sobrecupo(self):
        with self.assertRaises(IntegrityError):
            HorarioCentro.objects.filter(pk=self.horario.pk).update(ocupados=2)

    def test_hora_de_las_2030_conserva_el_dia_local_al_leer(self):
        noche = asegurar_horario(CENTRO_DEMO, manana_a_las(20, 30))
        self.repositorio.reservar(Turno("turno-noche", "tramite-demo-1", CENTRO_DEMO, noche.inicio))
        leido = self.repositorio.obtener("turno-noche")
        self.assertEqual(leido.inicio_local, manana_a_las(20, 30))
        self.assertEqual(leido.inicio.date(), manana_a_las(20, 30).date() + timedelta(days=1))
        self.assertEqual(leido.inicio.tzinfo, UTC)

    def test_el_reinicio_de_la_demo_borra_turnos_y_devuelve_cupos(self):
        self.repositorio.reservar(Turno("turno-a", "tramite-demo-1", CENTRO_DEMO, self.inicio))
        cargar_escenarios(TITULAR_ID, reiniciar=True)
        self.horario.refresh_from_db()
        self.assertEqual((self.horario.ocupados, TurnoRegistro.objects.count()), (0, 0))

    def test_turnos_de_la_demo_de_rtv_son_idempotentes(self):
        primero = cargar_turnos_demo()
        self.assertEqual(cargar_turnos_demo(), primero)
        self.assertEqual(
            {t.id: t.tramite_id for t in primero.values()},
            {"turno-demo-1": "tramite-demo-1", "turno-demo-3": "tramite-demo-3"},
        )
        self.assertEqual(TurnoRegistro.objects.count(), 2)


class ReservaConcurrenteTests(TransactionTestCase):
    """50 solicitudes simultáneas sobre PostgreSQL."""

    def setUp(self):
        cargar_escenarios(TITULAR_ID)
        self.inicio = manana_a_las(11)

    def _en_paralelo(self, funcion, argumentos):
        barrera = Barrier(len(argumentos))

        def ejecutar(argumento):
            try:
                barrera.wait()
                return funcion(argumento)
            except (CupoNoDisponible, TurnoExistente) as error:
                return type(error).__name__
            finally:
                connection.close()

        with ThreadPoolExecutor(len(argumentos)) as hilos:
            return list(hilos.map(ejecutar, argumentos))

    def test_r17_cincuenta_tramites_por_el_ultimo_cupo_dejan_una_confirmacion(self):
        asegurar_horario(CENTRO_DEMO, self.inicio, capacidad=1)
        repositorio = TramiteRepositorioDjango()
        actores = []
        for numero in range(SOLICITUDES):
            titular = str(1000 + numero)
            repositorio.abrir(
                Tramite(f"tramite-carga-{numero}", titular, f"CARG-{numero:04d}", 2026, Pago.SIN_DEUDA), Decimal("0")
            )
            actores.append((Actor(titular, frozenset({Rol.TITULAR})), f"tramite-carga-{numero}"))

        def agendar(par):
            actor, tramite_id = par
            return AgendarTurno(TramiteRepositorioDjango(), TurnoRepositorioDjango(), timezone.now).ejecutar(
                actor, tramite_id, CENTRO_DEMO, self.inicio
            ).id

        resultados = self._en_paralelo(agendar, actores)
        self.assertEqual(resultados.count("CupoNoDisponible"), SOLICITUDES - 1)
        self.assertEqual(TurnoRegistro.objects.count(), 1)
        self.assertEqual(HorarioCentro.objects.get(inicio=self.inicio).ocupados, 1)

    def test_r17_cincuenta_reintentos_del_mismo_tramite_dejan_un_turno(self):
        asegurar_horario(CENTRO_DEMO, self.inicio, capacidad=SOLICITUDES)
        titular = Actor(TITULAR_ID, frozenset({Rol.TITULAR}))

        def agendar(_):
            return AgendarTurno(TramiteRepositorioDjango(), TurnoRepositorioDjango(), timezone.now).ejecutar(
                titular, "tramite-demo-1", CENTRO_DEMO, self.inicio
            ).id

        resultados = self._en_paralelo(agendar, range(SOLICITUDES))
        self.assertEqual(len(set(resultados)), 1)
        self.assertTrue(resultados[0].startswith("turno-"))
        self.assertEqual(TurnoRegistro.objects.count(), 1)
        self.assertEqual(HorarioCentro.objects.get(inicio=self.inicio).ocupados, 1)

    def test_r17_reintentos_del_mismo_tramite_recuperan_el_turno_del_ultimo_cupo(self):
        horario = asegurar_horario(CENTRO_DEMO, self.inicio, capacidad=1)
        titular = Actor(TITULAR_ID, frozenset({Rol.TITULAR}))
        primera_lectura = Barrier(2)

        class RepositorioSincronizado(TurnoRepositorioDjango):
            sincronizado = False

            def de_tramite(self, tramite_id):
                turno = super().de_tramite(tramite_id)
                if not self.sincronizado:
                    self.sincronizado = True
                    primera_lectura.wait(timeout=10)
                return turno

        def agendar(_):
            return AgendarTurno(TramiteRepositorioDjango(), RepositorioSincronizado(), timezone.now).ejecutar(
                titular, "tramite-demo-1", CENTRO_DEMO, self.inicio
            ).id

        resultados = self._en_paralelo(agendar, range(2))
        turno = TurnoRegistro.objects.get(tramite_id="tramite-demo-1")
        self.assertEqual(resultados, [turno.pk, turno.pk])
        horario.refresh_from_db()
        self.assertEqual(horario.ocupados, 1)
