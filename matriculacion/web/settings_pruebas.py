"""Configuración de `manage.py test`: usa el PostgreSQL efímero de pruebas, nunca la base del portal."""

from os import environ

from .settings import *  # noqa: F403


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "pruebas",
        "USER": "app_pruebas",
        "PASSWORD": environ["PRUEBAS_DB_PASSWORD"],
        "HOST": "db_pruebas",
        "PORT": 5432,
    }
}
