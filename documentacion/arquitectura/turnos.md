# Tramo de turnos

Rama `turnos`, creada desde `7e5b128f327b0621e59eaa6f5da12c0474d987f4`, con `main` (`11935e9`) incorporado para usar el trámite persistido de consulta y pago y la RTV ya integrada. El código está en `matriculacion/turnos/`.

## Módulos

| Archivo | Capa | Contenido |
| --- | --- | --- |
| `aplicacion.py` | Aplicación, Python puro | `AgendarTurno`, `ConsultarTurno`, `ConsultarHorarios` e interpretación de fecha y hora en `America/Guayaquil` |
| `models.py`, `repositorios.py` | Persistencia en `portal` (ORM) | `HorarioCentro` (cupos), `TurnoRegistro` y `TurnoRepositorioDjango` (`TurnoRepository`) |
| `vistas.py`, `urls.py` | Entrada Django | Rutas HTTP del tramo |
| `demo.py` | Datos sintéticos | Centro `centro-demo`, franjas diarias y los turnos fijos de la demo de RTV |

## Reglas de la reserva

- **Condición de pago:** `AgendarTurno` carga el trámite desde `TramiteRepositorioDjango` y aplica `validar_reserva`. La condición de pago nunca llega en la petición.
  - Una deuda pendiente responde 409 y no crea turno (R16).
  - Un trámite con RTV ya registrada tampoco reserva.
- **Último cupo (R17):** se resuelve en PostgreSQL con un solo `UPDATE ... SET ocupados = ocupados + 1 WHERE ocupados < capacidad`. La base rechaza el sobrecupo con la restricción `horario_sin_sobrecupo`. Un horario lleno devuelve 409 con el mensaje "El horario ya no tiene cupos disponibles".
- **Un turno por trámite** (placa y periodo) con `OneToOneField`.
  - Un reintento del mismo horario devuelve el turno ya reservado.
  - Otro horario responde 409.
  - Si dos peticiones simultáneas chocan, la restricción revierte el cupo tomado.
- **Horario local:** la fecha y la hora del centro se interpretan en `America/Guayaquil` y se guardan en UTC. `Turno.inicio_local` devuelve la hora de Ecuador: una reserva de las 20:30 conserva su día local aunque en UTC sea el día siguiente. Los horarios de un día se filtran por los límites del día local.

## Contrato que entrega a RTV

```python
from matriculacion.turnos.repositorios import TurnoRepositorioDjango

turno = TurnoRepositorioDjango().obtener(turno_id)          # Turno | None
turno = TurnoRepositorioDjango().de_tramite(tramite_id)     # Turno | None
```

La RTV usa ahora este repositorio:

- `_turnos()` en `matriculacion/rtv/vistas.py` devuelve `TurnoRepositorioDjango()`.
- `cargar_demo_rtv --con-resultados` reserva primero `turno-demo-1` y `turno-demo-3` mediante `cargar_turnos_demo()`.
- `rtv/turnos_demo.py` sigue como doble en memoria para las pruebas unitarias y toma sus datos de `turnos.demo.TURNOS_DEMO`.

El Inspector también puede ver el turno por HTTP con `GET /tramites/<id>/turno/`.

## Rutas HTTP

| Método y ruta | Acceso | Respuesta |
| --- | --- | --- |
| `GET /centros/<centro>/horarios/?fecha=AAAA-MM-DD` | Titular | Franjas futuras del día local, con `hora`, `inicio_local` y `disponibles` |
| `POST /tramites/<id>/turno/` con `centro_id`, `fecha` y `hora` (HH:MM) | Titular dueño | 201 con el comprobante. Un reintento del mismo horario devuelve el mismo turno |
| `GET /tramites/<id>/turno/` | Titular dueño o Inspector | El comprobante |

**Comprobante (R19):** `turno_id`, `tramite_id`, `placa`, `centro_id`, `centro`, `fecha`, `hora`, `inicio_local` e `inicio_utc`. No incluye cédula ni datos del titular.

**Errores** (las rutas de escritura exigen CSRF):

| Código | Causa |
| --- | --- |
| 401 | Sin sesión |
| 403 | Otro titular o un rol no permitido |
| 404 | Trámite, turno u horario inexistente |
| 400 | Formato de fecha u hora, horario pasado o campos no admitidos |
| 409 | Deuda pendiente, cupo agotado o el trámite ya tiene turno en otro horario |

## Demo

```powershell
docker compose exec -T web python manage.py cargar_demo_turnos
docker compose exec -T web python manage.py cargar_demo_turnos --con-turnos
```

- **Sin opciones:** carga los trámites de consulta y pago y las franjas de `centro-demo` para 5 días desde hoy (`--dias` admite de 1 a 30). Hay 7 franjas diarias, incluida una de las 20:30, con capacidad 2.
- **`--con-turnos`:** reserva además `turno-demo-1` y `turno-demo-3` para la demo de RTV.
- **Repetir:** no duplica datos.
- **`cargar_demo_consulta_pago --reiniciar`:** borra los turnos de los escenarios y devuelve sus cupos.

## Pruebas del tramo

Todas se ejecutan con `docker compose exec -T web python manage.py test`, que usa el PostgreSQL de pruebas `db_pruebas`. Resultado del 9 de diciembre de 2026: 83 pruebas aprobadas.

| ID | Escenario | Persistencia | Resultado |
| --- | --- | --- | --- |
| R16 | Una deuda pendiente no crea turno, en el caso de uso y por HTTP (409); después del pago, la reserva se confirma | Doble en memoria y PostgreSQL | aprobado |
| R16 | Un trámite habilitado reserva un cupo disponible | Doble y PostgreSQL | aprobado |
| R17 | 50 trámites distintos piden a la vez el último cupo: 1 confirmación, 49 `CupoNoDisponible` y `ocupados = 1` | PostgreSQL, 50 hilos | aprobado |
| R17 | 50 reintentos simultáneos del mismo trámite y horario: 1 turno con el mismo ID y 1 cupo tomado | PostgreSQL, 50 hilos | aprobado |
| R17 | Un segundo turno del trámite revierte el cupo; la base rechaza el sobrecupo | PostgreSQL | aprobado |
| Zona horaria | Una reserva de las 20:30 de Ecuador conserva fecha y hora locales al consultar de nuevo; en UTC es 01:30 del día siguiente | Doble, PostgreSQL y HTTP | aprobado |
| RTV | Un turno recién reservado lo recupera el Inspector y sirve para registrar la RTV (201). Después el trámite ya no reserva otro turno | HTTP y PostgreSQL | aprobado |
| R19 | El comprobante solo tiene centro, fecha, hora, placa e identificadores, sin datos personales | HTTP | aprobado |
| RS08 | Un titular ajeno y el Emisor reciben 403; sin sesión, 401; la reserva exige CSRF | HTTP | aprobado |

**Cobertura de R17 frente a la matriz:**
- **Ejecutado:** 50 solicitudes simultáneas y 50 reintentos.
- **No ejecutado:** la retención temporal del cupo mientras se confirma.
- **Sin clave dedicada:** la idempotencia de la reserva usa el trámite y el horario, no una clave de idempotencia propia.

## Pendientes

- **Reinspección (R22).** Un trámite tiene un turno y un resultado de RTV. Reservar después de una RTV rechazada requiere el historial de revisiones.
- **QR del comprobante (RS11, R19).** También falta registrar la asistencia (R21).
- **Reprogramación y cancelación con plazo de 24 horas (R20).**
- **Límite de solicitudes y anti-bots en la reserva (R18).**
- **Retención temporal del cupo.**
