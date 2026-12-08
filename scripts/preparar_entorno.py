from os import open as abrir
from pathlib import Path
from secrets import token_urlsafe


def main():
    ruta = Path(__file__).resolve().parents[1] / ".env"
    claves = ("DJANGO_SECRET_KEY", "POSTGRES_ADMIN_PASSWORD", "APP_DB_PASSWORD")
    try:
        with open(ruta, "x", encoding="utf-8", opener=lambda nombre, flags: abrir(nombre, flags, 0o600)) as archivo:
            archivo.writelines(f"{clave}={token_urlsafe(48)}\n" for clave in claves)
    except FileExistsError:
        print(".env ya existe. Se conservan las claves locales.")
    else:
        print(".env creado con claves locales independientes.")


if __name__ == "__main__":
    main()
