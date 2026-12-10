"""EmitirDocumento y bitácora con dobles que respetan los puertos (sin base de datos): R26, R28, R35."""

from dataclasses import replace
from datetime import UTC, datetime
from unittest import TestCase

from matriculacion.consulta_pago.aplicacion import TramiteNoEncontrado
from matriculacion.consulta_pago.datos_demo import tramites_demo
from matriculacion.dominio import RTV, Actor, Pago, Rol
from matriculacion.emision.aplicacion import (
    BITACORA_CONSULTADA,
    DOCUMENTO_EMITIDO,
    EMISION_RECHAZADA,
    ConsultarBitacora,
    ConsultarDocumento,
    DocumentoNoEncontrado,
    DocumentoYaEmitido,
    EmitirDocumento,
)
from matriculacion.puertos import Documento


AHORA = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
TITULAR = Actor("1", frozenset({Rol.TITULAR}))
INSPECTOR = Actor("inspector", frozenset({Rol.INSPECTOR}))
EMISOR = Actor("emisor", frozenset({Rol.EMISOR}))
AUDITOR = Actor("auditor", frozenset({Rol.AUDITOR}))
DOBLE_ROL = Actor("personal", frozenset({Rol.INSPECTOR, Rol.EMISOR}))


class Dobles:
    def __init__(self):
        self.tramites = tramites_demo(TITULAR.id)
        self.tramites["tramite-demo-1"] = replace(self.tramites["tramite-demo-1"], rtv=RTV.APROBADA)
        self.documentos = {}
        self.eventos = []
        self.inspectores = {"tramite-demo-1": INSPECTOR.id}

    def obtener(self, tramite_id):
        return self.tramites.get(tramite_id)

    def emitir(self, tramite):
        if tramite.id in self.documentos:
            raise DocumentoYaEmitido(tramite.id)
        self.documentos[tramite.id] = Documento(f"SIM-2026-{len(self.documentos):012d}", tramite.id)
        return self.documentos[tramite.id]

    def registrar(self, evento):
        self.eventos.append(evento)

    def tipos(self):
        return [e.tipo for e in self.eventos]


class Emision:
    """Separa los dobles de trámites y documentos, que comparten el método obtener."""

    def __init__(self, dobles):
        self.dobles = dobles

    def obtener(self, tramite_id):
        return self.dobles.documentos.get(tramite_id)

    def emitir(self, tramite):
        return self.dobles.emitir(tramite)


