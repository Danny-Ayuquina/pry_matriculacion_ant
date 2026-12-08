# Renovación de matrícula vehicular: arquitectura hexagonal

Monolito web · puertos y adaptadores · un esquema y un usuario por entidad (versión B)

## Actores

- Público
- Titular
- Inspector
- Emisor
- Auditor
- Reloj

## Entrada

**Certificado SSL local (para HTTPS)**

**Interfaz web: Django (adaptador de entrada)**

- Sesión y roles
- MFA del personal
- Anti-bots y límite de solicitudes
- Consulta pública sin datos personales
- Protección CSRF

**Tareas programadas**

- Avisos y conservación

## Núcleo: aplicación y dominio

**Casos de uso (puertos de entrada):** AgendarTurno · RegistrarRTV · EmitirDocumento

**Etapas**

1. Consulta
2. Pago
3. Turno
4. Revisión técnica
5. Emisión

**Dominio en Python puro:** sin modelos ni ORM de Django

**Reglas del proceso**

- Sin pago no hay turno · sin RTV aprobada no hay emisión
- Estados validados en el servidor
- Idempotencia · cupo atómico

## Puertos de salida, adaptadores e infraestructura

| Puerto de salida | Adaptador | Usuario de base | Destino | Contenido del destino |
|---|---|---|---|---|
| ConsultaVehiculoPort | Adaptador ANT (implementa 2 puertos) | `app_ant` | `ant` (PostgreSQL) | vistas · función · proc. emisión |
| EmisionPort | Adaptador ANT (implementa 2 puertos) | `app_ant` | `ant` (PostgreSQL) | vistas · función · proc. emisión |
| ImpuestoPort | Adaptador SRI | `app_sri` | `sri` (PostgreSQL) | vista |
| PrefecturaPort | Adaptador Prefectura | `app_pref` | `prefectura` (PostgreSQL) | vista: tasa vial y peajes |
| IdentidadPort | Adaptador R. Civil | `app_rc` | `rc` (PostgreSQL) | función |
| PagoPort | Adaptador de pago | `app_pago` | `pago` (PostgreSQL) | procedimiento · vista |
| TramiteRepository | Repositorios (ORM de Django) | `app_portal` | `portal` (PostgreSQL) | trámites, turnos y tarifas |
| TurnoRepository | Repositorios (ORM de Django) | `app_portal` | `portal` (PostgreSQL) | trámites, turnos y tarifas |
| BitacoraPort | Adaptador bitácora (solo INSERT) | `app_bitacora` | `auditoria` (PostgreSQL) | bitácora con hash · lee el Auditor |
| NotificacionPort | Adaptador correo | — | Servidor de correo | simulado |

## Flujo

- Público, Titular, Inspector, Emisor y Auditor → (HTTPS) → Interfaz web → Núcleo
- Reloj → Tareas programadas → Núcleo
- Cada adaptador de salida implementa su puerto
- Cada adaptador de salida usa su destino en la infraestructura

## Transversal

TLS 1.2+ con certificado SSL local · cifrado AES-256-GCM · mínimo privilegio · bitácora encadenada por hash · claves en variables de entorno o gestor de secretos

## Leyenda

| Símbolo | Significado |
|---|---|
| Flecha continua | usa o invoca |
| Flecha punteada con punta hueca | implementa el puerto |
| `app_xxx` | usuario de base propio con permisos mínimos |
