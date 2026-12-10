from django.contrib.auth.views import LogoutView
from django.http import JsonResponse
from django.urls import include, path
from django.views.decorators.http import require_safe

from .portal import ingresar, ingresar_mfa, panel, publico


@require_safe
def salud(request):
    return JsonResponse({"estado": "ok"})


urlpatterns = [
    path("", publico, name="publico"),
    path("panel/", panel, name="inicio"),
    path("ingresar/", ingresar, name="ingresar"),
    path("ingresar/mfa/", ingresar_mfa, name="ingresar_mfa"),
    path("salir/", LogoutView.as_view(), name="salir"),
    path("salud/", salud, name="salud"),
    path("", include("matriculacion.consulta_pago.urls")),
    path("", include("matriculacion.rtv.urls")),
    path("", include("matriculacion.turnos.urls")),
    path("", include("matriculacion.emision.urls")),
]
