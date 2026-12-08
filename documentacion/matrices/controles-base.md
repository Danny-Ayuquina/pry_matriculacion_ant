# Matrices, MITRE y controles de la base

La fuente para los identificadores y criterios es la [matriz de riesgos del proyecto](Matrices%20matriculacion%20vehicular.md). La tabla vincula la cobertura de este avance con la evidencia que se puede repetir.

| Matriz | Prevención en esta base | Verificación |
| --- | --- | --- |
| **RS14** · interceptación | HTTPS con Caddy y CA local, TLS 1.2–1.3 y redirección de HTTP. Caddy establece la señal HTTPS que usa Django. Solo se publica Caddy en loopback. | `scripts/verificar_https.py` valida redirección, cadena y hostname para ambos protocolos. `docker compose ps` muestra los puertos publicados. El tramo interno usa HTTP dentro de la red de Compose. |
| **RS01, R29** · credenciales del personal | Django configura scrypt y la validación de longitud mínima de 12 caracteres. Las claves de aplicación y base de datos se generan localmente. | Prueba de generación y verificación del hash y de rechazo de una clave corta. MFA y límites de intentos quedan pendientes. |
| **RS02, R30** · sesión y cookies | Cookies de sesión y CSRF con `Secure`, `HttpOnly` y `SameSite=Lax`, middleware de CSRF y lista cerrada de hosts. | Pruebas de configuración, solicitud de escritura sin token, host admitido y cabeceras de seguridad. El cierre por inactividad se verifica cuando exista la sesión del personal. |
| **RS04, RS05, R31, R32** · credenciales y privilegios | El contenedor de Django recibe la credencial de `app_portal`. El rol opera en `portal`, sin permisos de superusuario ni de creación de roles o bases. PostgreSQL tiene una red interna sin puerto publicado. | Migraciones aplicadas como `app_portal` y comprobación de permisos en PostgreSQL. Quedan pendientes los esquemas, usuarios y permisos específicos de las entidades simuladas. |
| **RS07, RS08, RS15, R16, R26, R28** · transiciones, titularidad y roles | Validaciones de dominio para dueño del trámite, condición de pago, turno de la RTV y separación Inspector/Emisor. La entrada convierte usuarios activos en actores desde sus grupos. | Pruebas unitarias de separación de funciones, autorización del titular y estados permitidos. Los integrantes repiten esas verificaciones sobre sus operaciones HTTP y persistencia. |
| **R08, R42** · minimización y datos sintéticos | El contrato de consulta pública expone marca, modelo, año, clase y vigencia. Los ejemplos de la base usan identificadores de demostración. | Revisar la forma del contrato y los datos de los tests. La respuesta HTTP de consulta se verifica en la rama de Danny. |
| **RS10, RS12, R13, R17, R34** · concurrencia, idempotencia y auditoría | Contratos de reserva atómica, confirmación con clave de idempotencia y registro de eventos. | Los controles de persistencia, las pruebas concurrentes y la bitácora verificable quedan pendientes en los módulos correspondientes. |

## Relaciones con MITRE ATT&CK Enterprise

- **RS14** tiene relación con la observación e intermediación del tráfico descritas en **T1040** y **T1557**. TLS con verificación del certificado aplica **M1041** al tramo navegador–Caddy. [T1040](https://attack.mitre.org/techniques/T1040/) · [T1557](https://attack.mitre.org/techniques/T1557/) · [M1041](https://attack.mitre.org/mitigations/M1041/)
- La separación de redes y la ausencia de un puerto público para la base aplican el principio de **M1030** en el entorno local. [M1030](https://attack.mitre.org/mitigations/M1030/)
- Los roles separados de Inspector y Emisor y la cuenta restringida de PostgreSQL se relacionan con **M1026**. MFA del personal sigue como control pendiente de **RS01/R29**. [M1026](https://attack.mitre.org/mitigations/M1026/) · [M1032](https://attack.mitre.org/mitigations/M1032/)
