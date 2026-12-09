from django.urls import path

from . import vistas


urlpatterns = [
    path("turnos/<str:turno_id>/rtv/", vistas.registrar_rtv, name="registrar_rtv"),
    path("tramites/<str:tramite_id>/rtv/", vistas.consultar_rtv, name="consultar_rtv"),
]
