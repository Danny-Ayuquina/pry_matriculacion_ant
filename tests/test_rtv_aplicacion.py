"""Caso de uso RegistrarRTV con dobles: RS15, R23, R28."""

from dataclasses import replace
from datetime import UTC, datetime
from unittest import TestCase

from matriculacion.consulta_pago.aplicacion import DatoInvalido
from matriculacion.consulta_pago.datos_demo import tramites_demo
from matriculacion.dominio import RTV, Actor, Pago, Rol, validar_emision
from matriculacion.rtv.aplicacion import RegistrarRTV, TurnoNoEncontrado
from matriculacion.rtv.turnos_demo import TURNOS, TurnosDemo


INSPECTOR = Actor("inspector", frozenset({Rol.INSPECTOR}))
EMISOR = Actor("emisor", frozenset({Rol.EMISOR}))


class Dobles:
    def __init__(self):
        self.tramites = tramites_demo("titular")
        self.revisiones = []

    def obtener(self, tramite_id):
        return self.tramites.get(tramite_id)

    def registrar(self, revision):
        self.revisiones.append(revision)
        return replace(self.tramites[revision.tramite_id], rtv=revision.resultado)


class RegistrarRTVTests(TestCase):
    def setUp(self):
        self.dobles = Dobles()
        self.caso = RegistrarRTV(TurnosDemo(), self.dobles, self.dobles, lambda: datetime(2026, 12, 9, tzinfo=UTC))

    def test_inspector_aprueba_y_habilita_la_emision(self):
        tramite = self.caso.ejecutar(INSPECTOR, "turno-demo-1", RTV.APROBADA, "")
        validar_emision(EMISOR, tramite)
        self.assertEqual(self.dobles.revisiones[0].inspector_id, "inspector")

    def test_rechazo_conserva_observaciones_y_bloquea_la_emision(self):
        tramite = self.caso.ejecutar(INSPECTOR, "turno-demo-1", RTV.RECHAZADA, "frenos, luces, frenos")
        self.assertEqual(self.dobles.revisiones[0].observaciones, ("frenos", "luces"))
        with self.assertRaises(ValueError):
            validar_emision(EMISOR, tramite)

    def test_rs15_r28_otros_roles_no_registran(self):
        for roles in ({Rol.EMISOR}, {Rol.INSPECTOR, Rol.EMISOR}, {Rol.TITULAR}, {Rol.AUDITOR}, set()):
            for turno_id in ("turno-demo-1", "turno-inexistente"):
                with self.subTest(roles=roles, turno=turno_id), self.assertRaises(PermissionError):
                    self.caso.ejecutar(Actor("x", frozenset(roles)), turno_id, RTV.APROBADA, "")
        self.assertEqual(self.dobles.revisiones, [])

    def test_turno_inexistente_no_genera_resultado(self):
        with self.assertRaises(TurnoNoEncontrado):
            self.caso.ejecutar(INSPECTOR, "turno-nada", RTV.APROBADA, "")
        self.assertEqual(self.dobles.revisiones, [])

    def test_entradas_invalidas(self):
        casos = (
            (RTV.PENDIENTE, ""), ("otro", ""), (RTV.RECHAZADA, ""), (RTV.RECHAZADA, "el conductor tiene diabetes"),
            (RTV.APROBADA, "frenos"),
        )
        for resultado, observaciones in casos:
            with self.subTest(resultado=resultado, observaciones=observaciones), self.assertRaises(DatoInvalido):
                self.caso.ejecutar(INSPECTOR, "turno-demo-1", resultado, observaciones)
        self.assertEqual(self.dobles.revisiones, [])

    def test_con_valores_pendientes_no_se_registra(self):
        turno = TURNOS["turno-demo-1"]
        self.dobles.tramites[turno.tramite_id] = replace(self.dobles.tramites[turno.tramite_id], pago=Pago.PENDIENTE)
        with self.assertRaises(ValueError):
            self.caso.ejecutar(INSPECTOR, turno.id, RTV.APROBADA, "")
        self.assertEqual(self.dobles.revisiones, [])
