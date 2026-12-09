"""Entrada HTTP de consulta y pago: R06, R08, R13 y titularidad (RS08)."""

from django.contrib.auth.models import Group, User
from urllib.parse import urlencode

from django.test import Client, TestCase
from django.utils.crypto import get_random_string

from matriculacion.consulta_pago.datos_demo import CUENTA_TITULAR_AJENO, CUENTA_TITULAR_DEMO
from matriculacion.consulta_pago.escenarios import cargar_escenarios
from matriculacion.consulta_pago.models import PagoSimulado


HTTPS = {"secure": True, "headers": {"host": "localhost"}}
CLAVE = "clave-http-00000000000001"


class ConsultaPagoWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        titular = Group.objects.create(name="titular")
        cls.dueno = User.objects.create_user(CUENTA_TITULAR_DEMO)
        cls.ajeno = User.objects.create_user(CUENTA_TITULAR_AJENO)
        cls.inspector = User.objects.create_user("inspector-demo")
        cls.inspector.groups.add(Group.objects.create(name="inspector"))
        for usuario in (cls.dueno, cls.ajeno):
            usuario.groups.add(titular)
        cargar_escenarios(str(cls.dueno.pk))

    def _cliente(self, usuario=None):
        cliente = Client()
        if usuario:
            cliente.force_login(usuario)
        return cliente

    def _pagar(self, cliente, tramite_id="tramite-demo-2", clave=CLAVE, datos=None):
        cabeceras = {**HTTPS["headers"], "Idempotency-Key": clave}
        return cliente.post(f"/tramites/{tramite_id}/pago/", datos or {}, secure=True, headers=cabeceras)

    def test_r08_consulta_publica_sin_datos_del_titular_ni_montos(self):
        respuesta = self._cliente().get("/consulta/", {"placa": "DEMO-002"}, **HTTPS)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(),
            {"marca": "Marca Demo", "modelo": "Modelo Dos", "anio": 2018, "clase": "Camioneta", "vigencia": "2026-12-31"},
        )
        cuerpo = respuesta.content.decode()
        for dato in ("titular", "cedula", "nombre", "direccion", "telefono", "85.40", "12.00", "monto", "pago"):
            with self.subTest(dato=dato):
                self.assertNotIn(dato, cuerpo)

    def test_consulta_publica_valida_la_placa(self):
        cliente = self._cliente()
        self.assertEqual(cliente.get("/consulta/", {"placa": "<script>"}, **HTTPS).status_code, 400)
        self.assertEqual(cliente.get("/consulta/", {"placa": "ZZZ-999"}, **HTTPS).status_code, 404)
        self.assertEqual(cliente.post("/consulta/", {"placa": "DEMO-001"}, **HTTPS).status_code, 405)

    def test_valores_requieren_sesion_y_titularidad(self):
        ruta = "/tramites/tramite-demo-2/valores/"
        self.assertEqual(self._cliente().get(ruta, **HTTPS).status_code, 401)
        self.assertEqual(self._cliente(self.ajeno).get(ruta, **HTTPS).status_code, 403)
        self.assertEqual(self._cliente(self.inspector).get(ruta, **HTTPS).status_code, 403)
        self.assertEqual(self._cliente(self.dueno).get("/tramites/tramite-nada/valores/", **HTTPS).status_code, 404)
        respuesta = self._cliente(self.dueno).get(ruta, **HTTPS)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["total"], "97.40")
        self.assertEqual(respuesta.json()["pago"], "pendiente")

    def test_abrir_tramite_sin_deuda_y_con_lista_blanca(self):
        cliente = self._cliente(self.dueno)
        respuesta = cliente.post("/tramites/", {"placa": "DEMO-001"}, **HTTPS)
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.json()["tramite_id"], "tramite-demo-1")
        self.assertEqual(respuesta.json()["pago"], "sin_deuda")
        extra = cliente.post("/tramites/", {"placa": "DEMO-001", "ingresos": "1000"}, **HTTPS)
        self.assertEqual(extra.status_code, 400)
        self.assertEqual(self._cliente(self.ajeno).post("/tramites/", {"placa": "DEMO-001"}, **HTTPS).status_code, 403)

    def test_r13_confirmacion_repetida_por_http_registra_un_pago(self):
        cliente = self._cliente(self.dueno)
        for _ in range(5):
            respuesta = self._pagar(cliente)
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.json(), {"tramite_id": "tramite-demo-2", "pago": "confirmado"})
        self.assertEqual(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").count(), 1)
        valores = cliente.get("/tramites/tramite-demo-2/valores/", **HTTPS).json()
        self.assertEqual(valores["pago"], "confirmado")

    def test_r06_el_pago_rechaza_datos_de_tarjeta(self):
        cliente = self._cliente(self.dueno)
        tarjeta = {"numero_tarjeta": "4111111111111111", "cvv": "123"}
        self.assertEqual(self._pagar(cliente, datos=tarjeta).status_code, 400)
        json = cliente.post(
            "/tramites/tramite-demo-2/pago/", '{"cvv": "123"}', content_type="application/json",
            secure=True, headers={**HTTPS["headers"], "Idempotency-Key": CLAVE},
        )
        self.assertEqual(json.status_code, 400)
        self.assertFalse(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").exists())

    def test_pago_valida_clave_titular_y_estado(self):
        cliente = self._cliente(self.dueno)
        self.assertEqual(self._pagar(cliente, clave="").status_code, 400)
        self.assertEqual(self._pagar(cliente, "tramite-demo-1").status_code, 409)
        self.assertEqual(self._pagar(self._cliente(self.ajeno)).status_code, 403)
        self.assertEqual(self._pagar(self._cliente()).status_code, 401)
        self.assertFalse(PagoSimulado.objects.filter(tramite_id__in=["tramite-demo-1", "tramite-demo-2"]).exists())

    def test_pago_exige_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.dueno)
        self.assertEqual(self._pagar(cliente).status_code, 403)
        self.assertFalse(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").exists())


class EscrituraConCsrfTests(TestCase):
    """Formularios reales con CSRF activo: Django ya leyó el cuerpo al validar el token."""

    @classmethod
    def setUpTestData(cls):
        cls.dueno = User.objects.create_user(CUENTA_TITULAR_DEMO)
        cls.dueno.groups.add(Group.objects.create(name="titular"))
        cargar_escenarios(str(cls.dueno.pk))

    def setUp(self):
        self.token = get_random_string(32)
        self.cliente = Client(enforce_csrf_checks=True)
        self.cliente.force_login(self.dueno)
        self.cliente.cookies["csrftoken"] = self.token
        self.cabeceras = {"host": "localhost", "origin": "https://localhost"}

    def _enviar(self, ruta, campos, formato, **cabeceras):
        datos = {**campos, "csrfmiddlewaretoken": self.token}
        extra = {"content_type": "application/x-www-form-urlencoded"} if formato == "urlencoded" else {}
        cuerpo = urlencode(datos) if formato == "urlencoded" else datos
        return self.cliente.post(ruta, cuerpo, secure=True, headers={**self.cabeceras, **cabeceras}, **extra)

    def test_abrir_y_pagar_con_csrf_en_ambos_formatos_de_formulario(self):
        for formato in ("multipart", "urlencoded"):
            with self.subTest(formato=formato):
                abierto = self._enviar("/tramites/", {"placa": "DEMO-001"}, formato)
                self.assertEqual(abierto.status_code, 201)
                pagado = self._enviar(
                    "/tramites/tramite-demo-2/pago/", {}, formato, **{"Idempotency-Key": f"clave-{formato}-000000001"}
                )
                self.assertEqual(pagado.status_code, 200)
                self.assertEqual(pagado.json()["pago"], "confirmado")
        self.assertEqual(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").count(), 1)

    def test_lista_blanca_con_csrf_en_ambos_formatos_de_formulario(self):
        for formato in ("multipart", "urlencoded"):
            with self.subTest(formato=formato):
                extra = self._enviar("/tramites/", {"placa": "DEMO-001", "ingresos": "1000"}, formato)
                self.assertEqual(extra.status_code, 400)
                tarjeta = self._enviar(
                    "/tramites/tramite-demo-2/pago/", {"cvv": "123"}, formato, **{"Idempotency-Key": CLAVE}
                )
                self.assertEqual(tarjeta.status_code, 400)
        self.assertFalse(PagoSimulado.objects.filter(tramite_id="tramite-demo-2").exists())
