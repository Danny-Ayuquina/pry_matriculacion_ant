"""Emisión y bitácora por HTTP y sobre PostgreSQL: R26, R27, R28, R34, R35."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db import DatabaseError, connection, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from matriculacion.consulta_pago.escenarios import cargar_escenarios
from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.dominio import RTV, Actor, Rol
from matriculacion.emision.aplicacion import EmitirDocumento
from matriculacion.emision.models import DocumentoEmitido, EventoBitacora
from matriculacion.emision.repositorios import BitacoraDjango, EmisionAntSimulada, detalle_documento, inspector_de
from matriculacion.rtv.aplicacion import Revision
from matriculacion.rtv.repositorios import RevisionRepositorioDjango


HTTPS = {"secure": True, "headers": {"host": "localhost"}}


def usuario_con_rol(nombre, *roles):
    usuario = User.objects.create_user(nombre)
    for rol in roles:
        usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    return usuario


def registrar_rtv(tramite_id, resultado, inspector_id):
    observaciones = ("frenos",) if resultado == RTV.RECHAZADA else ()
    RevisionRepositorioDjango().registrar(Revision(
        tramite_id, f"turno-{tramite_id}", resultado, observaciones, inspector_id, datetime.now(UTC)
    ))


class EmisionWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dueno = usuario_con_rol("titular-demo", "titular")
        cls.ajeno = usuario_con_rol("titular-ajeno", "titular")
        cls.inspector = usuario_con_rol("inspector-demo", "inspector")
        cls.emisor = usuario_con_rol("emisor-demo", "emisor")
        cls.auditor = usuario_con_rol("auditor-demo", "auditor")
        cls.doble_rol = usuario_con_rol("personal-demo", "inspector", "emisor")
        cargar_escenarios(str(cls.dueno.pk))
        registrar_rtv("tramite-demo-1", RTV.APROBADA, str(cls.inspector.pk))
        registrar_rtv("tramite-demo-3", RTV.RECHAZADA, str(cls.inspector.pk))

    def _cliente(self, usuario=None, **opciones):
        cliente = Client(**opciones)
        if usuario:
            cliente.force_login(usuario)
        return cliente

    def _emitir(self, usuario, tramite_id="tramite-demo-1", datos=None):
        return self._cliente(usuario).post(f"/tramites/{tramite_id}/emision/", datos or {}, **HTTPS)

    def test_r26_emisor_emite_el_comprobante_simulado_con_su_evento(self):
        respuesta = self._emitir(self.emisor)
        self.assertEqual(respuesta.status_code, 201)
        comprobante = respuesta.json()
        self.assertEqual(
            set(comprobante),
            {"referencia", "tramite_id", "documento", "placa", "periodo", "emitido_en", "simulacion", "leyenda"},
        )
        self.assertTrue(comprobante["simulacion"])
        self.assertIn("SIN VALIDEZ LEGAL", comprobante["leyenda"])
        self.assertRegex(comprobante["referencia"], r"^SIM-2026-[0-9A-F]{12}$")
        evento = EventoBitacora.objects.get(tipo="documento_emitido")
        self.assertEqual((evento.tramite_id, evento.actor_id), ("tramite-demo-1", str(self.emisor.pk)))
        # Repetir la emisión no crea otro documento ni otro evento.
        self.assertEqual(self._emitir(self.emisor).json()["referencia"], comprobante["referencia"])
        self.assertEqual(DocumentoEmitido.objects.count(), 1)
        self.assertEqual(EventoBitacora.objects.filter(tipo="documento_emitido").count(), 1)

    def test_r28_roles_distintos_de_emisor_no_generan_documento(self):
        for usuario, estado in ((self.inspector, 403), (self.doble_rol, 403), (self.dueno, 403), (self.auditor, 403)):
            with self.subTest(usuario=usuario.username):
                self.assertEqual(self._emitir(usuario).status_code, estado)
        self.assertEqual(self._emitir(None).status_code, 401)
        self.assertFalse(DocumentoEmitido.objects.exists())
        self.assertEqual(EventoBitacora.objects.filter(tipo="emision_rechazada").count(), 4)

    def test_r26_pago_pendiente_o_rtv_no_aprobada_no_generan_documento(self):
        # tramite-demo-2: RTV aprobada, pago pendiente. tramite-demo-3: pago confirmado, RTV rechazada.
        registrar_rtv("tramite-demo-2", RTV.APROBADA, str(self.inspector.pk))
        for tramite_id in ("tramite-demo-2", "tramite-demo-3"):
            with self.subTest(tramite_id=tramite_id):
                self.assertEqual(self._emitir(self.emisor, tramite_id).status_code, 409)
        self.assertFalse(DocumentoEmitido.objects.exists())

    def test_rtv_pendiente_no_genera_documento(self):
        cargar_escenarios(str(self.dueno.pk), reiniciar=True)
        self.assertEqual(self._emitir(self.emisor).status_code, 409)
        self.assertFalse(DocumentoEmitido.objects.exists())

    def test_rs07_la_ant_simulada_revalida_con_la_fila_bloqueada(self):
        pendiente = TramiteRepositorioDjango().obtener("tramite-demo-2")
        with self.assertRaises(ValueError):
            EmisionAntSimulada().emitir(pendiente)
        self.assertFalse(DocumentoEmitido.objects.exists())

    def test_entrada_rechaza_campos_tramite_inexistente_y_exige_csrf(self):
        self.assertEqual(self._emitir(self.emisor, datos={"rtv": "aprobada"}).status_code, 400)
        self.assertEqual(self._emitir(self.emisor, "tramite-nada").status_code, 404)
        cliente = self._cliente(self.emisor, enforce_csrf_checks=True)
        self.assertEqual(cliente.post("/tramites/tramite-demo-1/emision/", **HTTPS).status_code, 403)
        self.assertFalse(DocumentoEmitido.objects.exists())

    def test_titular_dueno_y_emisor_ven_el_comprobante(self):
        ruta = "/tramites/tramite-demo-1/documento/"
        self.assertEqual(self._cliente(self.dueno).get(ruta, **HTTPS).status_code, 404)
        referencia = self._emitir(self.emisor).json()["referencia"]
        for usuario in (self.dueno, self.emisor):
            with self.subTest(usuario=usuario.username):
                self.assertEqual(self._cliente(usuario).get(ruta, **HTTPS).json()["referencia"], referencia)
        for usuario in (self.ajeno, self.inspector):
            with self.subTest(usuario=usuario.username):
                self.assertEqual(self._cliente(usuario).get(ruta, **HTTPS).status_code, 403)

    def test_r35_solo_el_auditor_lee_la_bitacora(self):
        self._emitir(self.emisor)
        ruta = "/tramites/tramite-demo-1/bitacora/"
        for usuario in (self.emisor, self.inspector, self.dueno):
            with self.subTest(usuario=usuario.username):
                self.assertEqual(self._cliente(usuario).get(ruta, **HTTPS).status_code, 403)
        respuesta = self._cliente(self.auditor).get(ruta, **HTTPS).json()
        self.assertEqual([e["tipo"] for e in respuesta["eventos"]], ["documento_emitido"])
        self.assertEqual(set(respuesta["eventos"][0]), {"tipo", "actor_id", "ocurrido_en"})
        self.assertTrue(EventoBitacora.objects.filter(tipo="bitacora_consultada", actor_id=str(self.auditor.pk)).exists())

    def test_r34_la_bitacora_rechaza_update_y_delete(self):
        self._emitir(self.emisor)
        for operacion in (
            lambda: EventoBitacora.objects.update(actor_id="otro"),
            lambda: EventoBitacora.objects.all().delete(),
        ):
            with self.subTest(operacion=operacion), self.assertRaises(DatabaseError), transaction.atomic():
                operacion()
        self.assertEqual(EventoBitacora.objects.get(tipo="documento_emitido").actor_id, str(self.emisor.pk))

    def test_r34_eventos_sin_datos_personales(self):
        columnas = {c.name for c in connection.introspection.get_table_description(connection.cursor(), "bitacora_evento")}
        self.assertEqual(columnas, {"id", "tipo", "tramite_id", "actor_id", "ocurrido_en"})

    def test_reinicio_borra_documentos_de_la_demo_y_conserva_la_bitacora(self):
        self._emitir(self.emisor)
        cargar_escenarios(str(self.dueno.pk), reiniciar=True)
        self.assertFalse(DocumentoEmitido.objects.exists())
        self.assertTrue(EventoBitacora.objects.filter(tipo="documento_emitido").exists())

    def _reiniciar_al_leer_el_documento(self, referencia):
        cargar_escenarios(str(self.dueno.pk), reiniciar=True)
        return detalle_documento(referencia)

    def test_emision_responde_409_si_el_reinicio_borra_el_comprobante_antes_de_responder(self):
        cliente = self._cliente(self.emisor, raise_request_exception=False)
        with patch("matriculacion.emision.vistas.detalle_documento", side_effect=self._reiniciar_al_leer_el_documento):
            respuesta = cliente.post("/tramites/tramite-demo-1/emision/", {}, **HTTPS)
        self.assertEqual(respuesta.status_code, 409)
        self.assertFalse(DocumentoEmitido.objects.exists())
        self.assertTrue(EventoBitacora.objects.filter(tipo="documento_emitido").exists())

    def test_consulta_responde_404_si_el_reinicio_borra_el_comprobante_mientras_se_lee(self):
        self.assertEqual(self._emitir(self.emisor).status_code, 201)
        cliente = self._cliente(self.dueno, raise_request_exception=False)
        with patch("matriculacion.emision.vistas.detalle_documento", side_effect=self._reiniciar_al_leer_el_documento):
            respuesta = cliente.get("/tramites/tramite-demo-1/documento/", **HTTPS)
        self.assertEqual(respuesta.status_code, 404)
        self.assertFalse(DocumentoEmitido.objects.exists())


class EmisionConcurrenteTests(TransactionTestCase):
    def test_emisiones_simultaneas_dejan_un_documento_y_un_evento(self):
        cargar_escenarios("1")
        registrar_rtv("tramite-demo-1", RTV.APROBADA, "9")
        emisor = Actor("emisor", frozenset({Rol.EMISOR}))
        barrera = Barrier(10)

        def emitir(_):
            try:
                barrera.wait()
                return EmitirDocumento(
                    TramiteRepositorioDjango(), EmisionAntSimulada(), BitacoraDjango(), inspector_de,
                    timezone.now, transaction.atomic,
                ).ejecutar(emisor, "tramite-demo-1").referencia
            finally:
                connection.close()

        with ThreadPoolExecutor(10) as hilos:
            referencias = set(hilos.map(emitir, range(10)))
        self.assertEqual(len(referencias), 1)
        self.assertEqual(DocumentoEmitido.objects.count(), 1)
        self.assertEqual(EventoBitacora.objects.filter(tipo="documento_emitido").count(), 1)
