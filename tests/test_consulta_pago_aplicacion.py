"""Casos de uso de consulta y pago con dobles que respetan los puertos (sin base de datos)."""

from dataclasses import fields
from decimal import Decimal
from unittest import TestCase

from matriculacion.consulta_pago.aplicacion import (
    AbrirTramite,
    ConfirmarPago,
    ConsultarValores,
    ConsultarVehiculoPublico,
    DatoInvalido,
    LeerCondicionPago,
    TramiteNoEncontrado,
)
from matriculacion.consulta_pago.datos_demo import PERIODO_DEMO, tramites_demo
from matriculacion.consulta_pago.simulados import AntSimulado, IdentidadSimulada, PrefecturaSimulada, SriSimulado
from matriculacion.dominio import Actor, Pago, Rol, validar_reserva
from matriculacion.puertos import VehiculoPublico


TITULAR = Actor("1", frozenset({Rol.TITULAR}))
AJENO = Actor("2", frozenset({Rol.TITULAR}))
CUENTAS = {"1": "titular-demo", "2": "titular-ajeno"}
CLAVE = "clave-prueba-0000000001"


class RepositorioEnMemoria:
    def __init__(self, tramites=()):
        self.tramites = {t.id: t for t in tramites}

    def obtener(self, tramite_id):
        return self.tramites.get(tramite_id)

    def guardar(self, tramite):
        self.tramites[tramite.id] = tramite

    def abrir(self, tramite, monto_pendiente):
        self.tramites[tramite.id] = tramite
        return tramite


class PagoEnMemoria:
    def __init__(self, repositorio):
        self.repositorio = repositorio
        self.cobros = []

    def consultar(self, tramite_id):
        return self.repositorio.obtener(tramite_id).pago

    def confirmar(self, tramite_id, clave):
        self.cobros.append((tramite_id, clave))
        return Pago.CONFIRMADO


class ConsultaPagoAplicacionTests(TestCase):
    def setUp(self):
        self.identidad = IdentidadSimulada(CUENTAS.get)
        self.repositorio = RepositorioEnMemoria(tramites_demo(TITULAR.id).values())
        self.pagos = PagoEnMemoria(self.repositorio)

    def test_r08_consulta_publica_solo_devuelve_la_vista_reducida(self):
        vehiculo = ConsultarVehiculoPublico(AntSimulado()).ejecutar(" demo-002 ")
        self.assertEqual(vehiculo, VehiculoPublico("Marca Demo", "Modelo Dos", 2018, "Camioneta", "2026-12-31"))
        self.assertEqual({f.name for f in fields(vehiculo)}, {"marca", "modelo", "anio", "clase", "vigencia"})
        self.assertIsNone(ConsultarVehiculoPublico(AntSimulado()).ejecutar("ZZZ-999"))
        for placa in ("", "DEMO-001' OR 1=1--", "<script>", "DEMO001"):
            with self.subTest(placa=placa), self.assertRaises(DatoInvalido):
                ConsultarVehiculoPublico(AntSimulado()).ejecutar(placa)

    def test_abrir_fija_la_condicion_de_pago_en_el_servidor(self):
        abrir = AbrirTramite(
            self.identidad, SriSimulado(), PrefecturaSimulada(), RepositorioEnMemoria(), lambda: PERIODO_DEMO
        )
        self.assertEqual(abrir.ejecutar(TITULAR, "DEMO-001").pago, Pago.SIN_DEUDA)
        self.assertEqual(abrir.ejecutar(TITULAR, "DEMO-002").pago, Pago.PENDIENTE)
        with self.assertRaises(PermissionError):
            abrir.ejecutar(AJENO, "DEMO-002")
        with self.assertRaises(PermissionError):
            abrir.ejecutar(Actor("1", frozenset({Rol.EMISOR})), "DEMO-002")

    def test_valores_solo_para_el_titular_del_tramite(self):
        consultar = ConsultarValores(self.identidad, SriSimulado(), PrefecturaSimulada(), self.repositorio)
        detalle = consultar.ejecutar(TITULAR, "tramite-demo-2")
        self.assertEqual(detalle.total, Decimal("97.40"))
        self.assertEqual(detalle.pago, Pago.PENDIENTE)
        with self.assertRaises(PermissionError):
            consultar.ejecutar(AJENO, "tramite-demo-2")
        with self.assertRaises(TramiteNoEncontrado):
            consultar.ejecutar(TITULAR, "tramite-inexistente")

    def test_confirmar_valida_clave_titular_y_deuda(self):
        confirmar = ConfirmarPago(self.identidad, self.repositorio, self.pagos)
        self.assertEqual(confirmar.ejecutar(TITULAR, "tramite-demo-2", CLAVE), Pago.CONFIRMADO)
        with self.assertRaises(DatoInvalido):
            confirmar.ejecutar(TITULAR, "tramite-demo-2", "corta")
        with self.assertRaises(PermissionError):
            confirmar.ejecutar(AJENO, "tramite-demo-2", CLAVE)
        with self.assertRaises(ValueError):
            confirmar.ejecutar(TITULAR, "tramite-demo-1", CLAVE)
        self.assertEqual(self.pagos.cobros, [("tramite-demo-2", CLAVE)])

    def test_escenarios_de_dominio_para_turnos_y_emision(self):
        leer = LeerCondicionPago(self.pagos)
        esperado = {"tramite-demo-1": Pago.SIN_DEUDA, "tramite-demo-2": Pago.PENDIENTE, "tramite-demo-3": Pago.CONFIRMADO}
        for tramite_id, pago in esperado.items():
            with self.subTest(tramite_id=tramite_id):
                self.assertEqual(leer.ejecutar(tramite_id), pago)
        validar_reserva(TITULAR, self.repositorio.obtener("tramite-demo-1"))
        validar_reserva(TITULAR, self.repositorio.obtener("tramite-demo-3"))
        with self.assertRaises(ValueError):
            validar_reserva(TITULAR, self.repositorio.obtener("tramite-demo-2"))
