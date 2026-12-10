from django.apps import AppConfig


class TurnosConfig(AppConfig):
    name = "matriculacion.turnos"
    label = "turnos"
    verbose_name = "Turnos de revisión técnica"
    default_auto_field = "django.db.models.BigAutoField"
