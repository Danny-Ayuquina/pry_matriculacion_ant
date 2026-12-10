# Plan de trabajo para el prototipo de matriculación vehicular

La demo local recorre la renovación anual con datos sintéticos. El titular consulta el vehículo y sus valores, confirma un pago simulado si tiene deuda, agenda un turno, pasa la revisión técnica vehicular (RTV) y recibe un comprobante simulado. La entrada web opera por HTTPS con un certificado local de Caddy.

## Avance integrado en main

| Tramo | Responsable | Estado y evidencia |
| --- | --- | --- |
| Base hexagonal y HTTPS | Julio Blacio | Publicada en [`7e5b128`](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/commit/7e5b128f327b0621e59eaa6f5da12c0474d987f4). Incluye Caddy, Django, PostgreSQL, los contratos del dominio y la guía de arranque. Se verificaron la CA local, la redirección HTTP 308 y TLS 1.2 y 1.3 (**RS14**). |
| Consulta y pago | Danny Ayuquina | [PR #1](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/pull/1) integrado. Incluye consulta pública de cinco campos, titularidad, pago simulado idempotente y los tres estados de pago. Se corrigieron los formularios multipart con CSRF y el reinicio de los escenarios (**R06, R08, R13, RS08**). |
| Revisión técnica | Andrea Raura | [PR #2](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/pull/2) integrado. El Inspector registra la RTV y la consulta devuelve estado y observaciones coherentes, incluso durante el reinicio de la demo. La corrección de Julio quedó en [`aefd6e3`](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/commit/aefd6e3d5e156010a42eee713066f040ff1e105e) con **58 pruebas aprobadas en PostgreSQL** (**RS15, R23, R28**). |
| Turnos | Danny Ayuquina | [PR #3](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/pull/3) integrado en [`730466a`](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/commit/730466ad9cb0a76b7054f3016448e37f1f2f0043). Reserva persistida en PostgreSQL con cupo atómico, validación de pago en servidor, horario `America/Guayaquil` y conexión con RTV (**R16, R17**). |
| Emisión y auditoría | Danny Ayuquina | [PR #4](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/pull/4) integrado en [`fec0688`](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/commit/fec0688). Emisión simulada condicionada a pago al día y RTV aprobada, separación Inspector/Emisor y registro de eventos en bitácora (**R26, R28**). |
| Portal web y rediseño frontend | Julio Blacio / Andrea Raura | Rama `mejoras-frontend` integrada en `main`. Separa la consulta pública (`/`) del panel autenticado (`/panel/`), incorpora diseño civic-tech responsivo, stepper de 5 etapas, bandeja de turnos, mesa de validación, bitácora en línea de tiempo, reloj `ECT` en cabecera, placas ecuatorianas (`PBA-4821`, `PCQ-9104`, `GBA-3317`) con autocompletado y **113 pruebas aprobadas en PostgreSQL**. |

Las ramas `consulta-pago`, `revision-tecnica`, `turnos` y `emision-auditoria` quedaron integradas en `main`.

## Estado de entregables

| Orden | Responsable | Rama | Estado | Entrega |
| --- | --- | --- | --- | --- |
| 1 | Danny Ayuquina | `turnos` | Integrada (`#3`) | Reserva persistida con control de cupo, hora local y conexión de RTV al repositorio real de turnos. |
| 2 | Danny Ayuquina | `emision-auditoria` | Integrada (`#4`) | Comprobante simulado con control de rol, pago y RTV, más registro de eventos en bitácora. |
| 3 | Julio Blacio | `main` | Completado | Revisión de PRs, pruebas combinadas sobre PostgreSQL y verificación HTTPS. |
| 4 | Julio y Danny | `main` | Completado | Integración secuencial de turnos y emisión y recorrido completo por HTTPS. |
| 5 | Julio Blacio | `mejoras-frontend` | Completado | Auditoría de usabilidad, accesibilidad y móvil sobre las 6 pantallas del portal. |
| 6 | Julio / Andrea | `mejoras-frontend` → `main` | Integrada | Rediseño civic-tech completo, verificación visual en escritorio/móvil, guía de arquitectura hexagonal y 113 pruebas aprobadas. |

## Danny · Turnos

- Implementar `AgendarTurno` y `TurnoRepository`. Leer la condición de pago persistida en el servidor. Guardar la referencia del turno, el centro, la fecha y el cupo. Usar `America/Guayaquil` (UTC−5) para recibir y mostrar el horario.
- Conectar el registro de RTV y sus escenarios con el repositorio persistido. Un turno recién reservado debe poder usarse para registrar una RTV. Coordinar con Julio si cambia un contrato compartido.
- **Pruebas · R16 y R17.** Verificar que un titular con deuda pendiente no puede reservar, que se puede reservar sin deuda o con pago confirmado y que dos solicitudes sobre el último cupo dejan una sola confirmación en PostgreSQL. Probar una reserva a las 20:30 locales que en UTC corresponda al día siguiente. Registrar el alcance real de la prueba de concurrencia.

## Danny · Emisión y auditoría

- Implementar `EmitirDocumento` usando la condición de pago y la RTV persistidas. El rol Emisor genera un comprobante claramente identificado como simulación. Registrar un evento con la referencia del trámite, el tipo de evento, la fecha y el identificador interno del actor.
- **Pruebas · R26 y R28.** Verificar que un Emisor con el pago al día y la RTV aprobada obtiene el comprobante y que se registra el evento. Probar por separado la deuda pendiente, la RTV pendiente, la RTV rechazada y el rol Inspector. En esos casos se deniega la emisión.
- Entregar un comprobante de ejemplo, evidencia del evento y los controles de auditoría cubiertos por este avance. La bitácora encadenada por hash se mantiene como trabajo posterior.

## Revisión e integración

1. Danny crea `turnos` y `emision-auditoria` desde el `origin/main` actualizado y abre un PR por rama hacia `main`. Adjunta el hash y la evidencia de las pruebas de cada tramo.
2. Julio revisa el diff, prueba los escenarios de éxito y de rechazo y coordina los ajustes con Danny. Para cada evidencia se registra el ID de riesgo, escenario, rama y commit, pasos, resultado y enlace.
3. Julio y Danny integran primero turnos. Después prueban emisión combinada con el `main` que ya incluye turnos y RTV. En el cierre comprueban el recorrido completo por HTTPS y verifican cómo queda el reinicio de la demo con las nuevas dependencias.
4. La demo se ensaya en la laptop de presentación con el commit integrado, datos sintéticos y el certificado validado en el navegador. Se registra el hash final y los resultados.

## Auditoría del frontend y cambios

Cuando Danny termine y se integren sus ramas, Julio recorrerá el flujo local con Antigravity sobre el mismo commit que se probó. La auditoría revisará navegación, claridad de estados y errores, accesibilidad básica y adaptación a diferentes tamaños de pantalla. Julio entregará a Andrea los hallazgos priorizados, con el paso del flujo afectado, una captura si corresponde y el cambio esperado.

Andrea aplicará los ajustes acordados desde el `main` que contiene el flujo integrado. El PR de frontend incluirá capturas de antes y después y una comprobación del recorrido por HTTPS. Si un hallazgo requiere cambiar reglas del dominio, permisos o contratos, Andrea lo coordinará con Julio antes de editar esa parte.

## Instrucción para los agentes

> Trabaja en la rama indicada desde el `origin/main` actualizado. Lee tu sección, la guía de arranque, el flujo y los contratos que consume tu módulo. Reutiliza el estado persistido del trámite y usa los datos sintéticos del proyecto. Si necesitas cambiar un contrato que otro módulo consume, coordínalo con Julio. Ejecuta las pruebas de tu tramo y `docker compose exec -T web python manage.py test`. Entrega el hash, los comandos ejecutados, los resultados y los pendientes en tu PR.

Para crear cada rama, ejecuta `git fetch origin` y luego `git switch -c NOMBRE_DE_RAMA origin/main`, sustituyendo el nombre. Si la rama ya existe, revisa su estado antes de actualizarla.

## Referencias y entorno

- [Guía de arranque y pruebas](../README.md) · [Arquitectura hexagonal](arquitectura/Arquitectura%20hexagonal%20final.md) · [Guía de demostración hexagonal](arquitectura/guia-demostracion-hexagonal.md) · [Contratos compartidos](arquitectura/contratos-base.md).
- [Flujo de matriculación](flujo%20de%20procesos/Diagrama%20de%20flujo%20matriculaci%C3%B3n.md) · [Matrices de riesgos](matrices/Matrices%20matriculacion%20vehicular.md) · [Controles y MITRE ATT&CK](matrices/controles-base.md).
- [Consulta y pago](arquitectura/consulta-pago.md) · [Turnos](arquitectura/turnos.md) · [Revisión técnica](arquitectura/rtv.md) · [Emisión y auditoría](arquitectura/emision-auditoria.md).

El equipo continúa con la revisión de los PR y las pruebas locales en Docker Compose. Una CI mínima puede ejecutar el mismo comando de pruebas en los PR a `main` cuando el equipo decida incorporarla. La reinspección completa, MFA, cifrado en reposo, esquemas y usuarios por entidad, notificaciones y despliegue automático quedan para avances posteriores.
