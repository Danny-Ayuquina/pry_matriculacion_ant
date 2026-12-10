"""Adaptador ORM de TurnoRepository con cupo atómico en PostgreSQL."""

from collections.abc import Iterable
from datetime import datetime

from django.db import IntegrityError, transaction
from django.db.models import F

from matriculacion.dominio import Turno

from .aplicacion import Horario, HorarioNoEncontrado, TurnoExistente
from .models import HorarioCentro, TurnoRegistro


def _a_dominio(registro: TurnoRegistro) -> Turno:
    return Turno(registro.id, registro.tramite_id, registro.horario.centro_id, registro.horario.inicio)


class TurnoRepositorioDjango:
    """TurnoRepository persistido. Lo consumen la reserva y la RTV."""

    def obtener(self, turno_id: str) -> Turno | None:
        registro = TurnoRegistro.objects.select_related("horario").filter(pk=turno_id).first()
        return _a_dominio(registro) if registro else None

    def de_tramite(self, tramite_id: str) -> Turno | None:
        registro = TurnoRegistro.objects.select_related("horario").filter(tramite_id=tramite_id).first()
        return _a_dominio(registro) if registro else None

    def reservar(self, turno: Turno) -> bool:
        try:
            with transaction.atomic():
                horario = HorarioCentro.objects.filter(centro_id=turno.centro_id, inicio=turno.inicio).first()
                if horario is None:
                    raise HorarioNoEncontrado(f"{turno.centro_id} {turno.inicio.isoformat()}")
                # Una sola sentencia UPDATE condicionada: PostgreSQL bloquea la fila y vuelve a evaluar
                # el cupo, así que dos reservas del último cupo no pueden confirmarse a la vez.
                tomado = HorarioCentro.objects.filter(pk=horario.pk, ocupados__lt=F("capacidad")).update(
                    ocupados=F("ocupados") + 1
                )
                if not tomado:
                    return False
                TurnoRegistro.objects.create(id=turno.id, tramite_id=turno.tramite_id, horario=horario)
                return True
        except IntegrityError as error:
            # La restricción única del trámite revierte también el cupo tomado.
            raise TurnoExistente("El trámite ya tiene un turno reservado.") from error

    def horarios(self, centro_id: str, desde: datetime, hasta: datetime) -> list[Horario]:
        registros = HorarioCentro.objects.filter(centro_id=centro_id, inicio__gte=desde, inicio__lt=hasta)
        return [
            Horario(r.centro_id, r.inicio, r.capacidad - r.ocupados) for r in registros.order_by("inicio")
        ]


def liberar_turnos(tramite_ids: Iterable[str]) -> None:
    """Borra los turnos de esos trámites y devuelve sus cupos. Lo usa el reinicio de la demo."""
    with transaction.atomic():
        for registro in TurnoRegistro.objects.select_for_update().filter(tramite_id__in=list(tramite_ids)):
            HorarioCentro.objects.filter(pk=registro.horario_id).update(ocupados=F("ocupados") - 1)
            registro.delete()
