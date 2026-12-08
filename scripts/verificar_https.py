"""Comprueba la entrada local con la CA pública exportada desde Caddy."""

import argparse
import http.client
import json
import ssl


HOST = "localhost"
HTTPS_PORT = 8443
RUTA = "/salud/"


def verificar_redireccion():
    conexion = http.client.HTTPConnection(HOST, 8080, timeout=5)
    try:
        conexion.request("GET", RUTA)
        respuesta = conexion.getresponse()
        destino = respuesta.getheader("Location")
        if respuesta.status != 308 or destino != f"https://{HOST}:{HTTPS_PORT}{RUTA}":
            raise RuntimeError(f"Redirección inesperada: {respuesta.status}, {destino}")
        print(f"HTTP {respuesta.status} -> {destino}")
    finally:
        conexion.close()


def verificar_tls(ca, version):
    contexto = ssl.create_default_context(cafile=ca)
    contexto.minimum_version = contexto.maximum_version = version
    conexion = http.client.HTTPSConnection(HOST, HTTPS_PORT, context=contexto, timeout=5)
    try:
        conexion.connect()
        negociada = conexion.sock.version()
        conexion.request("GET", RUTA)
        respuesta = conexion.getresponse()
        if respuesta.status != 200 or json.load(respuesta) != {"estado": "ok"}:
            raise RuntimeError(f"Comprobación HTTPS fallida: HTTP {respuesta.status}")
        print(f"{negociada}: certificado y hostname válidos, HTTP 200")
    finally:
        conexion.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ca", help="certificado público raíz de Caddy")
    args = parser.parse_args()
    verificar_redireccion()
    verificar_tls(args.ca, ssl.TLSVersion.TLSv1_2)
    verificar_tls(args.ca, ssl.TLSVersion.TLSv1_3)
