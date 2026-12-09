"""Adaptadores ORM de TramiteRepository y PagoPort."""

from dataclasses import replace
from decimal import Decimal

from django.db import IntegrityError, transaction

from matriculacion.dominio import RTV, Pago, Tramite

from .models import PagoSimulado, TramiteRegistro


def _a_dominio(registro: TramiteRegistro) -> Tramite:
    return Tramite(
        registro.id, registro.titular_id, registro.placa, registro.periodo, Pago(registro.pago), RTV(registro.rtv)
    )


class TramiteRepositorioDjango:
    """TramiteRepository. La condición de pago solo cambia mediante PagoPort."""

    def obtener(self, tramite_id: str) -> Tramite | None:
        registro = TramiteRegistro.objects.filter(pk=tramite_id).first()
        return _a_dominio(registro) if registro else None

    def guardar(self, tramite: Tramite) -> None:
        with transaction.atomic():
            registro = TramiteRegistro.objects.select_for_update().filter(pk=tramite.id).first()
            if registro is None:
                raise LookupError("Los trámites se crean con abrir().")
            if replace(tramite, rtv=RTV(registro.rtv)) != _a_dominio(registro):
                raise ValueError("Solo el resultado de RTV puede actualizarse desde el repositorio.")
            registro.rtv = tramite.rtv.value
            registro.save(update_fields=["rtv"])

    def abrir(self, tramite: Tramite, monto_pendiente: Decimal) -> Tramite:
        registro, _ = TramiteRegistro.objects.get_or_create(
            placa=tramite.placa,
            periodo=tramite.periodo,
            defaults={
                "id": tramite.id,
                "titular_id": tramite.titular_id,
                "pago": tramite.pago.value,
                "rtv": tramite.rtv.value,
                "monto_pendiente": monto_pendiente,
            },
        )
        if registro.titular_id != tramite.titular_id:
            raise PermissionError("El trámite de esta placa pertenece a otro titular.")
        return _a_dominio(registro)


class PagoSimuladoDjango:
    """PagoPort. Un cobro por trámite y una respuesta estable ante reintentos (R13)."""

    def consultar(self, tramite_id: str) -> Pago:
        pago = TramiteRegistro.objects.filter(pk=tramite_id).values_list("pago", flat=True).first()
        if pago is None:
            raise LookupError("Trámite inexistente.")
        return Pago(pago)

    def confirmar(self, tramite_id: str, clave_idempotencia: str) -> Pago:
        try:
            with transaction.atomic():
                # El bloqueo de fila serializa las confirmaciones del mismo trámite.
                registro = TramiteRegistro.objects.select_for_update().filter(pk=tramite_id).first()
                if registro is None:
                    raise LookupError("Trámite inexistente.")
                previo = PagoSimulado.objects.filter(clave_idempotencia=clave_idempotencia).first()
                if previo is not None:
                    if previo.tramite_id != tramite_id:
                        raise ValueError("La clave de idempotencia pertenece a otro pago.")
                    return Pago(previo.estado)
                if registro.pago == Pago.CONFIRMADO:
                    return Pago.CONFIRMADO
                if registro.pago != Pago.PENDIENTE:
                    raise ValueError("El trámite no tiene valores pendientes.")
                PagoSimulado.objects.create(
                    tramite=registro,
                    clave_idempotencia=clave_idempotencia,
                    concepto=f"Matrícula {registro.periodo}",
                    monto=registro.monto_pendiente,
                    estado=Pago.CONFIRMADO.value,
                )
                registro.pago = Pago.CONFIRMADO.value
                registro.save(update_fields=["pago"])
                return Pago.CONFIRMADO
        except IntegrityError as error:
            # Otra transacción registró la misma clave para un trámite distinto.
            raise ValueError("La clave de idempotencia pertenece a otro pago.") from error
