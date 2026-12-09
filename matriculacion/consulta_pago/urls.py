from django.urls import path

from . import vistas


urlpatterns = [
    path("consulta/", vistas.consulta_publica, name="consulta_publica"),
    path("tramites/", vistas.abrir_tramite, name="abrir_tramite"),
    path("tramites/<str:tramite_id>/valores/", vistas.valores_tramite, name="valores_tramite"),
    path("tramites/<str:tramite_id>/pago/", vistas.confirmar_pago, name="confirmar_pago"),
]
