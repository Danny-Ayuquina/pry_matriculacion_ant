# Tramo de emisión y evento de auditoría

Rama `emision-auditoria`, creada desde `7e5b128f327b0621e59eaa6f5da12c0474d987f4`, con `main` (`11935e9`) incorporado para leer la condición de pago de consulta y pago y el resultado de RTV. El código está en `matriculacion/emision/`.

## Módulos

| Archivo | Capa | Contenido |
| --- | --- | --- |
| `aplicacion.py` | Aplicación, Python puro | `EmitirDocumento`, `ConsultarDocumento`, `ConsultarBitacora` y los tipos de evento |
| `models.py`, `repositorios.py` | Persistencia en `portal` (ORM) | `DocumentoEmitido`, `EventoBitacora`, `EmisionAntSimulada` (`EmisionPort`) y `BitacoraDjango` (`BitacoraPort`) |
| `vistas.py`, `urls.py` | Entrada Django | Rutas HTTP del tramo |

## Reglas de la emisión

1. **Validación previa.** `EmitirDocumento` carga el trámite desde `TramiteRepositorioDjango` y aplica `validar_emision`.
   - Rol: Emisor, y no Inspector a la vez.
   - Pago al día (`sin_deuda` o `confirmado`).
   - RTV `aprobada`.
2. **Separación de funciones sobre el trámite (RS15).** Lee la RTV con el contrato de Andrea (`RevisionRepositorioDjango().obtener`). Quien registró la RTV no puede emitir, aunque hoy tenga el rol Emisor.
3. **Revalidación en la ANT simulada.** `EmisionAntSimulada.emitir` bloquea la fila del trámite (`SELECT ... FOR UPDATE`) y vuelve a comprobar pago y RTV antes de registrar el documento (RS07).
4. **Un documento por trámite.** Una segunda emisión, también si es simultánea, devuelve el mismo comprobante y no registra otro evento.
5. **Documento y evento juntos.** El documento y su evento `documento_emitido` se confirman en la misma transacción (R27).
6. **Intentos rechazados.** Un rol no permitido, un pago pendiente o una RTV no aprobada no generan documento y registran el evento `emision_rechazada`.

**Adaptador ANT.** La arquitectura asigna `ConsultaVehiculoPort` y `EmisionPort` a un mismo adaptador ANT. Mientras el esquema `ant` y el usuario `app_ant` no existan, se usan dos clases simuladas: `AntSimulado` (consulta, en memoria) y `EmisionAntSimulada` (emisión, persistida en `portal`). Se unificarán cuando exista ese esquema.

## Comprobante de ejemplo

`POST /tramites/tramite-demo-1/emision/` por HTTPS con el usuario `emisor-demo`. Es la misma respuesta que ve el titular en `GET /tramites/tramite-demo-1/documento/`:

```json
{
  "referencia": "SIM-2026-A44FA356953B",
  "tramite_id": "tramite-demo-1",
  "documento": "Documento anual de circulación",
  "placa": "DEMO-001",
  "periodo": 2026,
  "emitido_en": "2026-12-09T23:40:54.311962-05:00",
  "simulacion": true,
  "leyenda": "SIMULACIÓN DE DEMOSTRACIÓN · SIN VALIDEZ LEGAL"
}
```

- **Referencia:** tiene 48 bits aleatorios y prefijo `SIM-`.
- **Marca de simulación:** la restricción `documento_solo_simulacion` impide guardar un documento sin ella.
- **Sin datos del titular:** el comprobante no incluye datos personales.

## Evento de auditoría

`EventoBitacora` guarda solo los cuatro campos de `EventoAuditoria`: `tipo`, `tramite_id`, `actor_id` (identificador interno de la cuenta) y `ocurrido_en`.

Ejemplo leído por `auditor-demo` con `GET /tramites/tramite-demo-1/bitacora/`:

```json
{"tramite_id": "tramite-demo-1",
 "eventos": [{"tipo": "documento_emitido", "actor_id": "4", "ocurrido_en": "2026-12-09T23:40:54.313123-05:00"}]}
```

| Tipo de evento | Cuándo |
| --- | --- |
| `documento_emitido` | Emisión exitosa, en la misma transacción que el documento |
| `emision_rechazada` | Intento con un rol no permitido, pago pendiente o RTV no aprobada |
| `bitacora_consultada` | Cada lectura de la bitácora por el Auditor |

