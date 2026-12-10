from django.http import JsonResponse
from django.urls import include, path
from django.views.decorators.http import require_safe


@require_safe
def salud(request):
    return JsonResponse({"estado": "ok"})


urlpatterns = [
    path("", salud, name="inicio"),
    path("salud/", salud, name="salud"),
    path("", include("matriculacion.consulta_pago.urls")),
    path("", include("matriculacion.rtv.urls")),
    path("", include("matriculacion.turnos.urls")),
    path("", include("matriculacion.emision.urls")),
]