class EmitirDocumentoTests(TestCase):
    def setUp(self):
        self.dobles = Dobles()
        self.emitir = EmitirDocumento(
            self.dobles, Emision(self.dobles), self.dobles, self.dobles.inspectores.get, lambda: AHORA
        )

    def test_r26_emisor_con_pago_al_dia_y_rtv_aprobada_genera_comprobante_y_evento(self):
        documento = self.emitir.ejecutar(EMISOR, "tramite-demo-1")
        self.assertEqual(documento.tramite_id, "tramite-demo-1")
        self.assertTrue(documento.referencia.startswith("SIM-"))
        self.assertEqual(len(self.dobles.eventos), 1)
        evento = self.dobles.eventos[0]
        self.assertEqual(
            (evento.tipo, evento.tramite_id, evento.actor_id, evento.ocurrido_en),
            (DOCUMENTO_EMITIDO, "tramite-demo-1", EMISOR.id, AHORA),
        )

    def test_r28_cada_rol_distinto_de_emisor_es_rechazado(self):
        for actor in (INSPECTOR, DOBLE_ROL, TITULAR, AUDITOR):
            with self.subTest(actor=actor.id), self.assertRaises(PermissionError):
                self.emitir.ejecutar(actor, "tramite-demo-1")
        self.assertEqual(self.dobles.documentos, {})
        self.assertEqual(self.dobles.tipos(), [EMISION_RECHAZADA] * 4)

    def test_r26_pago_pendiente_bloquea_aunque_la_rtv_este_aprobada(self):
        self.dobles.tramites["tramite-demo-2"] = replace(self.dobles.tramites["tramite-demo-2"], rtv=RTV.APROBADA)
        with self.assertRaises(ValueError):
            self.emitir.ejecutar(EMISOR, "tramite-demo-2")
        self.assertEqual(self.dobles.documentos, {})

    def test_r26_rtv_pendiente_o_rechazada_bloquea_con_pago_al_dia(self):
        for rtv in (RTV.PENDIENTE, RTV.RECHAZADA):
            self.dobles.tramites["tramite-demo-3"] = replace(self.dobles.tramites["tramite-demo-3"], rtv=rtv)
            with self.subTest(rtv=rtv), self.assertRaises(ValueError):
                self.emitir.ejecutar(EMISOR, "tramite-demo-3")
        self.assertEqual(self.dobles.documentos, {})
        self.assertEqual(self.dobles.tipos(), [EMISION_RECHAZADA] * 2)

    def test_rs15_quien_registro_la_rtv_no_emite_aunque_hoy_sea_emisor(self):
        cambio_de_rol = Actor(INSPECTOR.id, frozenset({Rol.EMISOR}))
        with self.assertRaises(PermissionError):
            self.emitir.ejecutar(cambio_de_rol, "tramite-demo-1")
        self.assertEqual(self.dobles.documentos, {})

    def test_una_segunda_emision_devuelve_el_mismo_documento_sin_otro_evento(self):
        primero = self.emitir.ejecutar(EMISOR, "tramite-demo-1")
        self.assertEqual(self.emitir.ejecutar(EMISOR, "tramite-demo-1"), primero)
        self.assertEqual(self.dobles.tipos(), [DOCUMENTO_EMITIDO])

    def test_tramite_inexistente_no_genera_documento_ni_evento(self):
        with self.assertRaises(TramiteNoEncontrado):
            self.emitir.ejecutar(EMISOR, "tramite-nada")
        self.assertEqual((self.dobles.documentos, self.dobles.eventos), ({}, []))


class ConsultasTests(TestCase):
    def setUp(self):
        self.dobles = Dobles()
        EmitirDocumento(
            self.dobles, Emision(self.dobles), self.dobles, self.dobles.inspectores.get, lambda: AHORA
        ).ejecutar(EMISOR, "tramite-demo-1")

    def test_documento_visible_para_el_titular_dueno_y_el_emisor(self):
        consultar = ConsultarDocumento(self.dobles, Emision(self.dobles))
        for actor in (TITULAR, EMISOR):
            with self.subTest(actor=actor.id):
                self.assertEqual(consultar.ejecutar(actor, "tramite-demo-1").tramite_id, "tramite-demo-1")
        for actor in (Actor("2", frozenset({Rol.TITULAR})), INSPECTOR, AUDITOR):
            with self.subTest(actor=actor.id), self.assertRaises(PermissionError):
                consultar.ejecutar(actor, "tramite-demo-1")
        with self.assertRaises(DocumentoNoEncontrado):
            consultar.ejecutar(TITULAR, "tramite-demo-3")

    def test_r35_solo_el_auditor_lee_la_bitacora_y_su_lectura_queda_registrada(self):
        class Bitacora:
            def __init__(self, dobles):
                self.dobles = dobles

            def eventos(self, tramite_id):
                return [e for e in self.dobles.eventos if e.tramite_id == tramite_id]

            def registrar(self, evento):
                self.dobles.registrar(evento)

        consultar = ConsultarBitacora(Bitacora(self.dobles), lambda: AHORA)
        for actor in (EMISOR, INSPECTOR, TITULAR):
            with self.subTest(actor=actor.id), self.assertRaises(PermissionError):
                consultar.ejecutar(actor, "tramite-demo-1")
        eventos = consultar.ejecutar(AUDITOR, "tramite-demo-1")
        self.assertEqual([e.tipo for e in eventos], [DOCUMENTO_EMITIDO])
        self.assertEqual(self.dobles.tipos(), [DOCUMENTO_EMITIDO, BITACORA_CONSULTADA])
