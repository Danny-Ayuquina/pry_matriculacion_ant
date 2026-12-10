"""Entrada HTTP de turnos: R16, R17, R19 y zona horaria de Ecuador."""

from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase
from django.utils import timezone

from matriculacion.consulta_pago.datos_demo import CUENTA_TITULAR_AJENO, CUENTA_TITULAR_DEMO
from matriculacion.consulta_pago.escenarios import cargar_escenarios
from matriculacion.consulta_pago.repositorios import PagoSimuladoDjango
from matriculacion.dominio import ZONA_TURNOS
from matriculacion.turnos.demo import CENTRO_DEMO, cargar_horarios
from matriculacion.turnos.models import TurnoRegistro


HTTPS = {"secure": True, "headers": {"host": "localhost"}}


def usuario_con_rol(nombre, rol):
    usuario = User.objects.create_user(nombre)
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    return usuario


class TurnosWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dueno = usuario_con_rol(CUENTA_TITULAR_DEMO, "titular")
        cls.ajeno = usuario_con_rol(CUENTA_TITULAR_AJENO, "titular")
        cls.inspector = usuario_con_rol("inspector-demo", "inspector")
        cls.emisor = usuario_con_rol("emisor-demo", "emisor")
        cargar_escenarios(str(cls.dueno.pk))
        cls.manana = timezone.localdate() + timedelta(days=1)
        cargar_horarios(cls.manana, 1)

    def _cliente(self, usuario=None, **opciones):
        cliente = Client(**opciones)
        if usuario:
            cliente.force_login(usuario)
        return cliente

    def _reservar(self, usuario, tramite_id="tramite-demo-1", hora="20:30", **extra):
        datos = {"centro_id": CENTRO_DEMO, "fecha": self.manana.isoformat(), "hora": hora, **extra}
        return self._cliente(usuario).post(f"/tramites/{tramite_id}/turno/", datos, **HTTPS)

    def test_r16_deuda_pendiente_responde_409_y_no_crea_turno(self):
        respuesta = self._reservar(self.dueno, "tramite-demo-2")
        self.assertEqual(respuesta.status_code, 409)
        self.assertFalse(TurnoRegistro.objects.exists())
        PagoSimuladoDjango().confirmar("tramite-demo-2", "clave-turnos-000000000001")
        self.assertEqual(self._reservar(self.dueno, "tramite-demo-2").status_code, 201)

    def test_reserva_de_las_2030_conserva_fecha_y_hora_locales(self):
        respuesta = self._reservar(self.dueno)
        self.assertEqual(respuesta.status_code, 201)
        consulta = self._cliente(self.dueno).get("/tramites/tramite-demo-1/turno/", **HTTPS).json()
        self.assertEqual(consulta, respuesta.json())
        self.assertEqual((consulta["fecha"], consulta["hora"]), (self.manana.isoformat(), "20:30"))
        self.assertTrue(consulta["inicio_local"].endswith("T20:30:00-05:00"))
        self.assertTrue(consulta["inicio_utc"].startswith((self.manana + timedelta(days=1)).isoformat() + "T01:30"))
        guardado = TurnoRegistro.objects.select_related("horario").get().horario.inicio
        self.assertEqual(guardado.astimezone(ZONA_TURNOS).date(), self.manana)

    def test_r19_comprobante_sin_datos_personales(self):
        comprobante = self._reservar(self.dueno).json()
        self.assertEqual(
            set(comprobante),
            {"turno_id", "tramite_id", "placa", "centro_id", "centro", "fecha", "hora", "inicio_local", "inicio_utc"},
        )
        self.assertNotIn(CUENTA_TITULAR_DEMO, str(comprobante))

    def test_r17_cupo_agotado_y_reintento(self):
        primero = self._reservar(self.dueno)
        self.assertEqual(self._reservar(self.dueno).json()["turno_id"], primero.json()["turno_id"])
        self.assertEqual(self._reservar(self.dueno, "tramite-demo-3").status_code, 201)
        # Capacidad 2: el tercer trámite encuentra el horario lleno.
        PagoSimuladoDjango().confirmar("tramite-demo-2", "clave-turnos-000000000002")
        self.assertEqual(self._reservar(self.dueno, "tramite-demo-2").status_code, 409)
        self.assertEqual(self._reservar(self.dueno, hora="08:00").status_code, 409)
        self.assertEqual(TurnoRegistro.objects.count(), 2)

    def test_accesos_y_datos_invalidos(self):
        self.assertEqual(self._reservar(None).status_code, 401)
        self.assertEqual(self._reservar(self.ajeno).status_code, 403)
        self.assertEqual(self._reservar(self.inspector).status_code, 403)
        self.assertEqual(self._reservar(self.dueno, "tramite-nada").status_code, 404)
        self.assertEqual(self._reservar(self.dueno, hora="20:45").status_code, 404)
        self.assertEqual(self._reservar(self.dueno, hora="8 pm").status_code, 400)
        self.assertEqual(self._reservar(self.dueno, pago="confirmado").status_code, 400)
        self.assertFalse(TurnoRegistro.objects.exists())

    def test_reserva_exige_csrf(self):
        cliente = self._cliente(self.dueno, enforce_csrf_checks=True)
        datos = {"centro_id": CENTRO_DEMO, "fecha": self.manana.isoformat(), "hora": "20:30"}
        self.assertEqual(cliente.post("/tramites/tramite-demo-1/turno/", datos, **HTTPS).status_code, 403)
        self.assertFalse(TurnoRegistro.objects.exists())

    def test_turno_recien_reservado_sirve_para_registrar_la_rtv(self):
        turno_id = self._reservar(self.dueno).json()["turno_id"]
        # El Inspector recupera el turno del trámite y registra la RTV con ese turno persistido.
        recuperado = self._cliente(self.inspector).get("/tramites/tramite-demo-1/turno/", **HTTPS).json()
        self.assertEqual(recuperado["turno_id"], turno_id)
        respuesta = self._cliente(self.inspector).post(
            f"/turnos/{turno_id}/rtv/", {"resultado": "aprobada"}, **HTTPS
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.json()["resultado"], "aprobada")
        rtv = self._cliente(self.dueno).get("/tramites/tramite-demo-1/rtv/", **HTTPS).json()
        self.assertEqual(rtv["resultado"], "aprobada")
        # Con la RTV registrada, el trámite ya no puede reservar otro turno.
        otra = self._reservar(self.dueno, hora="09:00")
        self.assertEqual(otra.status_code, 409)
        self.assertIn("RTV", otra.json()["error"])

    def test_consulta_del_turno_para_dueno_e_inspector(self):
        ruta = "/tramites/tramite-demo-1/turno/"
        self.assertEqual(self._cliente(self.dueno).get(ruta, **HTTPS).status_code, 404)
        self._reservar(self.dueno)
        self.assertEqual(self._cliente(self.inspector).get(ruta, **HTTPS).status_code, 200)
        for usuario in (self.ajeno, self.emisor):
            with self.subTest(usuario=usuario.username):
                self.assertEqual(self._cliente(usuario).get(ruta, **HTTPS).status_code, 403)
        self.assertEqual(self._cliente().get(ruta, **HTTPS).status_code, 401)

    def test_horarios_disponibles_del_dia_local(self):
        ruta = f"/centros/{CENTRO_DEMO}/horarios/"
        respuesta = self._cliente(self.dueno).get(ruta, {"fecha": self.manana.isoformat()}, **HTTPS)
        horas = [h["hora"] for h in respuesta.json()["horarios"]]
        self.assertEqual(horas, ["08:00", "09:00", "10:00", "11:00", "14:00", "15:00", "20:30"])
        self._reservar(self.dueno)
        libres = self._cliente(self.dueno).get(ruta, {"fecha": self.manana.isoformat()}, **HTTPS).json()
        self.assertEqual(libres["horarios"][-1]["disponibles"], 1)
        self.assertEqual(self._cliente(self.dueno).get(ruta, {"fecha": "mañana"}, **HTTPS).status_code, 400)
        self.assertEqual(self._cliente().get(ruta, {"fecha": self.manana.isoformat()}, **HTTPS).status_code, 401)
