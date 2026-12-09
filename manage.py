import os
import sys

from django.core.management import execute_from_command_line


if __name__ == "__main__":
    # Las pruebas crean su base en el servicio db_pruebas; app_portal no puede crear bases.
    configuracion = "settings_pruebas" if sys.argv[1:2] == ["test"] else "settings"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", f"matriculacion.web.{configuracion}")
    execute_from_command_line(sys.argv)
