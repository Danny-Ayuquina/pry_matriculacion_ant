# Contratos de la base

`matriculacion/dominio.py` contiene los tipos y validaciones sin dependencias de Django. `matriculacion/puertos.py` declara qué espera cada caso de uso de los demás módulos. `matriculacion/web/` contiene la entrada y la configuración. Los integrantes implementan sus casos y adaptadores en módulos propios. Antes de cambiar un contrato común, coordinan con Julio y con el integrante que lo consume.

| Responsable | Entrada o contrato que implementará | Contrato que consume o comparte |
| --- | --- | --- |
| Danny · consulta y pago | `ConsultaVehiculoPort`, `IdentidadPort`, `PagoPort` y adaptadores simulados para los valores | Entrega a turnos y emisión un `Tramite` persistido con `Pago.SIN_DEUDA`, `Pago.PENDIENTE` o `Pago.CONFIRMADO`. Para la consulta pública devuelve `VehiculoPublico`. |
| Pablo · turnos | `AgendarTurno` y `TurnoRepository` | Carga el trámite, verifica `validar_reserva` y persiste un `Turno`. Comunica su ID a RTV. `reservar` debe garantizar el cupo de forma atómica. |
| Andrea · RTV | `RegistrarRTV` | Recupera el turno y su trámite, usa `validar_revision` y guarda el resultado del caso. `RTV.PENDIENTE` representa la ausencia de resultado. Las decisiones de revisión son `APROBADA` y `RECHAZADA`. Guarda las observaciones en la persistencia de RTV. |
| Sebastián · emisión | `EmitirDocumento`, `EmisionPort` y `BitacoraPort` | Carga el trámite actualizado, llama a `validar_emision` y produce un comprobante con referencia al trámite. El evento de prueba usa los cuatro campos de `EventoAuditoria`. |

## Reglas de integración

- Para operaciones protegidas, el adaptador Django obtiene el actor desde `actor_de_usuario(request.user)`. El identificador interno proviene de la cuenta y los roles de sus grupos `titular`, `inspector`, `emisor` o `auditor`. Una cuenta con grupos Inspector y Emisor queda bloqueada en ambas validaciones. Cada operación privada debe derivar también la propiedad del recurso de la persistencia.
- Los validadores del dominio devuelven normalmente cuando la operación puede seguir. `PermissionError` representa una denegación y `ValueError` un estado o dato incompatible con la operación. El adaptador verifica primero la sesión, traduce errores de permiso a una respuesta de acceso y usa 409 para conflictos del estado del trámite. Presenta errores sin incluir datos personales ni trazas internas.
- El sistema recibe y conserva horarios con zona. `Turno.inicio` normaliza a UTC y `Turno.inicio_local` aplica `America/Guayaquil`. Al recibir un horario de centro en la interfaz, interprétalo primero en esa zona.
- El trámite usa un ID estable en texto compartido entre repositorios. Para pruebas unitarias pueden usarse referencias como `tramite-demo-1`, `turno-demo-1`, `centro-demo` y placas deliberadamente ficticias como `DEMO-001`. Cubre un caso `SIN_DEUDA` y otro que transite de `PENDIENTE` a `CONFIRMADO`. Los IDs de titular deben coincidir con los del actor de la prueba.
- Los repositorios cargan el estado desde el servidor. Las reglas de reserva concurrente e idempotencia requieren persistencia y restricciones transaccionales en los módulos que las implementen. Una prueba de concurrencia con dobles sirve para el caso de uso y debe complementarse con una prueba sobre PostgreSQL.
- Para futuras pruebas Django que creen una base de test, prepara un servicio PostgreSQL separado con un rol habilitado solo para ese entorno. El rol `app_portal` de esta base tiene permisos de migración en `portal` y carece de permiso para crear bases.
