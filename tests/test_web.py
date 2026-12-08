from unittest.mock import Mock

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AnonymousUser, User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import Client, SimpleTestCase

from matriculacion.dominio import Actor, Rol
from matriculacion.web.seguridad import actor_de_usuario


class EntradaWebTests(SimpleTestCase):
    def test_salud_minima_y_cabeceras_de_seguridad(self):
        respuesta = self.client.get(
            "/salud/", headers={"host": "localhost:8443", "x-forwarded-proto": "https"}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {"estado": "ok"})
        self.assertEqual(respuesta.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(respuesta.headers["X-Frame-Options"], "DENY")

    def test_solicitud_sin_https_redirige(self):
        respuesta = self.client.get("/salud/", headers={"host": "localhost"})
        self.assertRedirects(
            respuesta, "https://localhost:8443/salud/", status_code=301, fetch_redirect_response=False
        )

    def test_host_ajeno_no_recibe_respuesta_de_salud(self):
        respuesta = self.client.get("/salud/", secure=True, headers={"host": "ajeno.test"})
        self.assertEqual(respuesta.status_code, 400)

    def test_csrf_protege_solicitudes_de_escritura(self):
        cliente = Client(enforce_csrf_checks=True)
        respuesta = cliente.post("/salud/", secure=True, headers={"host": "localhost"})
        self.assertEqual(respuesta.status_code, 403)

    def test_configuracion_de_cookies(self):
        self.assertFalse(settings.DEBUG)
        for prefijo in ("SESSION", "CSRF"):
            with self.subTest(prefijo=prefijo):
                self.assertTrue(getattr(settings, f"{prefijo}_COOKIE_SECURE"))
                self.assertTrue(getattr(settings, f"{prefijo}_COOKIE_HTTPONLY"))
                self.assertEqual(getattr(settings, f"{prefijo}_COOKIE_SAMESITE"), "Lax")

    def test_actor_se_deriva_de_grupos_de_la_sesion(self):
        usuario = Mock(spec=User, pk=42, is_authenticated=True, is_active=True)
        usuario.groups.filter.return_value.values_list.return_value = ["inspector"]
        self.assertEqual(actor_de_usuario(usuario), Actor("42", frozenset({Rol.INSPECTOR})))
        usuario.is_active = False
        with self.assertRaises(PermissionError):
            actor_de_usuario(usuario)
        with self.assertRaises(PermissionError):
            actor_de_usuario(AnonymousUser())

    def test_contrasenas_de_prueba_usan_scrypt_y_validador_de_longitud(self):
        clave_demo = "Solo-para-la-prueba-147"
        hash_django = make_password(clave_demo)
        self.assertTrue(hash_django.startswith("scrypt$"))
        self.assertTrue(check_password(clave_demo, hash_django))
        with self.assertRaises(ValidationError):
            validate_password("Corta123456")
