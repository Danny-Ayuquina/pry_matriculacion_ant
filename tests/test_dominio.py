from datetime import UTC, datetime
from unittest import TestCase

from matriculacion.dominio import (
    Actor,
    Pago,
    Rol,
    RTV,
    Tramite,
    Turno,
    validar_emision,
    validar_reserva,
    validar_revision,
)


class ReglasDeMatriculacionTests(TestCase):
    titular = Actor("titular-demo", frozenset({Rol.TITULAR}))
    inspector = Actor("inspector-demo", frozenset({Rol.INSPECTOR}))
    emisor = Actor("emisor-demo", frozenset({Rol.EMISOR}))
    doble_rol = Actor("personal-demo", frozenset({Rol.INSPECTOR, Rol.EMISOR}))
    turno = Turno("turno-demo", "tramite-demo", "centro-demo", datetime(2026, 12, 9, 1, 30, tzinfo=UTC))

    def tramite(self, pago=Pago.PENDIENTE, rtv=RTV.PENDIENTE):
        return Tramite("tramite-demo", "titular-demo", "DEMO-001", 2026, pago, rtv)

    def test_reserva_solo_del_titular_y_con_pago_al_dia(self):
        for pago in (Pago.SIN_DEUDA, Pago.CONFIRMADO):
            with self.subTest(pago=pago):
                validar_reserva(self.titular, self.tramite(pago))
        with self.assertRaises(ValueError):
            validar_reserva(self.titular, self.tramite())
        with self.assertRaises(PermissionError):
            validar_reserva(Actor("otro-demo", self.titular.roles), self.tramite(Pago.SIN_DEUDA))

    def test_revision_exige_inspector_y_turno_del_tramite(self):
        validar_revision(self.inspector, self.tramite(Pago.CONFIRMADO), self.turno)
        for actor in (self.emisor, self.doble_rol):
            with self.subTest(actor=actor), self.assertRaises(PermissionError):
                validar_revision(actor, self.tramite(), self.turno)
        with self.assertRaises(ValueError):
            validar_revision(self.inspector, self.tramite(), Turno(
                "otro-turno", "otro-tramite", self.turno.centro_id, self.turno.inicio,
            ))

    def test_emision_exige_rol_pago_y_rtv(self):
        apto = self.tramite(Pago.SIN_DEUDA, RTV.APROBADA)
        validar_emision(self.emisor, apto)
        for actor in (self.inspector, self.doble_rol):
            with self.subTest(actor=actor), self.assertRaises(PermissionError):
                validar_emision(actor, apto)
        for tramite in (
            self.tramite(Pago.PENDIENTE, RTV.APROBADA),
            self.tramite(Pago.CONFIRMADO, RTV.PENDIENTE),
            self.tramite(Pago.CONFIRMADO, RTV.RECHAZADA),
        ):
            with self.subTest(tramite=tramite), self.assertRaises(ValueError):
                validar_emision(self.emisor, tramite)

    def test_horario_local_conserva_el_dia_y_requiere_zona(self):
        self.assertEqual(self.turno.inicio_local.isoformat(), "2026-12-08T20:30:00-05:00")
        with self.assertRaises(ValueError):
            Turno("turno-demo", "tramite-demo", "centro-demo", datetime(2026, 12, 8, 20, 30))
