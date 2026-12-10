"""Persistencia de trámites y pago simulado sobre PostgreSQL (servicio db_pruebas)."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from io import StringIO
from threading import Barrier
from unittest import skipUnless

from django.apps import apps
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase, TransactionTestCase

from matriculacion.consulta_pago.datos_demo import CUENTA_TITULAR_DEMO
from matriculacion.consulta_pago.escenarios import cargar_escenarios
from matriculacion.consulta_pago.models import PagoSimulado, TramiteRegistro
from matriculacion.consulta_pago.repositorios import PagoSimuladoDjango, TramiteRepositorioDjango
from matriculacion.dominio import RTV, Actor, Pago, Rol, Tramite, validar_reserva


TITULAR_ID = "1"
CLAVE = "clave-prueba-0000000001"


class EscenariosPersistidosTests(TestCase):
    def setUp(self):
        self.escenarios = cargar_escenarios(TITULAR_ID)
        self.tramites, self.pagos = TramiteRepositorioDjango(), PagoSimuladoDjango()

    def test_tres_escenarios_consumibles_por_turnos_y_emision(self):
        self.assertEqual(
            {t.id: t.pago for t in self.escenarios.values()},
            {"tramite-demo-1": Pago.SIN_DEUDA, "tramite-demo-2": Pago.PENDIENTE, "tramite-demo-3": Pago.CONFIRMADO},
        )
        self.assertEqual(PagoSimulado.objects.get().tramite_id, "tramite-demo-3")
        self.assertEqual(cargar_escenarios(TITULAR_ID), self.escenarios)
        self.assertEqual(PagoSimulado.objects.count(), 1)

    def test_r16_habilitacion_sin_deuda_y_bloqueo_con_deuda(self):
        titular = Actor(TITULAR_ID, frozenset({Rol.TITULAR}))
        validar_reserva(titular, self.tramites.obtener("tramite-demo-1"))
        with self.assertRaises(ValueError):
            validar_reserva(titular, self.tramites.obtener("tramite-demo-2"))
        self.assertEqual(self.pagos.confirmar("tramite-demo-2", CLAVE), Pago.CONFIRMADO)
        validar_reserva(titular, self.tramites.obtener("tramite-demo-2"))

    def test_r13_cincuenta_reintentos_con_la_misma_clave_registran_un_pago(self):
        resultados = {self.pagos.confirmar("tramite-demo-2", CLAVE) for _ in range(50)}
        self.assertEqual(resultados, {Pago.CONFIRMADO})
        pago = PagoSimulado.objects.get(tramite_id="tramite-demo-2")
        self.assertEqual((pago.clave_idempotencia, pago.estado, pago.monto), (CLAVE, "confirmado", Decimal("97.40")))
        # Otra clave para el mismo trámite ya pagado no genera un segundo cobro.
        self.assertEqual(self.pagos.confirmar("tramite-demo-2", "otra-clave-000000000002"), Pago.CONFIRMADO)
        self.assertEqual(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").count(), 1)

    def test_r13_la_clave_no_se_reutiliza_en_otro_tramite(self):
        self.tramites.abrir(Tramite("tramite-otro", "2", "DEMO-004", 2026, Pago.PENDIENTE), Decimal("40.00"))
        with self.assertRaises(ValueError):
            self.pagos.confirmar("tramite-otro", "clave-demo-tramite-3")
        self.assertEqual(self.pagos.consultar("tramite-otro"), Pago.PENDIENTE)

    def test_sin_deuda_no_genera_cobro(self):
        with self.assertRaises(ValueError):
            self.pagos.confirmar("tramite-demo-1", CLAVE)
        self.assertFalse(PagoSimulado.objects.filter(tramite_id="tramite-demo-1").exists())

    def test_rs07_el_repositorio_solo_actualiza_la_rtv(self):
        tramite = self.tramites.obtener("tramite-demo-2")
        with self.assertRaises(ValueError):
            self.tramites.guardar(replace(tramite, pago=Pago.CONFIRMADO))
        self.tramites.guardar(replace(tramite, rtv=RTV.APROBADA))
        self.assertEqual(self.tramites.obtener(tramite.id), replace(tramite, rtv=RTV.APROBADA))
        with self.assertRaises(LookupError):
            self.tramites.guardar(replace(tramite, id="tramite-nuevo"))

    def test_abrir_reutiliza_el_tramite_del_periodo_solo_para_su_titular(self):
        repetido = Tramite("tramite-nuevo", TITULAR_ID, "DEMO-002", 2026, Pago.PENDIENTE)
        self.assertEqual(self.tramites.abrir(repetido, Decimal("1")).id, "tramite-demo-2")
        with self.assertRaises(PermissionError):
            self.tramites.abrir(replace(repetido, titular_id="2"), Decimal("1"))

    def test_r06_el_esquema_de_pago_no_tiene_campos_de_tarjeta(self):
        columnas = {campo.column for campo in PagoSimulado._meta.get_fields() if hasattr(campo, "column")}
        self.assertEqual(
            columnas, {"id", "tramite_id", "clave_idempotencia", "concepto", "monto", "estado", "registrado_en"}
        )
        with connection.cursor() as cursor:
            reales = {c.name for c in connection.introspection.get_table_description(cursor, "pago_simulado")}
        self.assertEqual(reales, columnas)


class ConfirmacionConcurrenteTests(TransactionTestCase):
    """Reintentos simultáneos sobre PostgreSQL: el bloqueo de fila deja un solo cobro."""

    HILOS = 50

    def _en_paralelo(self, claves):
        barrera = Barrier(len(claves))

        def confirmar(clave):
            try:
                barrera.wait()
                return PagoSimuladoDjango().confirmar("tramite-demo-2", clave)
            finally:
                connection.close()

        with ThreadPoolExecutor(len(claves)) as ejecutor:
            return list(ejecutor.map(confirmar, claves))

    def test_r13_misma_clave_en_paralelo(self):
        cargar_escenarios(TITULAR_ID)
        resultados = self._en_paralelo([CLAVE] * self.HILOS)
        self.assertEqual(set(resultados), {Pago.CONFIRMADO})
        self.assertEqual(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").count(), 1)

    def test_rs10_claves_distintas_en_paralelo(self):
        cargar_escenarios(TITULAR_ID)
        resultados = self._en_paralelo([f"clave-paralela-{n:010d}" for n in range(self.HILOS)])
        self.assertEqual(set(resultados), {Pago.CONFIRMADO})
        self.assertEqual(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").count(), 1)
        self.assertEqual(TramiteRegistro.objects.get(pk="tramite-demo-2").pago, Pago.CONFIRMADO)


class RecargaDeEscenariosTests(TestCase):
    def setUp(self):
        # El comando usa la cuenta sintética titular-demo como dueña de los escenarios.
        self.titular_id = str(User.objects.create_user(CUENTA_TITULAR_DEMO).pk)
        cargar_escenarios(self.titular_id)
        PagoSimuladoDjango().confirmar("tramite-demo-2", CLAVE)
        TramiteRepositorioDjango().guardar(replace(TramiteRepositorioDjango().obtener("tramite-demo-3"), rtv=RTV.APROBADA))

    def test_la_recarga_conserva_el_avance_de_la_demo(self):
        recargados = cargar_escenarios(self.titular_id)
        self.assertEqual(recargados["tramite-demo-2"].pago, Pago.CONFIRMADO)
        self.assertEqual(recargados["tramite-demo-3"].rtv, RTV.APROBADA)
        self.assertEqual(PagoSimulado.objects.count(), 2)

    def test_el_reinicio_explicito_vuelve_al_estado_inicial(self):
        call_command("cargar_demo_consulta_pago", "--reiniciar", stdout=StringIO())
        self.assertEqual(
            {t.id: (t.pago, t.rtv) for t in map(TramiteRepositorioDjango().obtener, ("tramite-demo-1", "tramite-demo-2", "tramite-demo-3"))},
            {
                "tramite-demo-1": (Pago.SIN_DEUDA, RTV.PENDIENTE),
                "tramite-demo-2": (Pago.PENDIENTE, RTV.PENDIENTE),
                "tramite-demo-3": (Pago.CONFIRMADO, RTV.PENDIENTE),
            },
        )
        self.assertEqual(list(PagoSimulado.objects.values_list("tramite_id", flat=True)), ["tramite-demo-3"])

    def test_el_comando_sin_reinicio_conserva_el_avance(self):
        call_command("cargar_demo_consulta_pago", stdout=StringIO())
        self.assertEqual(PagoSimuladoDjango().consultar("tramite-demo-2"), Pago.CONFIRMADO)

    @skipUnless(apps.is_installed("matriculacion.rtv"), "La prueba requiere el módulo de RTV")
    def test_reinicio_con_rtv_solo_limpia_los_escenarios(self):
        revisiones = apps.get_model("rtv", "RevisionRegistro")
        revisiones.objects.create(
            tramite_id="tramite-demo-3", turno_id="turno-demo-3",
            resultado=RTV.APROBADA, inspector_id="1",
        )
        tramite_ajeno = Tramite("tramite-ajeno", "200", "DEMO-004", 2026, Pago.SIN_DEUDA, RTV.RECHAZADA)
        TramiteRepositorioDjango().abrir(tramite_ajeno, Decimal("0.00"))
        revision_ajena = revisiones.objects.create(
            tramite_id=tramite_ajeno.id, turno_id="otro-turno",
            resultado=RTV.RECHAZADA, observaciones=["frenos"], inspector_id="1",
        )

        call_command("cargar_demo_consulta_pago", stdout=StringIO())
        self.assertTrue(revisiones.objects.filter(tramite_id="tramite-demo-3").exists())
        call_command("cargar_demo_consulta_pago", "--reiniciar", stdout=StringIO())

        self.assertFalse(revisiones.objects.filter(tramite_id="tramite-demo-3").exists())
        tramites = TramiteRepositorioDjango()
        self.assertEqual(tramites.obtener("tramite-demo-3").rtv, RTV.PENDIENTE)
        self.assertEqual(tramites.obtener("tramite-demo-2").pago, Pago.PENDIENTE)
        self.assertTrue(revisiones.objects.filter(pk=revision_ajena.pk).exists())
        self.assertEqual(tramites.obtener(tramite_ajeno.id), tramite_ajeno)

    def test_reinicio_rechaza_un_id_demo_que_pertenece_a_otro_titular(self):
        TramiteRegistro.objects.filter(pk="tramite-demo-1").update(titular_id="200")

        with self.assertRaisesMessage(CommandError, "no coincide con el escenario de demostración"):
            call_command("cargar_demo_consulta_pago", "--reiniciar", stdout=StringIO())

        self.assertEqual(TramiteRegistro.objects.get(pk="tramite-demo-1").titular_id, "200")
        self.assertEqual(PagoSimuladoDjango().consultar("tramite-demo-2"), Pago.CONFIRMADO)
