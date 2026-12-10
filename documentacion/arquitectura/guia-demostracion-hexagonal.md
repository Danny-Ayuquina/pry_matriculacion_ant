# Guía para demostrar la arquitectura hexagonal

Esta guía explica cómo comprobar, en código y en ejecución, que el prototipo respeta el patrón de **puertos y adaptadores** definido en [Arquitectura hexagonal final](Arquitectura%20hexagonal%20final.md).

---

## 1. Núcleo en Python puro (sin Django ni ORM)

El dominio y los contratos viven aislados de cualquier framework web o base de datos:

- **Entidades y reglas base:** `matriculacion/dominio.py`
  - Define `Rol`, `Pago`, `RTV`, `Actor`, `Tramite`, `Turno`, `ZONA_TURNOS` (`America/Guayaquil`) y reglas puras de negocio.
  - No importa `django`, `psycopg` ni módulos HTTP.
- **Puertos de entrada y salida:** `matriculacion/puertos.py`
  - Define los contratos mediante `typing.Protocol` (`AgendarTurno`, `RegistrarRTV`, `EmitirDocumento`, `ConsultaVehiculoPort`, `IdentidadPort`, `PagoPort`, `ImpuestoPort`, `PrefecturaPort`, `TramiteRepository`, `TurnoRepository`, `EmisionPort`, `BitacoraPort`).
- **Casos de uso:** `aplicacion.py` dentro de cada módulo (`consulta_pago`, `turnos`, `rtv`, `emision`)
  - Reciben sus dependencias por inyección en el constructor (`__init__`) usando los puertos de `puertos.py`.
  - Validan permisos por `Actor` y `Rol`, transiciones de estado (`Sin pago no hay turno`, `Sin RTV aprobada no hay emisión`) e idempotencia en el servidor.

### Verificación rápida en consola

```powershell
# Comprobar que el núcleo puro no importa Django
Select-String -Path matriculacion/dominio.py, matriculacion/puertos.py -Pattern "django"
```

El comando no debe devolver coincidencias.

---

## 2. Adaptadores de entrada (Web / Django / Caddy)

La capa de entrada traduce peticiones HTTP/HTTPS a llamadas de casos de uso sin contener lógica de negocio:

- **Terminación TLS:** `infra/Caddyfile` termina TLS 1.2/1.3 en `https://localhost:8443` y sirve estáticos desde `matriculacion/web/static`.
- **Autenticación y roles:** `matriculacion/web/seguridad.py` (`actor_de_usuario`) transforma `request.user` y sus grupos de Django en un `Actor(id, frozenset[Rol])` del dominio.
- **Vistas y API:** `matriculacion/web/portal.py` (renderizado HTML) y `vistas.py` en `consulta_pago`, `turnos`, `rtv` y `emision` validan CSRF, lista blanca de campos (`_formulario_con_campos`), cabeceras (`Idempotency-Key`) y traducen excepciones de dominio a códigos HTTP (`400`, `401`, `403`, `404`, `409`).
- **Consulta pública sin datos personales:** `GET /consulta/?placa=...` invoca `ConsultarVehiculoPublico` y devuelve exclusivamente `marca`, `modelo`, `anio`, `clase` y `vigencia`.

---

## 3. Puertos de salida y adaptadores intercambiables

Cada puerto de `matriculacion/puertos.py` tiene implementaciones intercambiables según el entorno:

| Puerto | Adaptador en producción/demo | Doble en pruebas unitarias |
| --- | --- | --- |
| `TramiteRepository` / `PagoPort` | `TramiteRepositorioDjango`, `PagoSimuladoDjango` (`consulta_pago/repositorios.py`) | Dobles en memoria (`tests/test_consulta_pago_aplicacion.py`) |
| `TurnoRepository` | `TurnoRepositorioDjango` (`turnos/repositorios.py`) | Dobles en memoria (`tests/test_turnos_aplicacion.py`) |
| `RevisionRepository` | `RevisionRepositorioDjango` (`rtv/repositorios.py`) | Dobles en memoria (`tests/test_rtv_aplicacion.py`) |
| `EmisionPort` / `BitacoraPort` | `EmisionAntSimulada`, `BitacoraDjango` (`emision/repositorios.py`) | Dobles en memoria (`tests/test_emision_aplicacion.py`) |
| `ConsultaVehiculoPort`, `ImpuestoPort`, `PrefecturaPort`, `IdentidadPort` | `AntSimulado`, `SriSimulado`, `PrefecturaSimulada`, `IdentidadSimulada` (`consulta_pago/simulados.py`) | Dobles/mocks por puerto |

---

## 4. Demostración mediante pruebas automatizadas

La separación hexagonal permite probar el dominio **sin base de datos** y, por separado, los adaptadores **contra PostgreSQL**:

```powershell
# Ejecutar toda la suite (dominio puro + persistencia + adaptadores web) en Docker
docker compose exec -T web python manage.py test

# Ejecutar solo pruebas del núcleo sin ORM (ejemplo: dominio y casos de uso)
docker compose exec -T web python manage.py test tests.test_dominio tests.test_turnos_aplicacion tests.test_rtv_aplicacion tests.test_emision_aplicacion
```

---

## 5. Guion de demostración en vivo (flujo completo por HTTPS)

1. **Público (`https://localhost:8443/`):** Consultar la placa `PBA-4821` sin iniciar sesión. Mostrar que solo devuelve datos técnicos de ANT (sin cédula ni nombre del titular).
2. **Titular (`titular-demo`):** Pulsar **Ingresar como Titular**, iniciar sesión y verificar en `/panel/` que `PBA-4821` se autocompletó en **Abrir trámite por placa**.
   - Abrir el trámite y comprobar el stepper de 5 etapas.
   - Intentar reservar turno antes de pagar: el botón permanece deshabilitado y la API rechaza `POST /tramites/<id>/turno/` con `409` si se invoca directo (*regla de dominio en servidor*).
   - Confirmar el pago simulado (`Idempotency-Key`) y reservar un turno en `Centro de Revisión Norte · Carapungo`.
3. **Inspector (`inspector-demo`):** Entrar a `/panel/`, seleccionar el turno de `PBA-4821` en la bandeja y registrar la RTV como **Aprobada** (`POST /turnos/<id>/rtv/`).
4. **Emisor (`emisor-demo`):** Entrar a `/panel/`, seleccionar `PBA-4821`, verificar el checklist en verde (pago al día + RTV aprobada) y emitir el comprobante anual (`POST /tramites/<id>/emision/`).
5. **Auditor (`auditor-demo`):** Entrar a `/panel/` y consultar el identificador del trámite para mostrar la línea de tiempo inmutable de eventos en la bitácora.
