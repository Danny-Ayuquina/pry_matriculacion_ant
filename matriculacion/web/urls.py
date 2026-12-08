from django.http import JsonResponse
from django.urls import path
from django.views.decorators.http import require_safe


@require_safe
def salud(request):
    return JsonResponse({"estado": "ok"})


urlpatterns = [
    path("", salud, name="inicio"),
    path("salud/", salud, name="salud"),
]
