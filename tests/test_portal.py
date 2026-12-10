from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from matriculacion.consulta_pago.models import PagoSimulado, TramiteRegistro
from matriculacion.emision.models import DocumentoEmitido, EventoBitacora
from matriculacion.rtv.models import RevisionRegistro
from matriculacion.turnos.models import HorarioCentro, TurnoRegistro
from matriculacion.web.models import CredencialTOTP
from matriculacion.web.seguridad import MAX_INTENTOS_FALLIDOS
from matriculacion.web.totp import codigo_totp, generar_secreto_base32


HOST = {"secure": True, "headers": {"Host": "localhost", "Origin": "https://localhost"}}
CLAVE = "Una-clave-unicamente-para-la-prueba-475"


class PortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model()
        cls.titular = usuarios.objects.create_user("titular-prueba", password=CLAVE)
        cls.titular.groups.add(Group.objects.create(name="titular"))
        cls.auditor = usuarios.objects.create_user("auditor-prueba")
        cls.auditor.groups.add(Group.objects.create(name="auditor"))
        TramiteRegistro.objects.create(
            id="tramite-propio", titular_id=str(cls.titular.pk), placa="DEMO-004", periodo=2026,
            pago="sin_deuda", monto_pendiente=0,
        )
        TramiteRegistro.objects.create(
            id="tramite-de-otra-persona", titular_id=str(cls.auditor.pk), placa="DEMO-005", periodo=2026,
            pago="sin_deuda", monto_pendiente=0,
        )

    def test_portal_exige_login_y_se_puede_cerrar_sesion_con_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        inicio = reverse("inicio")
        self.assertRedirects(
            cliente.get(inicio, **HOST), "/ingresar/?next=/panel/", fetch_redirect_response=False
        )
        login = reverse("ingresar")
        formulario = cliente.get(login, **HOST)
        self.assertContains(formulario, "Inicia sesión")
        datos = {"username": self.titular.username, "password": CLAVE}
        self.assertEqual(cliente.post(login, datos, **HOST).status_code, 403)
        datos["csrfmiddlewaretoken"] = cliente.cookies["csrftoken"].value
        self.assertRedirects(cliente.post(login, datos, **HOST), inicio, fetch_redirect_response=False)
        panel = cliente.get(inicio, **HOST)
        self.assertContains(panel, 'id="panel-titular"')
        self.assertContains(panel, "tramite-propio")
        self.assertNotContains(panel, "tramite-de-otra-persona")
        self.assertNotContains(panel, 'id="panel-auditor"')
        salir = reverse("salir")
        self.assertEqual(cliente.get(salir, **HOST).status_code, 405)
        self.assertRedirects(
            cliente.post(salir, {"csrfmiddlewaretoken": cliente.cookies["csrftoken"].value}, **HOST),
            login, fetch_redirect_response=False,
        )
        self.assertEqual(cliente.get(inicio, **HOST).status_code, 302)

    def test_el_publico_accede_a_la_consulta_y_puede_ir_al_login(self):
        pagina = self.client.get("/", **HOST)
        self.assertContains(pagina, 'id="consulta-publica"')
        self.assertContains(pagina, f'href="{reverse("ingresar")}"')
        self.assertNotContains(pagina, 'id="panel-titular"')
        respuesta = self.client.get(reverse("consulta_publica"), {"placa": "DEMO-002"}, **HOST)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(set(respuesta.json()), {"marca", "modelo", "anio", "clase", "vigencia"})

    def test_auditor_solo_ve_su_modulo(self):
        self.client.force_login(self.auditor)
        panel = self.client.get(reverse("inicio"), **HOST)
        self.assertContains(panel, 'id="panel-auditor"')
        self.assertNotContains(panel, 'id="panel-titular"')
        self.assertNotContains(panel, 'id="panel-emisor"')

    def test_preparar_demo_crea_cuentas_con_clave_y_datos_persistentes(self):
        salida = StringIO()
        call_command("preparar_demo_web", stdout=salida)
        usuarios = get_user_model()
        cuentas = {
            "titular-demo": "titular", "inspector-demo": "inspector",
            "emisor-demo": "emisor", "auditor-demo": "auditor",
        }
        for nombre, rol in cuentas.items():
            usuario = usuarios.objects.get(username=nombre)
            self.assertTrue(usuario.has_usable_password())
            self.assertTrue(usuario.groups.filter(name=rol).exists())
        self.assertGreater(HorarioCentro.objects.count(), 0)
        self.assertEqual(TurnoRegistro.objects.count(), 2)
        self.assertEqual(RevisionRegistro.objects.count(), 2)
        self.assertEqual(DocumentoEmitido.objects.count(), 1)
        self.assertEqual(EventoBitacora.objects.filter(tipo="documento_emitido").count(), 1)
        self.assertEqual(PagoSimulado.objects.count(), 1)
        hash_original = usuarios.objects.get(username="titular-demo").password
        call_command("preparar_demo_web", stdout=StringIO())
        self.assertEqual(DocumentoEmitido.objects.count(), 1)
        self.assertEqual(usuarios.objects.get(username="titular-demo").password, hash_original)

    def test_demo_recorre_los_modulos_con_login_real_y_datos_de_postgresql(self):
        salida = StringIO()
        call_command("preparar_demo_web", stdout=salida)
        claves = dict(linea.split("\t", 1) for linea in salida.getvalue().splitlines() if "-demo\t" in linea)

        def ingresar(rol):
            nombre = f"{rol}-demo"
            cliente = Client(enforce_csrf_checks=True)
            cliente.get(reverse("ingresar"), **HOST)
            respuesta = cliente.post(reverse("ingresar"), {
                "username": nombre, "password": claves[nombre],
                "csrfmiddlewaretoken": cliente.cookies["csrftoken"].value,
            }, **HOST)
            if rol in {"titular", "inspector", "emisor", "auditor"}:
                self.assertEqual(respuesta.url, reverse("ingresar_mfa"))
                cliente.get(reverse("ingresar_mfa"), **HOST)
                secreto = CredencialTOTP.objects.get(user__username=nombre).secreto_base32
                respuesta = cliente.post(reverse("ingresar_mfa"), {
                    "codigo": codigo_totp(secreto),
                    "csrfmiddlewaretoken": cliente.cookies["csrftoken"].value,
                }, **HOST)
            self.assertEqual(respuesta.url, reverse("inicio"))
            self.assertContains(cliente.get(reverse("inicio"), **HOST), f'id="panel-{rol}"')
            return cliente

        def enviar(cliente, ruta, datos=None, **cabeceras):
            headers = {**HOST["headers"], "X-CSRFToken": cliente.cookies["csrftoken"].value, **cabeceras}
            return cliente.post(ruta, datos or {}, secure=True, headers=headers)

        titular = ingresar("titular")
        consulta = titular.get(reverse("consulta_publica"), {"placa": "DEMO-002"}, **HOST)
        self.assertEqual(consulta.status_code, 200)
        tramite = enviar(titular, reverse("abrir_tramite"), {"placa": "DEMO-002"}).json()["tramite_id"]
        cita = reverse("turno_del_tramite", args=[tramite])
        fecha = (timezone.localdate() + timedelta(days=1)).isoformat()
        agenda = {"centro_id": "centro-demo", "fecha": fecha, "hora": "20:30"}
        self.assertEqual(enviar(titular, cita, agenda).status_code, 409)
        self.assertEqual(enviar(titular, reverse("confirmar_pago", args=[tramite]),
                               **{"Idempotency-Key": "clave-integracion-portal-002"}).status_code, 200)
        turno = enviar(titular, cita, agenda)
        self.assertEqual(turno.status_code, 201)
        self.assertEqual(turno.json()["hora"], "20:30")
        turno_id = turno.json()["turno_id"]

        inspector = ingresar("inspector")
        self.assertContains(inspector.get(reverse("inicio"), **HOST), turno_id)
        self.assertEqual(enviar(inspector, reverse("registrar_rtv", args=[turno_id]),
                               {"resultado": "aprobada"}).status_code, 201)
        emisor = ingresar("emisor")
        documento = enviar(emisor, reverse("emitir_documento", args=[tramite]))
        self.assertEqual(documento.status_code, 201)
        self.assertTrue(documento.json()["simulacion"])
        self.assertEqual(titular.get(reverse("documento_emitido", args=[tramite]), **HOST).json()["referencia"],
                         documento.json()["referencia"])

        auditor = ingresar("auditor")
        eventos = auditor.get(reverse("bitacora_tramite", args=[tramite]), **HOST).json()["eventos"]
        self.assertEqual([evento["tipo"] for evento in eventos], ["documento_emitido"])

    def test_rediseno_conserva_flujo_y_elementos_por_rol(self):
        call_command("preparar_demo_web", stdout=StringIO())
        usuarios = get_user_model()

        publica = self.client.get(reverse("publico"), **HOST)
        self.assertContains(publica, 'data-placa-demo="PBA-4821"')
        self.assertContains(publica, 'data-placa-demo="DEMO-002"')
        self.assertContains(publica, 'id="reloj-ecuador"')
        self.assertContains(publica, 'id="cta-post-consulta"')
        self.assertContains(publica, 'id="flujo-renovacion"')

        consulta_real = self.client.get(reverse("consulta_publica"), {"placa": "PBA-4821"}, **HOST)
        self.assertEqual(consulta_real.status_code, 200)
        self.assertEqual(consulta_real.json()["marca"], "Chevrolet")

        ingreso = self.client.get(reverse("ingresar"), **HOST)
        self.assertContains(ingreso, 'id="form-login"')
        self.assertContains(ingreso, 'id="toggle-clave"')

        self.client.force_login(usuarios.objects.get(username="titular-demo"))
        panel_titular = self.client.get(reverse("inicio"), **HOST)
        self.assertContains(panel_titular, 'id="stepper-titular"')
        self.assertContains(panel_titular, 'id="placas-titular"')
        self.assertContains(panel_titular, 'data-placa-abrir="PBA-4821"')
        self.assertContains(panel_titular, 'id="guia-siguiente-paso"')
        self.assertContains(panel_titular, 'id="imprimir-documento"')
        self.assertNotContains(panel_titular, 'id="panel-emisor"')

        self.client.force_login(usuarios.objects.get(username="inspector-demo"))
        panel_inspector = self.client.get(reverse("inicio"), **HOST)
        self.assertContains(panel_inspector, 'id="panel-inspector"')
        self.assertContains(panel_inspector, 'id="contador-defectos"')

        self.client.force_login(usuarios.objects.get(username="emisor-demo"))
        panel_emisor = self.client.get(reverse("inicio"), **HOST)
        self.assertContains(panel_emisor, 'id="panel-emisor"')
        self.assertContains(panel_emisor, 'id="requisitos-emisor"')
        self.assertContains(panel_emisor, 'id="imprimir-documento-emisor"')

        self.client.force_login(usuarios.objects.get(username="auditor-demo"))
        panel_auditor = self.client.get(reverse("inicio"), **HOST)
        self.assertContains(panel_auditor, 'id="panel-auditor"')
        self.assertContains(panel_auditor, 'data-tramite-auditor="tramite-demo-1"')

    def test_personal_no_entra_sin_totp_y_rechaza_codigo_invalido_o_repetido(self):
        usuarios = get_user_model()
        emisor = usuarios.objects.create_user("emisor-mfa", password=CLAVE)
        emisor.groups.add(Group.objects.get_or_create(name="emisor")[0])

        cliente = Client(enforce_csrf_checks=True)
        cliente.get(reverse("ingresar"), **HOST)
        resp = cliente.post(reverse("ingresar"), {
            "username": "emisor-mfa", "password": CLAVE,
            "csrfmiddlewaretoken": cliente.cookies["csrftoken"].value,
        }, **HOST)
        self.assertEqual(resp.url, reverse("ingresar_mfa"))
        self.assertEqual(cliente.get(reverse("inicio"), **HOST).status_code, 302)
        self.assertEqual(cliente.get(reverse("ingresar_mfa"), **HOST).status_code, 403)

        secreto = generar_secreto_base32()
        CredencialTOTP.objects.create(user=emisor, secreto_base32=secreto, habilitado=True)
        cliente.get(reverse("ingresar_mfa"), **HOST)
        mal = cliente.post(reverse("ingresar_mfa"), {
            "codigo": "000000" if codigo_totp(secreto) != "000000" else "111111",
            "csrfmiddlewaretoken": cliente.cookies["csrftoken"].value,
        }, **HOST)
        self.assertEqual(mal.status_code, 200)
        self.assertContains(mal, "El código TOTP es incorrecto")
        self.assertEqual(cliente.get(reverse("inicio"), **HOST).status_code, 302)

        codigo_valido = codigo_totp(secreto)
        ok = cliente.post(reverse("ingresar_mfa"), {
            "codigo": codigo_valido,
            "csrfmiddlewaretoken": cliente.cookies["csrftoken"].value,
        }, **HOST)
        self.assertEqual(ok.url, reverse("inicio"))
        self.assertContains(cliente.get(reverse("inicio"), **HOST), 'id="panel-emisor"')

        # Reutilizar el mismo código en la misma ventana de 30s debe fallar.
        cliente2 = Client(enforce_csrf_checks=True)
        cliente2.get(reverse("ingresar"), **HOST)
        cliente2.post(reverse("ingresar"), {
            "username": "emisor-mfa", "password": CLAVE,
            "csrfmiddlewaretoken": cliente2.cookies["csrftoken"].value,
        }, **HOST)
        repetido = cliente2.post(reverse("ingresar_mfa"), {
            "codigo": codigo_valido,
            "csrfmiddlewaretoken": cliente2.cookies["csrftoken"].value,
        }, **HOST)
        self.assertEqual(repetido.status_code, 200)
        self.assertContains(repetido, "ya fue utilizado")

    def test_bloqueo_por_intentos_fallidos_en_login_y_totp(self):
        usuarios = get_user_model()
        inspector = usuarios.objects.create_user("inspector-bloqueo", password=CLAVE)
        inspector.groups.add(Group.objects.get_or_create(name="inspector")[0])
        secreto = generar_secreto_base32()
        CredencialTOTP.objects.create(user=inspector, secreto_base32=secreto, habilitado=True)

        cliente = Client(enforce_csrf_checks=True)
        cliente.get(reverse("ingresar"), **HOST)
        for _ in range(MAX_INTENTOS_FALLIDOS):
            resp = cliente.post(reverse("ingresar"), {
                "username": "inspector-bloqueo", "password": "Clave-incorrecta-12345",
                "csrfmiddlewaretoken": cliente.cookies["csrftoken"].value,
            }, **HOST)
        self.assertEqual(resp.status_code, 429)
        bloqueado = cliente.post(reverse("ingresar"), {
            "username": "inspector-bloqueo", "password": CLAVE,
            "csrfmiddlewaretoken": cliente.cookies["csrftoken"].value,
        }, **HOST)
        self.assertEqual(bloqueado.status_code, 429)

        # Ahora probamos bloqueo en el paso TOTP con otra cuenta de personal.
        auditor = usuarios.objects.create_user("auditor-bloqueo", password=CLAVE)
        auditor.groups.add(Group.objects.get_or_create(name="auditor")[0])
        secreto_aud = generar_secreto_base32()
        CredencialTOTP.objects.create(user=auditor, secreto_base32=secreto_aud, habilitado=True)

        cliente2 = Client(enforce_csrf_checks=True)
        cliente2.get(reverse("ingresar"), **HOST)
        cliente2.post(reverse("ingresar"), {
            "username": "auditor-bloqueo", "password": CLAVE,
            "csrfmiddlewaretoken": cliente2.cookies["csrftoken"].value,
        }, **HOST)
        invalido = "000000" if codigo_totp(secreto_aud) != "000000" else "111111"
        for _ in range(MAX_INTENTOS_FALLIDOS):
            resp_mfa = cliente2.post(reverse("ingresar_mfa"), {
                "codigo": invalido,
                "csrfmiddlewaretoken": cliente2.cookies["csrftoken"].value,
            }, **HOST)
        self.assertEqual(resp_mfa.status_code, 429)
        bloqueado_mfa = cliente2.post(reverse("ingresar_mfa"), {
            "codigo": codigo_totp(secreto_aud),
            "csrfmiddlewaretoken": cliente2.cookies["csrftoken"].value,
        }, **HOST)
        self.assertEqual(bloqueado_mfa.status_code, 429)

    def test_preparar_demo_genera_totp_y_qr_para_las_cuatro_cuentas(self):
        salida = StringIO()
        call_command("preparar_demo_web", "--qr", stdout=salida)
        texto = salida.getvalue()
        for nombre in ("titular-demo", "inspector-demo", "emisor-demo", "auditor-demo"):
            self.assertTrue(CredencialTOTP.objects.filter(user__username=nombre, habilitado=True).exists())
            self.assertIn(f"URI {nombre}: otpauth://totp/", texto)
