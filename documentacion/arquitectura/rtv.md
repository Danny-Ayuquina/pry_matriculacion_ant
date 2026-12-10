# Tramo de revisión técnica vehicular

Rama `revision-tecnica`, creada desde `consulta-pago` (`4f82008`) para reutilizar el trámite persistido y la base de pruebas. El código está en `matriculacion/rtv/`.

## Contrato que entrega a emisión

```python
from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango
from matriculacion.rtv.repositorios import RevisionRepositorioDjango

tramite = TramiteRepositorioDjango().obtener(tramite_id)    # .rtv: pendiente, aprobada o rechazada
revision = RevisionRepositorioDjango().obtener(tramite_id)  # Revision | None, con observaciones e inspector
```

Emisión solo necesita `tramite` y `validar_emision`.

## Casos de demostración

```powershell
docker compose exec -T web python manage.py cargar_demo_rtv --con-resultados
```

| Trámite | Turno | Resultado |
| --- | --- | --- |
| `tramite-demo-1` | `turno-demo-1` | `aprobada` |
| `tramite-demo-3` | `turno-demo-3` | `rechazada` (`frenos`, `luces`) |

Sin `--con-resultados`, el comando solo carga trámites y cuentas, y los turnos quedan libres para registrar. Un resultado ya guardado no se puede deshacer.

## Rutas HTTP

| Método y ruta | Acceso | Respuesta |
| --- | --- | --- |
| `POST /turnos/<id>/rtv/` con `resultado` y `observaciones` | Inspector | 201 con `tramite_id`, `resultado` y `requiere_nueva_revision` |
| `GET /tramites/<id>/rtv/` | Inspector, Emisor o titular dueño | Lo anterior más la descripción de las observaciones |

`observaciones` son códigos separados por comas: `frenos`, `luces`, `emisiones`, `neumaticos`, `direccion`, `suspension`. El rechazo exige al menos uno y la aprobación no admite ninguno.

Errores: 401 sin sesión, 403 rol no permitido o falta de CSRF, 404 turno o trámite inexistente, 400 datos o campos no admitidos, 409 resultado ya registrado o pago pendiente.

## Controles y pruebas

Comando: `docker compose exec -T web python manage.py test`. Resultado del 9 de diciembre de 2026: 50 pruebas aprobadas.

| ID | Control | Estado |
| --- | --- | --- |
| RS15, R28 | Solo el rol Inspector sin rol Emisor registra | aprobado |
| R23 | Observaciones de una lista cerrada, sin texto libre | aprobado |
| RS07 | El servidor comprueba turno, pago y que no exista resultado | aprobado |
| Integridad | Un solo resultado ante 10 registros simultáneos en PostgreSQL | aprobado |

## Pendientes

- **Turnos.** Resuelto en la rama `turnos`: `_turnos()` y `cargar_demo_rtv` usan `TurnoRepositorioDjango`. `turnos_demo.py` queda como doble para las pruebas unitarias.
- **Reinspección (R22).** Hay un resultado por trámite.
- **QR y asistencia (R21).** No se valida la asistencia ni la fecha del turno.
- **Inicio de sesión y bitácora.** No hay pantalla de acceso ni evento de auditoría por la revisión.
