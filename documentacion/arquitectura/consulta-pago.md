# Tramo de consulta y pago

Rama `consulta-pago`, creada desde `7e5b128f327b0621e59eaa6f5da12c0474d987f4`. El código está en `matriculacion/consulta_pago/`. Los adaptadores institucionales y el cobro se simulan con datos sintéticos.

## Módulos

| Archivo | Capa | Contenido |
| --- | --- | --- |
| `aplicacion.py` | Aplicación, Python puro | `ConsultarVehiculoPublico`, `AbrirTramite`, `ConsultarValores`, `ConfirmarPago`, `LeerCondicionPago` |
| `simulados.py` | Adaptadores de salida simulados | `AntSimulado` (`ConsultaVehiculoPort`), `IdentidadSimulada` (`IdentidadPort`), `SriSimulado` (`ImpuestoPort`), `PrefecturaSimulada` (`PrefecturaPort`) |
| `models.py`, `repositorios.py` | Persistencia en `portal` (ORM) | `TramiteRepositorioDjango` (`TramiteRepository`) y `PagoSimuladoDjango` (`PagoPort`) |
| `vistas.py`, `urls.py` | Entrada Django | Rutas HTTP del tramo |
| `datos_demo.py`, `escenarios.py` | Datos sintéticos | Vehículos `DEMO-00x`, escenarios de trámite y su carga persistida |

## Contrato que entrega a turnos y emisión

**Leer la condición de pago en el servidor.** Cualquiera de estas operaciones devuelve `Pago.SIN_DEUDA`, `Pago.PENDIENTE` o `Pago.CONFIRMADO` desde la persistencia:

```python
from matriculacion.consulta_pago.repositorios import TramiteRepositorioDjango, PagoSimuladoDjango

tramite = TramiteRepositorioDjango().obtener(tramite_id)   # Tramite | None, con .pago y .rtv
pago = PagoSimuladoDjango().consultar(tramite_id)          # Pago; LookupError si no existe
```

Después se aplica `validar_reserva` o `validar_emision` del dominio con el `Tramite` cargado.

**Reglas del repositorio.**

- `obtener` es la carga compartida.
- `guardar` solo actualiza la RTV de un trámite existente. Si cambia el titular, la placa, el periodo o el pago, devuelve `ValueError`. Si el trámite no existe, devuelve `LookupError`.
- El pago cambia únicamente con `PagoPort.confirmar`.
- Los trámites se crean con `abrir`, que impone una placa y un periodo únicos.

**Escenarios.** Los IDs son estables:

| Trámite | Placa | Condición de pago | Uso |
| --- | --- | --- | --- |
| `tramite-demo-1` | `DEMO-001` | `sin_deuda` | Va directo a turnos |
| `tramite-demo-2` | `DEMO-002` | `pendiente` (97.40) | La reserva queda bloqueada hasta confirmar |
| `tramite-demo-3` | `DEMO-003` | `confirmado` (clave `clave-demo-tramite-3`) | Pago confirmado y registrado |

- **Pruebas sin base de datos:** `datos_demo.tramites_demo(titular_id)` devuelve los tres `Tramite` de dominio.
- **Pruebas Django:** `escenarios.cargar_escenarios(titular_id)` los persiste y deja el pago de `tramite-demo-3` registrado mediante `PagoPort`. El `titular_id` debe ser `str(usuario.pk)` del titular de la prueba.
- **Base del portal:** el comando `cargar_demo_consulta_pago` crea las cuentas `titular-demo` y `titular-ajeno` en el grupo `titular`, sin contraseña utilizable, y carga los escenarios.

**Repetir la carga.** Volver a ejecutar el comando conserva un pago confirmado y la RTV registrada. Para volver al estado inicial se usa `--reiniciar`, que comprueba la identidad de los tres trámites sintéticos, limpia sus pagos y sus revisiones si el módulo RTV está instalado, y vuelve a crear los escenarios. Si encuentra un trámite con datos distintos o una dependencia protegida de otro módulo, cancela el reinicio sin aplicar cambios. Lo mismo hace `cargar_escenarios(titular_id, reiniciar=True)`.

```powershell
docker compose exec -T web python manage.py cargar_demo_consulta_pago
docker compose exec -T web python manage.py cargar_demo_consulta_pago --reiniciar
```

## Rutas HTTP

| Método y ruta | Acceso | Respuesta |
| --- | --- | --- |
| `GET /consulta/?placa=DEMO-001` | Público | `marca`, `modelo`, `anio`, `clase` y `vigencia`. 400 si la placa tiene un formato inválido y 404 si no existe |
| `POST /tramites/` con `placa` | Titular | 201 con `tramite_id`, `placa`, `periodo` y `pago`. Reutiliza el trámite del periodo |
| `GET /tramites/<id>/valores/` | Titular dueño | Valores por concepto, `total` y `pago` |
| `POST /tramites/<id>/pago/` con la cabecera `Idempotency-Key` | Titular dueño | `{"tramite_id", "pago": "confirmado"}`. No admite campos en el cuerpo |

