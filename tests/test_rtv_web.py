"""Entrada HTTP y persistencia de la RTV sobre PostgreSQL: RS15, R28."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db import IntegrityError, connection
from django.test import Client, TestCase, TransactionTestCase

from matriculacion.consulta_pago.escenarios import cargar_escenarios
from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.dominio import RTV
from matriculacion.rtv.aplicacion import Revision
from matriculacion.rtv.models import RevisionRegistro
from matriculacion.rtv.repositorios import RevisionRepositorioDjango
from matriculacion.turnos.demo import cargar_turnos_demo


HTTPS = {"secure": True, "headers": {"host": "localhost"}}
RUTA = "/turnos/turno-demo-1/rtv/"
CONSULTA = "/tramites/tramite-demo-1/rtv/"


def usuario_con_rol(nombre, rol):
    usuario = User.objects.create_user(nombre)
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    return usuario


class RtvWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dueno = usuario_con_rol("titular-demo", "titular")
        cls.ajeno = usuario_con_rol("titular-ajeno", "titular")
        cls.inspector = usuario_con_rol("inspector-demo", "inspector")
        cls.emisor = usuario_con_rol("emisor-demo", "emisor")
        cargar_escenarios(str(cls.dueno.pk))
        cargar_turnos_demo()

    def _cliente(self, usuario=None, **opciones):
        cliente = Client(**opciones)
        if usuario:
            cliente.force_login(usuario)
        return cliente

    def _registrar(self, usuario, ruta=RUTA, **datos):
        return self._cliente(usuario).post(ruta, datos or {"resultado": "aprobada"}, **HTTPS)

    def test_inspector_registra_y_el_resultado_queda_persistido(self):
        respuesta = self._registrar(self.inspector)
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(TramiteRepositorioDjango().obtener("tramite-demo-1").rtv, RTV.APROBADA)
        self.assertEqual(RevisionRegistro.objects.get().inspector_id, str(self.inspector.pk))

    def test_rechazo_conserva_observaciones_y_pide_nueva_revision(self):
        self._registrar(self.inspector, resultado="rechazada", observaciones="frenos")
        respuesta = self._cliente(self.emisor).get(CONSULTA, **HTTPS)
        self.assertEqual(respuesta.json(), {
            "tramite_id": "tramite-demo-1", "resultado": "rechazada", "requiere_nueva_revision": True,
            "observaciones": ["Frenos fuera de tolerancia"],
        })

    def test_r28_accesos_denegados_no_guardan_resultado(self):
        self.assertEqual(self._registrar(None).status_code, 401)
        self.assertEqual(self._registrar(self.emisor).status_code, 403)
        self.assertEqual(self._registrar(self.dueno).status_code, 403)
        self.assertFalse(RevisionRegistro.objects.exists())

    def test_errores_de_entrada_y_turno_inexistente(self):
        self.assertEqual(self._registrar(self.inspector, "/turnos/turno-nada/rtv/").status_code, 404)
        self.assertEqual(self._registrar(self.inspector, resultado="pendiente").status_code, 400)
        self.assertEqual(self._registrar(self.inspector, resultado="rechazada").status_code, 400)
        extra = self._registrar(self.inspector, resultado="aprobada", inspector_id="1")
        self.assertEqual(extra.status_code, 400)
        self.assertFalse(RevisionRegistro.objects.exists())

    def test_un_resultado_registrado_no_se_sobrescribe(self):
        self._registrar(self.inspector, resultado="rechazada", observaciones="luces")
        self.assertEqual(self._registrar(self.inspector).status_code, 409)
        self.assertEqual(TramiteRepositorioDjango().obtener("tramite-demo-1").rtv, RTV.RECHAZADA)

    def test_consulta_limitada_al_personal_y_al_titular(self):
        self.assertEqual(self._cliente().get(CONSULTA, **HTTPS).status_code, 401)
        self.assertEqual(self._cliente(self.ajeno).get(CONSULTA, **HTTPS).status_code, 403)
        self.assertEqual(self._cliente(self.dueno).get(CONSULTA, **HTTPS).json()["resultado"], "pendiente")

    def test_consulta_consistente_si_se_registra_la_rtv_mientras_se_lee(self):
        leer = TramiteRepositorioDjango.obtener
        registrado = []

        def leer_y_registrar(repositorio, tramite_id):
            tramite = leer(repositorio, tramite_id)
            if not registrado:  # el rechazo se guarda justo después de la primera lectura
                registrado.append(True)
                RevisionRepositorioDjango().registrar(Revision(
                    tramite_id, "turno-demo-1", RTV.RECHAZADA, ("frenos",), str(self.inspector.pk), datetime.now(UTC)
                ))
            return tramite

        cliente = self._cliente(self.emisor)
        with patch.object(TramiteRepositorioDjango, "obtener", leer_y_registrar):
            respuesta = cliente.get(CONSULTA, **HTTPS)
        self.assertTrue(registrado)
        self.assertEqual(respuesta.json(), {
            "tramite_id": "tramite-demo-1", "resultado": "rechazada", "requiere_nueva_revision": True,
            "observaciones": ["Frenos fuera de tolerancia"],
        })

    def test_consulta_devuelve_pendiente_si_el_reinicio_borra_la_rtv_mientras_se_lee(self):
        registro = self._registrar(self.inspector, resultado="rechazada", observaciones="frenos")
        self.assertEqual(registro.status_code, 201)
        repositorio = TramiteRepositorioDjango()
        leer = repositorio.obtener

        def leer_y_reiniciar(tramite_id):
            tramite = leer(tramite_id)
            cargar_escenarios(str(self.dueno.pk), reiniciar=True)
            return tramite

        with (
            patch.object(repositorio, "obtener", side_effect=leer_y_reiniciar),
            patch("matriculacion.rtv.vistas.TramiteRepositorioDjango", return_value=repositorio),
        ):
            respuesta = self._cliente(self.emisor).get(CONSULTA, **HTTPS)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {
            "tramite_id": "tramite-demo-1", "resultado": "pendiente", "requiere_nueva_revision": False,
            "observaciones": [],
        })

    def test_registro_exige_csrf(self):
        cliente = self._cliente(self.inspector, enforce_csrf_checks=True)
        self.assertEqual(cliente.post(RUTA, {"resultado": "aprobada"}, **HTTPS).status_code, 403)
        self.assertFalse(RevisionRegistro.objects.exists())

    def test_la_base_rechaza_un_rechazo_sin_observaciones(self):
        with self.assertRaises(IntegrityError):
            RevisionRegistro.objects.create(
                tramite_id="tramite-demo-1", turno_id="turno-demo-1", resultado="rechazada", inspector_id="1"
            )


class RtvConcurrenteTests(TransactionTestCase):
    def test_registros_simultaneos_dejan_un_solo_resultado(self):
        cargar_escenarios("1")
        barrera = Barrier(10)

        def registrar(numero):
            try:
                barrera.wait()
                RevisionRepositorioDjango().registrar(Revision(
                    "tramite-demo-1", "turno-demo-1", RTV.APROBADA, (), str(numero), datetime.now(UTC)
                ))
                return True
            except ValueError:
                return False
            finally:
                connection.close()

        with ThreadPoolExecutor(10) as hilos:
            self.assertEqual(sum(hilos.map(registrar, range(10))), 1)
        self.assertEqual(RevisionRegistro.objects.count(), 1)
