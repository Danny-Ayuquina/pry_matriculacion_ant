from django.urls import path

from . import vistas


urlpatterns = [
    path("centros/<str:centro_id>/horarios/", vistas.horarios, name="horarios_centro"),
    path("tramites/<str:tramite_id>/turno/", vistas.turno_del_tramite, name="turno_del_tramite"),
]