**Errores**, según los contratos de la base:

| Código | Causa |
| --- | --- |
| 401 | Sin sesión |
| 403 | Permiso denegado: no es titular o el trámite es de otra persona |
| 404 | Trámite inexistente |
| 400 | Formato o campos no admitidos |
| 409 | Estado incompatible, por ejemplo pagar sin deuda o reutilizar una clave de otro trámite |

Las rutas de escritura exigen CSRF. Aceptan formularios `application/x-www-form-urlencoded` y `multipart/form-data`, y sus campos se validan contra una lista blanca sin volver a leer el cuerpo. Cualquier otro tipo de contenido debe llegar con el cuerpo vacío.

## Controles implementados

- **R08 · minimización de la consulta pública.** El adaptador ANT copia solo los cinco campos de `VehiculoPublico`. La respuesta no incluye la cuenta del titular ni los montos.
- **R06 · pago sin datos de tarjeta.** `pago_simulado` guarda solo la clave, el concepto, el monto, el estado y la fecha. La ruta de pago rechaza cualquier campo en el cuerpo y cualquier cuerpo que no sea un formulario.
- **R13 y RS10 · idempotencia y concurrencia.** `clave_idempotencia` es `UNIQUE` y el índice parcial `un_pago_confirmado_por_tramite` admite un solo pago confirmado por trámite. La confirmación bloquea la fila del trámite con `SELECT ... FOR UPDATE`. Un reintento devuelve el resultado original. Una clave usada en otro trámite produce un conflicto.
- **RS08 y R09 · titularidad.** Se comprueban el rol Titular, el dueño persistido del trámite y la titularidad en la entidad simulada. Los trámites abiertos por HTTP usan IDs `tramite-<uuid4>`.
- **RS03 · validación en el servidor.** La placa, la clave y el ID del trámite se validan con listas blancas de formato. El ORM parametriza las consultas.

## Pruebas del tramo

`manage.py test` usa `matriculacion/web/settings_pruebas.py`. Esa configuración crea la base de test en el servicio efímero `db_pruebas`, con el rol `app_pruebas` (CREATEDB y sin superusuario), en una red interna separada. `app_portal` no recibe permisos nuevos.

| ID | Escenario | Rama y commit | Comando o pasos | Resultado | Evidencia |
| --- | --- | --- | --- | --- | --- |
| R08 | La consulta pública devuelve solo cinco campos, sin titular ni montos | `consulta-pago` · hash en el PR | `docker compose exec -T web python manage.py test tests.test_consulta_pago_web tests.test_consulta_pago_aplicacion` | aprobado | `test_r08_*` |
| R06 | El pago rechaza campos de tarjeta y el esquema no tiene columnas de tarjeta | `consulta-pago` · hash en el PR | `manage.py test tests.test_consulta_pago_web tests.test_consulta_pago_persistencia` | aprobado | `test_r06_*` |
| R13 | 50 reintentos con la misma clave dejan 1 pago; 50 confirmaciones simultáneas en PostgreSQL, con la misma clave o con claves distintas, dejan 1 pago | `consulta-pago` · hash en el PR | `manage.py test tests.test_consulta_pago_persistencia` | aprobado | `test_r13_*`, `test_rs10_*` |
| R16 (apoyo) | Sin deuda habilita, la deuda pendiente bloquea y la confirmación habilita | `consulta-pago` · hash en el PR | `manage.py test tests.test_consulta_pago_persistencia` | aprobado | `test_r16_*` |
| RS08 | Un titular ajeno y un Inspector reciben 403; sin sesión se recibe 401 | `consulta-pago` · hash en el PR | `manage.py test tests.test_consulta_pago_web` | aprobado | `test_valores_*`, `test_pago_valida_*` |

## Pendientes

- **Inicio de sesión.** No hay pantalla de inicio de sesión para el titular. Las pruebas usan `force_login` y las cuentas demo no tienen contraseña utilizable. Se resuelve en la integración.
- **Persistencia de las entidades.** `PagoPort` y los adaptadores de las entidades deben pasar a sus esquemas y usuarios propios: `pago`/`app_pago`, `ant`/`app_ant`, `sri`, `prefectura` y `rc`. Por ahora usan `portal` o datos en memoria.
- **Consulta pública.** Falta el límite de solicitudes y la protección anti-bots.
- **Registro Civil.** La validación de cédula con el módulo 10 (R10) está pendiente.