## Controles de auditoría implementados en este avance

| Control | Matriz | Verificación |
| --- | --- | --- |
| Evento por cada emisión, en la misma transacción que el documento | R27, R28 | Prueba de emisión y prueba concurrente: 1 documento y 1 evento |
| Evento por cada intento de emisión rechazado | R28 | 4 roles no permitidos generan 4 `emision_rechazada` |
| Bitácora de solo inserción: un trigger de PostgreSQL rechaza `UPDATE` y `DELETE` | R34, RS12 | Prueba automática y prueba en vivo con `app_portal` en la base del portal: ambos rechazados |
| Eventos sin datos personales: solo tipo, trámite, ID interno del actor y fecha | R34 | Prueba de las columnas de `bitacora_evento` |
| Solo el Auditor lee la bitácora y cada lectura queda registrada | R35 | Prueba de rol por ruta: Emisor, Inspector y titular reciben 403 |
| El reinicio de la demo borra los documentos simulados pero conserva la bitácora | RS12 | Prueba de reinicio |

**Pendientes de la bitácora** (trabajo posterior según el plan):
- **Cadena de hash y su verificación (R34).**
- **Esquema `auditoria` con el usuario `app_bitacora` limitado a INSERT.** Hoy el dueño de la tabla (`app_portal`) aún podría desactivar el trigger.
- **Plazo de conservación de 5 años.**

## Rutas HTTP

| Método y ruta | Acceso | Respuesta |
| --- | --- | --- |
| `POST /tramites/<id>/emision/` | Emisor | 201 con el comprobante. Una repetición devuelve el mismo |
| `GET /tramites/<id>/documento/` | Titular dueño o Emisor | El comprobante, o 404 si aún no se emitió |
| `GET /tramites/<id>/bitacora/` | Auditor | Eventos del trámite |

**Errores** (la emisión exige CSRF y no admite campos en el cuerpo):

| Código | Causa |
| --- | --- |
| 401 | Sin sesión |
| 403 | Rol no permitido o quien registró la RTV intenta emitir |
| 404 | Trámite inexistente |
| 400 | Campos no admitidos |
| 409 | Pago pendiente o RTV no aprobada |

## Demo

```powershell
docker compose exec -T web python manage.py cargar_demo_emision
docker compose exec -T web python manage.py cargar_demo_emision --emitir
```

- **Sin opciones:** carga la demo de RTV (`tramite-demo-1` aprobada, `tramite-demo-3` rechazada) y la cuenta `auditor-demo`.
- **`--emitir`:** `emisor-demo` emite además el comprobante de `tramite-demo-1`. Repetirlo devuelve el mismo comprobante.
- **`cargar_demo_consulta_pago --reiniciar`:** borra los documentos de los escenarios y deja la bitácora intacta.

## Pruebas del tramo

Todas se ejecutan con `docker compose exec -T web python manage.py test` sobre `db_pruebas`. Resultado del 9 de diciembre de 2026: 79 pruebas aprobadas.

| ID | Escenario | Resultado |
| --- | --- | --- |
| R26 | Con rol Emisor, pago al día y RTV aprobada se generan el comprobante y su evento | aprobado |
| R26 | Pago pendiente con RTV aprobada: 409 y sin documento | aprobado |
| R26 | Pago al día con RTV pendiente o rechazada: 409 y sin documento | aprobado |
| R28 | Inspector, Inspector+Emisor, titular y Auditor: 403 y sin documento | aprobado |
| RS15 | Quien registró la RTV no emite aunque hoy tenga el rol Emisor | aprobado |
| RS07 | La ANT simulada rechaza emitir un trámite no apto aunque se llame directamente | aprobado |
| R27 | 10 emisiones simultáneas en PostgreSQL: 1 documento y 1 evento | aprobado |
| R34, R35 | La bitácora rechaza UPDATE y DELETE, no guarda datos personales y solo la lee el Auditor | aprobado |

## Pendientes

- **Inicio de sesión del personal.** Las cuentas demo no tienen contraseña utilizable, igual que en los demás tramos.
- **Vigencia en la ANT simulada (R27).** Falta la vista de vigencia de la ANT y el esquema `ant`/`app_ant`.
- **Notificación al titular y descarga en PDF.** Pasos 25 y 26 del flujo.
