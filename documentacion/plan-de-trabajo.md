# Plan de trabajo para el prototipo de matriculación vehicular

**Entrega del 8 de diciembre de 2026 · Equipo de cinco integrantes**

**Base verificada y disponible en `origin/main`.** Las ramas del equipo parten del [commit de la base `7e5b128`](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/commit/7e5b128f327b0621e59eaa6f5da12c0474d987f4). En la implementación se verificaron 11 pruebas, las migraciones en PostgreSQL con el rol `app_portal`, la redirección HTTP 308 y TLS 1.2 y 1.3 con certificado y hostname validados.

La demo recorre la renovación anual en un entorno local con datos sintéticos. El titular consulta el vehículo y sus valores, confirma un pago simulado si tiene deuda, agenda un turno y recibe un comprobante de demostración después de una RTV aprobada. La aplicación web se abre por HTTPS con un certificado local validado.

## Contexto que todos deben leer

- [Arquitectura hexagonal](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/blob/9f11971/documentacion/arquitectura/Arquitectura%20hexagonal%20final.md). Django recibe las solicitudes web, el dominio se implementa en Python puro y la persistencia e integraciones se conectan mediante puertos. La arquitectura objetivo contempla PostgreSQL con esquemas y usuarios por entidad.
- [Flujo de matriculación](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/blob/9f11971/documentacion/flujo%20de%20procesos/Diagrama%20de%20flujo%20matriculaci%C3%B3n.md). Con valores pendientes se espera la confirmación del pago. Si no hay valores pendientes, se puede reservar directamente. La RTV rechazada deja observaciones e impide emitir.
- [Matrices de riesgos](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/blob/9f11971/documentacion/matrices/Matrices%20matriculacion%20vehicular.md). Los IDs de este plan vinculan cada tramo con los riesgos y permiten distinguir las pruebas del prototipo de la verificación completa descrita en las matrices.
- [Arranque y pruebas de la base](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/blob/7e5b128f327b0621e59eaa6f5da12c0474d987f4/README.md) · [Contratos compartidos](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/blob/7e5b128f327b0621e59eaa6f5da12c0474d987f4/documentacion/arquitectura/contratos-base.md) · [Controles y MITRE ATT&CK](https://github.com/Danny-Ayuquina/pry_matriculacion_ant/blob/7e5b128f327b0621e59eaa6f5da12c0474d987f4/documentacion/matrices/controles-base.md).

Para hoy, los adaptadores institucionales, el cobro y el documento se simulan. La guía de arranque indicará qué persistencia usa la base y qué controles quedan pendientes. El flujo completo de reinspección, MFA, cifrado en reposo, mínimo privilegio por entidad, bitácora encadenada y notificaciones quedan como trabajo posterior.

## Orden y responsables

| Momento | Responsable | Rama | Estado | Entrega a los demás |
| --- | --- | --- | --- | --- |
| Primero | Julio Blacio | `main` | Base publicada y verificada. | Base arrancable por HTTPS, guía, contratos compartidos, casos de datos sintéticos y comando de pruebas. |
| En paralelo | Danny Ayuquina | `consulta-pago` | Base disponible. | Consulta pública, validación del titular simulado y condición de pago que consumen turnos y emisión. |
| En paralelo | Pablo Domínguez | `turnos` | Base disponible. | Reserva persistida con condición de pago, centro, fecha, hora y cupo. Entrega la referencia del turno a RTV. |
| En paralelo | Andrea Raura | `revision-tecnica` | Base disponible. | Registro de RTV por el Inspector. Entrega a emisión el resultado persistido. |
| En paralelo | Sebastián Lasso | `emision-auditoria` | Base disponible. | Documento simulado emitido por el rol Emisor y evento básico de auditoría. |
| Cierre | Danny y Julio | `main` | Pendiente de los cuatro módulos. | Ramas integradas, demo completa y evidencia vinculada al hash final. |

## Qué debe entregar cada integrante

### Julio · Base hexagonal y HTTPS

- Crea la estructura común de dominio, aplicación, adaptadores e infraestructura. Deja un punto de arranque web comprobable y una guía con la versión de Python, instalación, variables requeridas, preparación de la persistencia, carga de datos sintéticos y ejecución de pruebas.
- Publica el mapa de módulos y los nombres reales de los contratos. Registra para cada operación sus entradas, salidas y errores esperados. Acuerda los identificadores del trámite y turno, la condición de pago, el resultado de RTV, los roles y el formato de fecha y hora. Deja datos de prueba compartidos para un vehículo sin deuda y uno con deuda.
- Configura **navegador → Caddy con certificado local → Django → casos de uso**. Deja documentado cómo confiar en el certificado público de la CA en la máquina de la demo y mantén las claves privadas fuera de Git.
- **Pruebas · RS14.** Arranca desde una copia limpia, abre la ruta de comprobación por HTTPS con el certificado validado, confirma la versión negociada de TLS y la redirección desde HTTP. Comprueba que la escucha de Django se limita al equipo o a la red interna del entorno.
- **Entrega.** Publica la base directamente en `main` y comparte el hash, las rutas de la guía y contratos, el comando de pruebas y el resultado del arranque.

### Danny · Consulta y pago

- Implementa el tramo de consulta con los puertos definidos en la base y adaptadores simulados. Usa el contrato compartido de titularidad. La consulta pública por placa expone la vista reducida del vehículo. El titular puede ver sus valores dentro de su trámite.
- Deja tres escenarios consumibles por Pablo y Sebastián: trámite sin valores pendientes, trámite con deuda pendiente y trámite con pago confirmado. La simulación registra la clave del intento y el estado del pago. El esquema de pago prescinde de datos de tarjeta.
- **Pruebas · R06, R08, R13.** Verifica los campos de la consulta pública, la habilitación sin deuda, el bloqueo con deuda pendiente y la confirmación del pago. Repite la confirmación con la misma clave y comprueba que existe un solo pago registrado.
- **Entrega.** Comparte los casos sintéticos y la operación que permite leer la condición de pago. Coordina con Julio la integración final.

### Pablo · Turnos

- Implementa `AgendarTurno` y el repositorio correspondiente. Lee desde el servidor la condición de pago publicada por Danny. La reserva guarda el trámite, centro, horario y referencia del turno. Usa `America/Guayaquil` (UTC−5) para elegir y mostrar el horario.
- Resuelve el último cupo en la capa de persistencia y devuelve un resultado claro cuando ya está ocupado. Comparte con Andrea la forma de recuperar el turno que debe revisar.
- **Pruebas · R16, R17.** Una deuda pendiente no crea turno. Un trámite habilitado reserva un cupo disponible. Dos reservas simultáneas para el último cupo dejan una sola confirmación. Una reserva de las 20:30 de Ecuador conserva fecha y hora locales al consultar de nuevo aunque en UTC corresponda al día siguiente.
- **Entrega.** Indica en qué persistencia se ejecutó la prueba concurrente y adjunta el resultado. La matriz R17 también contempla una carga mayor y reintentos. Registra esa cobertura según lo realmente ejecutado.

### Andrea · Revisión técnica vehicular

- Implementa `RegistrarRTV`, consume un turno existente y comprueba el rol Inspector. Persiste la aprobación o el rechazo. Para el rechazo usa observaciones de demostración e indica que el trámite requiere una nueva revisión.
- Proporciona a Sebastián una consulta del resultado persistido de la RTV. Construye tus pruebas con el caso sintético de turno acordado si el repositorio de Pablo sigue en desarrollo.
- **Pruebas · RS15, R28.** Un Inspector puede registrar una RTV para un turno válido. El rol Emisor recibe una denegación, un turno inexistente no genera resultado y la RTV rechazada conserva las observaciones y mantiene la emisión bloqueada.
- **Entrega.** Comparte el contrato para leer la RTV y los casos aprobada y rechazada que necesita emisión.

### Sebastián · Emisión y evento de auditoría

- Implementa `EmitirDocumento`. Lee la condición de pago de Danny y el resultado de RTV de Andrea. Comprueba que el usuario tiene el rol Emisor. Genera un comprobante identificado como simulación y registra un evento básico asociado al trámite.
- Usa el puerto de emisión acordado. Coordina con Danny si consulta y emisión comparten el adaptador ANT. El evento incluye la referencia del trámite, el tipo de evento, la fecha y el identificador interno del actor de prueba.
- **Pruebas · R26, R28.** Con rol Emisor, pago al día y RTV aprobada se genera el comprobante y su evento. Al variar por separado el rol, la condición de pago y el resultado de RTV, comprueba que los casos inhabilitados no generan un documento válido.
- **Entrega.** Comparte un comprobante de ejemplo, la evidencia del evento y la lista de controles de auditoría que se implementaron en este avance.

## Instrucción común para los agentes

Cada integrante entrega a su agente este plan y su sección de trabajo. Puede copiar esta instrucción y completar su rama y nombre:

> Trabaja en **[rama]** desde el commit **`7e5b128f327b0621e59eaa6f5da12c0474d987f4`** de `origin/main`. Implementa la sección de **[integrante]**. Antes de editar, lee `README.md`, `documentacion/arquitectura/contratos-base.md`, `documentacion/matrices/controles-base.md`, la arquitectura, el flujo y las filas de riesgo asignadas. Identifica los módulos de tu tramo y los contratos que consumes o entregas. Usa datos sintéticos y reutiliza los contratos publicados. Si necesitas un cambio compartido, informa a Julio y al integrante que lo consume. Mientras otro módulo esté en desarrollo, usa un doble de prueba que respete el contrato. Ejecuta las pruebas de tu tramo y `docker compose exec -T web python manage.py test`. Devuélveme los archivos modificados, el hash de tu rama, los comandos ejecutados con sus resultados y los pendientes. Deja la integración en `main` a cargo de Danny.

Para crear una rama, ejecutar `git fetch origin` y luego `git switch -c NOMBRE_DE_RAMA 7e5b128f327b0621e59eaa6f5da12c0474d987f4`, sustituyendo el nombre de la rama. Si la rama ya existe, revisar su estado y coordinar cómo incorporar la base. Cada integrante revisa el diff antes de publicar su rama y registra cualquier prueba pendiente.

## Integración y cierre

1. **Partir de la base publicada.** Danny, Pablo, Andrea y Sebastián verifican su acceso y crean sus ramas a partir del hash indicado. Cada uno comprueba el arranque y revisa los contratos de su módulo.
2. **Revisar cada aporte.** Su autor incorpora el `main` actualizado a su rama, comprueba el arranque y ejecuta sus pruebas. Comparte el diff mediante PR a `main` o por el canal del equipo, junto con el hash y la evidencia. El PR queda recomendado para reunir el diff y la revisión en un mismo lugar.
3. **Integrar por dependencia.** Danny incorpora primero consulta y pago, luego turnos, RTV y emisión. Prueba el resultado combinado con el `main` actualizado antes de cada fusión. Si aparecen conflictos, Danny coordina su resolución con los autores y repiten las pruebas afectadas. Julio revisa los cambios a contratos y configuración común.
4. **Demostrar y registrar.** Reservar la última hora para integración y demo. Danny y Julio arrancan desde el hash final y muestran el recorrido completo por HTTPS con pago simulado. Añaden tres verificaciones breves: el trámite sin deuda va directo a turnos, la deuda pendiente bloquea la reserva y la RTV rechazada bloquea la emisión. Registrar el hash, la hora local, los resultados y los pendientes.

Para cada evidencia, registrar **ID de riesgo, escenario, rama y commit, comando o pasos, resultado y enlace a la evidencia**. Usar los estados **aprobado**, **fallido** o **pendiente**. El formato sirve tanto para el texto de un PR como para el registro de demo.

## CI y despliegue

Para la entrega de hoy se puede integrar con las pruebas locales y la revisión del diff. Cuando la base tenga un comando de pruebas reproducible, una CI mínima con GitHub Actions puede instalar las dependencias, preparar las dependencias de prueba que use el proyecto y ejecutar ese mismo comando en cada PR a `main` y cada push a `main`. La confianza del certificado en el navegador de la demo se comprueba en esa máquina. Dejar el despliegue automático para un avance que cuente con un entorno de destino. [Guía de GitHub Actions para Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
