from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_safe

from matriculacion.consulta_pago.datos_demo import VEHICULOS
from matriculacion.consulta_pago.models import TramiteRegistro
from matriculacion.dominio import Rol
from matriculacion.emision.models import DocumentoEmitido, EventoBitacora
from matriculacion.rtv.aplicacion import DEFECTOS
from matriculacion.rtv.models import RevisionRegistro
from matriculacion.turnos.demo import CENTROS
from matriculacion.turnos.models import TurnoRegistro

from .models import CredencialTOTP
from .seguridad import (
    MAX_INTENTOS_FALLIDOS,
    MINUTOS_BLOQUEO,
    actor_de_usuario,
    esta_bloqueado,
    limpiar_intentos,
    registrar_intento_fallido,
    requiere_mfa,
)
from .totp import verificar_totp


ROLES_VISIBLES = {
    Rol.TITULAR: "Titular",
    Rol.INSPECTOR: "Inspector",
    Rol.EMISOR: "Emisor",
    Rol.AUDITOR: "Auditor",
}

ETIQUETAS_PAGO = {
    "pendiente": "Pago pendiente",
    "sin_deuda": "Sin valores pendientes",
    "confirmado": "Pago confirmado",
}

ETIQUETAS_RTV = {
    "pendiente": "RTV pendiente",
    "aprobada": "RTV aprobada",
    "rechazada": "RTV rechazada",
}


