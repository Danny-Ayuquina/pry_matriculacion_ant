from os import open as abrir
from pathlib import Path
from secrets import token_urlsafe


CLAVES = (
    "DJANGO_SECRET_KEY",
    "POSTGRES_ADMIN_PASSWORD",
    "APP_DB_PASSWORD",
    "PRUEBAS_ADMIN_PASSWORD",
    "PRUEBAS_DB_PASSWORD",
)


def main():
    ruta = Path(__file__).resolve().parents[1] / ".env"
    try:
        with open(ruta, "x", encoding="utf-8", opener=lambda nombre, flags: abrir(nombre, flags, 0o600)) as archivo:
            archivo.writelines(f"{clave}={token_urlsafe(48)}\n" for clave in CLAVES)
    except FileExistsError:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        presentes = {linea.split("=", 1)[0].strip() for linea in lineas if "=" in linea}
        faltantes = [clave for clave in CLAVES if clave not in presentes]
        if not faltantes:
            print(".env ya existe. Se conservan las claves locales.")
            return
        with open(ruta, "a", encoding="utf-8") as archivo:
            if lineas and not ruta.read_text(encoding="utf-8").endswith("\n"):
                archivo.write("\n")
            archivo.writelines(f"{clave}={token_urlsafe(48)}\n" for clave in faltantes)
        print(f".env ya existe. Se conservan sus claves y se añaden: {', '.join(faltantes)}.")
    else:
        print(".env creado con claves locales independientes.")


if __name__ == "__main__":
    main()
