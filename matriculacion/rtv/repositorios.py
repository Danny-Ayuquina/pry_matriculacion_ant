"""Adaptador ORM de RevisionRepository."""

from dataclasses import replace

from django.db import transaction

from matriculacion.consulta_pago.models import TramiteRegistro
from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.dominio import RTV, Tramite

from .aplicacion import Revision
from .models import RevisionRegistro


class RevisionRepositorioDjango:
    def registrar(self, revision: Revision) -> Tramite:
        tramites = TramiteRepositorioDjango()
        with transaction.atomic():
            # El bloqueo de fila deja un solo resultado ante registros simultáneos.
            TramiteRegistro.objects.select_for_update().get(pk=revision.tramite_id)
            tramite = tramites.obtener(revision.tramite_id)
            if tramite.rtv != RTV.PENDIENTE:
                raise ValueError("El trámite ya tiene un resultado de RTV.")
            RevisionRegistro.objects.create(
                tramite_id=revision.tramite_id,
                turno_id=revision.turno_id,
                resultado=revision.resultado.value,
                observaciones=list(revision.observaciones),
                inspector_id=revision.inspector_id,
                registrada_en=revision.registrada_en,
            )
            actualizado = replace(tramite, rtv=revision.resultado)
            tramites.guardar(actualizado)
            return actualizado

    def obtener(self, tramite_id: str) -> Revision | None:
        registro = RevisionRegistro.objects.filter(tramite_id=tramite_id).first()
        if registro is None:
            return None
        return Revision(
            registro.tramite_id,
            registro.turno_id,
            RTV(registro.resultado),
            tuple(registro.observaciones),
            registro.inspector_id,
            registro.registrada_en,
        )
