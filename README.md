# Prototipo de matriculación vehicular

Base local para implementar los cinco tramos del proceso de renovación anual. El punto de entrada publicado es **https://localhost:8443**. Caddy termina TLS y reenvía a Django. PostgreSQL persiste las tablas iniciales de autenticación y sesión en el esquema `portal`.

## Arranque en Windows

Requisitos en el host: Docker Desktop con Compose activo y Python 3.12. Desde la raíz del repositorio:

```powershell
py -3.12 scripts/preparar_entorno.py
docker compose up -d --build
docker compose ps
docker compose logs --tail 30 web
```

El primer comando crea `.env` con valores aleatorios independientes. Si el archivo ya existe, conserva sus claves y añade solo las que falten. Los servicios reutilizan sus volúmenes entre arranques. El rol de PostgreSQL se inicializa con el volumen de datos nuevo. Si se rotan sus credenciales en un volumen existente, también deben actualizarse las contraseñas de los roles de PostgreSQL.

## Verificar el certificado y ejecutar pruebas

Cuando Django haya aplicado las migraciones y esté escuchando, exporta **solo el certificado raíz público** y ejecuta la comprobación desde el host:

```powershell
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-local-root.crt
py -3.12 scripts/verificar_https.py ./caddy-local-root.crt
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py test
```

`manage.py test` usa `matriculacion/web/settings_pruebas.py`. Esa configuración crea la base de test en el servicio `db_pruebas`, un PostgreSQL efímero en memoria con el rol `app_pruebas`, de red interna y sin puertos. Así, `app_portal` sigue sin permiso para crear bases.

Para cargar los trámites sintéticos de consulta y pago, ejecuta:

```powershell
docker compose exec -T web python manage.py cargar_demo_consulta_pago
```

El script comprueba la redirección desde el puerto 8080 y valida la cadena y el hostname de `localhost` con TLS 1.2 y 1.3. Para ver la demo en el navegador, confía en el certificado público de esta CA local en ese navegador o en el almacén de confianza de la máquina de pruebas. Caddy mantiene la clave de firma dentro del volumen. Evita publicar `.env`, los certificados de trabajo o ficheros privados.

`GET /salud/` devuelve `{"estado":"ok"}` cuando la entrada llega a Django. El puerto de Django y el de PostgreSQL son internos. La red local del proyecto incluye **solo** los contenedores de este entorno. Para detenerlos y conservar los datos, usa `docker compose down`.

## Integración del equipo

- [Arquitectura hexagonal](documentacion/arquitectura/Arquitectura%20hexagonal%20final.md)
- [Contratos y convenciones de la base](documentacion/arquitectura/contratos-base.md)
- [Flujo de matriculación](documentacion/flujo%20de%20procesos/Diagrama%20de%20flujo%20matriculaci%C3%B3n.md)
- [Trazabilidad y MITRE ATT&CK](documentacion/matrices/controles-base.md)
- [Tramo de consulta y pago](documentacion/arquitectura/consulta-pago.md)
- [Tramo de revisión técnica](documentacion/arquitectura/rtv.md)
- [Tramo de turnos](documentacion/arquitectura/turnos.md)
- [Tramo de emisión y auditoría](documentacion/arquitectura/emision-auditoria.md)