def _destino_seguro(request, candidato: str | None) -> str:
    if candidato and url_has_allowed_host_and_scheme(
        candidato, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidato
    return reverse(settings.LOGIN_REDIRECT_URL)


@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
@never_cache
def ingresar(request):
    siguiente = request.POST.get("next") or request.GET.get("next", "")
    if request.method == "GET":
        return render(request, "portal/ingresar.html", {"form": AuthenticationForm(request), "next": siguiente})

    usuario_texto = request.POST.get("username", "").strip()
    clave_bloqueo = f"login:{usuario_texto.lower() or 'anon'}"
    if esta_bloqueado(clave_bloqueo):
        form = AuthenticationForm(request, data=request.POST)
        return render(
            request,
            "portal/ingresar.html",
            {
                "form": form,
                "next": siguiente,
                "error_bloqueo": f"Demasiados intentos fallidos. Espera {MINUTOS_BLOQUEO} minutos antes de volver a intentar.",
            },
            status=429,
        )

    form = AuthenticationForm(request, data=request.POST)
    if not form.is_valid():
        intentos, bloqueado_hasta = registrar_intento_fallido(clave_bloqueo)
        contexto = {"form": form, "next": siguiente}
        estado = 200
        if bloqueado_hasta:
            contexto["error_bloqueo"] = (
                f"Cuenta bloqueada temporalmente por {MINUTOS_BLOQUEO} minutos tras {MAX_INTENTOS_FALLIDOS} intentos fallidos."
            )
            estado = 429
        return render(request, "portal/ingresar.html", contexto, status=estado)

    usuario = form.get_user()
    limpiar_intentos(clave_bloqueo)
    destino = _destino_seguro(request, siguiente)
    if requiere_mfa(usuario):
        request.session["mfa_pendiente_uid"] = usuario.pk
        request.session["mfa_next"] = destino
        return redirect("ingresar_mfa")

    login(request, usuario)
    return redirect(destino)


@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
@never_cache
def ingresar_mfa(request):
    uid = request.session.get("mfa_pendiente_uid")
    if not uid:
        return redirect("ingresar")
    usuario = get_user_model().objects.filter(pk=uid, is_active=True).first()
    if usuario is None or not requiere_mfa(usuario):
        request.session.pop("mfa_pendiente_uid", None)
        request.session.pop("mfa_next", None)
        return redirect("ingresar")

    credencial = CredencialTOTP.objects.filter(user=usuario, habilitado=True).first()
    if credencial is None:
        return render(
            request,
            "portal/ingresar_mfa.html",
            {
                "usuario_mfa": usuario.get_username(),
                "error_mfa": "Tu cuenta de personal no tiene una credencial TOTP habilitada.",
                "sin_credencial": True,
            },
            status=403,
        )

    if request.method == "GET":
        return render(request, "portal/ingresar_mfa.html", {"usuario_mfa": usuario.get_username()})

    clave_bloqueo = f"totp:{usuario.pk}"
    if esta_bloqueado(clave_bloqueo):
        return render(
            request,
            "portal/ingresar_mfa.html",
            {
                "usuario_mfa": usuario.get_username(),
                "error_mfa": f"Verificación bloqueada por {MINUTOS_BLOQUEO} minutos tras demasiados códigos incorrectos.",
            },
            status=429,
        )

    codigo = request.POST.get("codigo", "")
    with transaction.atomic():
        cred_bloqueada = CredencialTOTP.objects.select_for_update().get(pk=credencial.pk)
        paso_validado = verificar_totp(
            cred_bloqueada.secreto_base32,
            codigo,
            ultimo_paso_usado=cred_bloqueada.ultimo_paso_usado,
        )
        if paso_validado is None:
            _, bloqueado_hasta = registrar_intento_fallido(clave_bloqueo)
            mensaje_error = (
                f"Verificación bloqueada por {MINUTOS_BLOQUEO} minutos tras {MAX_INTENTOS_FALLIDOS} intentos fallidos."
                if bloqueado_hasta
                else "El código TOTP es incorrecto, expiró o ya fue utilizado."
            )
            return render(
                request,
                "portal/ingresar_mfa.html",
                {"usuario_mfa": usuario.get_username(), "error_mfa": mensaje_error},
                status=429 if bloqueado_hasta else 200,
            )
        cred_bloqueada.ultimo_paso_usado = paso_validado
        cred_bloqueada.save(update_fields=["ultimo_paso_usado", "actualizado_en"])

    limpiar_intentos(clave_bloqueo)
    destino = _destino_seguro(request, request.session.pop("mfa_next", None))
    request.session.pop("mfa_pendiente_uid", None)
    login(request, usuario)
    return redirect(destino)


@require_safe
def publico(request):
    return render(request, "portal/publico.html")


@require_safe
@login_required
@never_cache
def panel(request):
    actor = actor_de_usuario(request.user)
    roles = actor.roles
    contexto = {
        "roles_visibles": [nombre for rol, nombre in ROLES_VISIBLES.items() if rol in roles],
        "es_titular": Rol.TITULAR in roles,
        "es_inspector": Rol.INSPECTOR in roles,
        "es_emisor": Rol.EMISOR in roles,
        "es_auditor": Rol.AUDITOR in roles,
        "funciones_incompatibles": {Rol.INSPECTOR, Rol.EMISOR} <= roles,
    }
    tramites = TramiteRegistro.objects.order_by("placa", "-periodo")
    if Rol.TITULAR in roles:
        propios = list(tramites.filter(titular_id=actor.id))
        placas_abiertas = {t.placa for t in propios}
        usuario = request.user.get_username()
        placas_propias = [v for v in VEHICULOS if v.cuenta_titular == usuario]
        placas_disponibles = [v for v in placas_propias if v.placa not in placas_abiertas]
        for t in propios:
            t.etiqueta_estado = f"{ETIQUETAS_PAGO.get(t.pago, t.pago)} · {ETIQUETAS_RTV.get(t.rtv, t.rtv)}"
        contexto.update(
            propios=propios,
            placas_propias=placas_propias,
            placas_disponibles=placas_disponibles,
            centros=CENTROS.items(),
            hoy=timezone.localdate(),
        )
    if Rol.INSPECTOR in roles:
        turnos = list(TurnoRegistro.objects.select_related("tramite", "horario").order_by("horario__inicio", "pk"))
        revisiones = {
            r.tramite_id: r.resultado
            for r in RevisionRegistro.objects.filter(tramite_id__in=[t.tramite_id for t in turnos])
        }
        for turno in turnos:
            estado = revisiones.get(turno.tramite_id, "pendiente")
            turno.estado_rtv = estado
            turno.etiqueta_rtv = ETIQUETAS_RTV.get(estado, estado)
        contexto.update(
            turnos=turnos,
            defectos=DEFECTOS.items(),
        )
    if Rol.EMISOR in roles:
        lista_emision = list(tramites)
        emitidos = set(
            DocumentoEmitido.objects.filter(tramite_id__in=[t.id for t in lista_emision])
            .values_list("tramite_id", flat=True)
        )
        for t in lista_emision:
            t.ya_emitido = t.id in emitidos
            t.pago_ok = t.pago in {"sin_deuda", "confirmado"}
            t.rtv_ok = t.rtv == "aprobada"
            if t.ya_emitido:
                t.etiqueta_emision = "Emitido"
            elif t.pago_ok and t.rtv_ok:
                t.etiqueta_emision = "Listo para emitir"
            else:
                t.etiqueta_emision = f"{ETIQUETAS_PAGO.get(t.pago, t.pago)} · {ETIQUETAS_RTV.get(t.rtv, t.rtv)}"
        contexto["para_emision"] = lista_emision
    if Rol.AUDITOR in roles:
        contexto["auditados"] = list(
            EventoBitacora.objects.order_by("tramite_id").values_list("tramite_id", flat=True).distinct()
        )
    return render(request, "portal/panel.html", contexto)
