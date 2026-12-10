from django.urls import path

from . import vistas


urlpatterns = [
    path("tramites/<str:tramite_id>/emision/", vistas.emitir, name="emitir_documento"),
    path("tramites/<str:tramite_id>/documento/", vistas.documento, name="documento_emitido"),
    path("tramites/<str:tramite_id>/bitacora/", vistas.bitacora, name="bitacora_tramite"),
]
