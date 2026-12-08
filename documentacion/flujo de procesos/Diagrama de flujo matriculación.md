# Diagrama de flujo: matriculación vehicular

## Diagrama

```mermaid
flowchart TD

A([INICIO]) --> B[Ingresar al sistema web]
B --> C[Seleccionar trámite]
C --> D[Ingresar cédula y placa]

D --> E["Consultar ANT, SRI, Registro Civil y Prefectura"]

E --> F{¿Datos y requisitos correctos?}

F -- No --> G[Mostrar errores o requisitos pendientes]
G --> D

F -- Sí --> H["Consultar valores pendientes<br/>SRI: impuesto vehicular<br/>ANT: tasas y multas<br/>Municipio: tasas y revisión técnica<br/>Prefectura: tasa vial y peajes"]

H --> I{¿Existen valores pendientes?}

I -- Sí --> J[Generar orden de pago]
J --> K[Realizar pago]
K --> L{¿Pago confirmado?}
L -- No --> K
L -- Sí --> M

I -- No --> M[Habilitar solicitud de turno]

M --> N[Consultar centros y horarios disponibles]
N --> O[Seleccionar centro, fecha y hora]
O --> P{¿Existe disponibilidad?}

P -- No --> N
P -- Sí --> Q[Reservar turno]

Q --> R[Generar comprobante y notificación]
R --> S[Acudir al centro de revisión]

S --> T[Realizar revisión técnica vehicular]
T --> U{¿Vehículo aprobado?}

U -- No --> V[Generar informe de observaciones]
V --> W[Corregir fallas y solicitar nueva revisión]
W --> N

U -- Sí --> X[Registrar aprobación de RTV]

X --> Y[Validar requisitos de matriculación]
Y --> Z{¿Cumple todos los requisitos?}

Z -- No --> AA[Mostrar requisitos pendientes]
AA --> Y

Z -- Sí --> AB[Emitir matrícula y documento anual]

AB --> AC[Guardar información y bitácora]
AC --> AD[Enviar notificación al ciudadano]
AD --> AE[Descargar documento]
AE --> AF([FIN])
```

## Descripción paso a paso

### 1. Inicio y consulta

1. Ingresar al sistema web.
2. Seleccionar el trámite.
3. Ingresar cédula y placa.
4. Consultar ANT, SRI, Registro Civil y Prefectura.
5. **¿Datos y requisitos correctos?**
   - **No:** mostrar errores o requisitos pendientes y volver al paso 3.
   - **Sí:** continuar al paso 6.

### 2. Pago

6. Consultar valores pendientes:
   - **SRI:** impuesto vehicular.
   - **ANT:** tasas y multas.
   - **Municipio:** tasas y revisión técnica.
   - **Prefectura:** tasa vial y peajes.
7. **¿Existen valores pendientes?**
   - **No:** continuar al paso 11.
   - **Sí:** continuar al paso 8.
8. Generar la orden de pago.
9. Realizar el pago.
10. **¿Pago confirmado?**
    - **No:** volver al paso 9.
    - **Sí:** continuar al paso 11.

### 3. Turno

11. Habilitar la solicitud de turno.
12. Consultar centros y horarios disponibles.
13. Seleccionar centro, fecha y hora.
14. **¿Existe disponibilidad?**
    - **No:** volver al paso 12.
    - **Sí:** continuar al paso 15.
15. Reservar el turno.
16. Generar comprobante y notificación.

### 4. Revisión técnica vehicular

17. Acudir al centro de revisión.
18. Realizar la revisión técnica vehicular.
19. **¿Vehículo aprobado?**
    - **No:** generar el informe de observaciones, corregir las fallas, solicitar una nueva revisión y volver al paso 12.
    - **Sí:** continuar al paso 20.
20. Registrar la aprobación de la RTV.

### 5. Emisión

21. Validar los requisitos de matriculación.
22. **¿Cumple todos los requisitos?**
    - **No:** mostrar los requisitos pendientes y volver al paso 21.
    - **Sí:** continuar al paso 23.
23. Emitir la matrícula y el documento anual.
24. Guardar la información y la bitácora.
25. Enviar la notificación al ciudadano.
26. Descargar el documento.
27. Fin.
