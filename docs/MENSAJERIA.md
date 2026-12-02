# Mensajería: el contrato de las colas

> **Qué es.** Cómo se comunican los servicios por colas y tópicos: los flujos, los sobres, los
> errores, el panel y el correo. Es el **contrato**: si algo de aquí cambia, se avisa al equipo
> antes de tocar el código. El porqué está en el [ADR-029](adr/029-mensajeria-sqs-sns.md).
> **Para quién.** Quien toque un productor, un consumidor o el panel.
> **Última revisión:** 01-12-2026 (tópico `cep-cuentas`, bienvenida, Kinesis en el panel y dónde está el exchange).

> 📍 **En 10 segundos:** **flujo 1**, el scraper publica cada `oferta.capturada` por
> `POST /ingesta` → SQS `cep-ofertas-crudas` → product-service. **Flujo 2**, product-service
> publica `precio.bajo`, `oferta.agotada` y `oferta.repuesta` en SNS `cep-cambios-oferta`, que
> reparte a `cep-notificaciones` (con filtro, para los correos) y a `cep-auditoria-precios` (todo).
> Un segundo tópico, `cep-cuentas`, lleva la **bienvenida** (`cuenta.creada`) a la misma cola de
> correos. **El «exchange» es el tópico SNS**: ver [¿Dónde está el exchange?](#dónde-está-el-exchange).
> Lo que falla va a una DLQ con su diagnóstico. Desde el 17-11 la topología la crea **solo
> Terraform** y el panel **solo mira** (ver [Administración](#administración-t11)).

- **Topología** (colas, tópicos, reglas): [`infra/mensajeria/topologia.json`](../infra/mensajeria/topologia.json). Es el único lugar donde se declaran.
- **Crear todo en tu cuenta:** `./tools/tf.sh subir <tu-nombre>`. Terraform
  ([`infra/terraform/cuenta/mensajeria.tf`](../infra/terraform/cuenta/mensajeria.tf)) lee
  `topologia.json` y crea las colas, las DLQ, el tópico, las políticas y las suscripciones. Para
  cambiar algo: editar `topologia.json` y volver a correr `subir`; el plan muestra la diferencia
  antes de aplicarla. Hasta el 17-11 esto lo hacía `tools/crear-mensajeria.py`, ya retirado.
- **Sondeo de Academy:** ¿el API Gateway puede escribir en SQS con LabRole? Lo respondió el 14-10 un
  script que se retiró el 18-11; hoy ese sondeo lo hace `infra/terraform/sondeo/`.
  ✅ Respondió que sí el 14-10-2026: **opción A**.
- **La puerta `POST /ingesta`** la crea Terraform en `infra/terraform/cuenta/api.tf` (integración
  `SQS-SendMessage` con `LabRole`, scope `ingesta`), en el mismo `apply` que las colas. El cuerpo
  del POST llega tal cual a la cola: es el sobre de abajo.

## Los dos flujos

Son independientes. El flujo 1 no necesita que exista notification-service; el flujo 2 empieza
donde termina el 1.

```mermaid
flowchart LR
    subgraph F1["Flujo 1 · Ingesta (SQS)"]
        S["scraper-service"] -->|"POST /ingesta<br/>token scope ingesta"| AG["API Gateway"]
        AG --> Q1[("cep-ofertas-crudas")]
        Q1 --> PS["product-service<br/>ConsumidorOfertas"]
        Q1 -.->|"5 fallos o<br/>error definitivo"| D1[("cep-ofertas-crudas-dlq")]
    end
    subgraph F2["Flujo 2 · Notificaciones (SNS fan-out)"]
        PS -->|"precio.bajo · oferta.agotada<br/>oferta.repuesta"| T{{"SNS cep-cambios-oferta"}}
        T -->|"filtro: baja ≥ 10%<br/>o agotada o repuesta"| Q2[("cep-notificaciones")]
        T -->|"sin filtro"| Q3[("cep-auditoria-precios")]
        Q2 --> NS["notification-service"]
        NS -->|"SMTP"| G["Gmail"]
        Q2 -.-> D2[("cep-notificaciones-dlq")]
        GW["gateway<br/>POST /cuenta/bienvenida"] -->|"cuenta.creada"| T2{{"SNS cep-cuentas"}}
        T2 -->|"filtro: type = cuenta.creada"| Q2
    end
```

| Recurso | Tipo | Produce | Consume | Notas |
|---|---|---|---|---|
| `cep-ofertas-crudas` | cola | scraper (vía API Gateway) | product-service | visibilidad 60 s, DLQ tras 5 |
| `cep-ofertas-crudas-dlq` | DLQ | SQS | — | retención 14 días, redrive manual |
| `cep-cambios-oferta` | tópico SNS | product-service | 2 suscripciones | fan-out; el tipo de cambio va en el atributo `type` |
| `cep-cuentas` | tópico SNS | gateway | 1 suscripción | la bienvenida (`cuenta.creada`); el `eventId` sale del `sub`, así que llega una vez por persona |
| `cep-notificaciones` | cola | SNS `cep-cambios-oferta` (filtro: baja ≥ 10%, agotada o repuesta) y SNS `cep-cuentas` (`cuenta.creada`) | notification-service | DLQ tras 5 |
| `cep-notificaciones-dlq` | DLQ | SQS | — | retención 14 días |
| `cep-auditoria-precios` | cola | SNS (sin filtro) | el equipo, desde el panel (`GET /api/admin/mensajeria/colas/cep-auditoria-precios/mensajes`) | recibe todo: sirve para pillar precios sospechosos del scraper y para demostrar la regla de distribución |

### ¿Dónde está el exchange?

Se preguntó en la evaluación anterior. **SQS no tiene exchange**: una cola de SQS es solo una cola.
En AWS, lo que en RabbitMQ hace un exchange lo hace **SNS**:

| RabbitMQ | Aquí (AWS) | Dónde se declara |
|---|---|---|
| exchange | **tópico SNS** `cep-cambios-oferta` (y `cep-cuentas`) | `infra/mensajeria/topologia.json` → `topics` |
| binding | **suscripción** del tópico a una cola | `topologia.json` → `subscriptions` |
| routing key / headers | **filter policy** de la suscripción, sobre los **atributos** del mensaje (`type`, `discountPct`) | `topologia.json` → `filterPolicy` |
| cola | cola **SQS** | `topologia.json` → `queues` |

Es un reparto *fanout* con filtro, lo más parecido a un exchange **headers** de RabbitMQ: SNS copia
cada mensaje a todas las colas suscritas cuya regla lo acepta, y filtra por atributos, no por el
cuerpo. Quien publica (product-service, el gateway) no sabe qué colas escuchan. Terraform lo crea
desde `topologia.json` (`infra/terraform/cuenta/mensajeria.tf`), y el panel lo muestra en el flujo 2.

## Sobre común

Todo mensaje va dentro del mismo sobre. Los campos van en inglés, igual que `ProductRequest`.

| Campo | Tipo | Qué es |
|---|---|---|
| `eventId` | string (UUID) | Identificador único del evento. Lo genera el productor. Va en todos los logs |
| `type` | string | `oferta.capturada`, `precio.bajo`, `oferta.agotada` u `oferta.repuesta` |
| `version` | int | Versión del contrato de ese `type`. Hoy `1` |
| `source` | string | Servicio que lo produjo |
| `occurredAt` | string (ISO 8601, UTC) | Cuándo ocurrió |
| `data` | objeto | El contenido, según el `type` |
| `correlationId` | string, **opcional** | El número de seguimiento del barrido o pedido que lo originó (`barrido-paris-20261128T002117Z`, `web-3f2a…`). Cada servicio lo pone en sus logs y lo copia a los eventos que produce. Un sobre sin él sigue siendo válido. Ver [PLAN-EFT §3](PLAN-EFT.md#3--correlationid-y-logs-en-json) |

Un consumidor que recibe un `type` o una `version` que no conoce lo trata como **error
definitivo** (ver abajo).

## `oferta.capturada` · v1

Produce: scraper-service. Consume: product-service.

`data` es **exactamente el `ProductRequest`** que ya recibe `POST /api/products`
(`product-service/Models/DTOs/ProductRequest.cs`). El consumidor llama a `UpsertProductAsync`
sin cambios.

```json
{
  "eventId": "3b0f8d4e-6a51-4f7e-9b2a-1c9e0a7d2f11",
  "type": "oferta.capturada",
  "version": 1,
  "source": "scraper-service",
  "occurredAt": "2026-10-14T18:00:00Z",
  "data": {
    "canonicalKey": null,
    "externalId": "SKU-12345",
    "store": "tienda-ejemplo",
    "name": "Polera básica negra",
    "brand": "Marca",
    "category": "poleras",
    "bodyArea": "torso",
    "gender": "unisex",
    "layer": "base",
    "price": 14990,
    "sizes": ["S", "M", "L"],
    "description": null,
    "url": "https://tienda-ejemplo.cl/polera-basica-negra",
    "image": "https://tienda-ejemplo.cl/img/polera.jpg",
    "active": true
  }
}
```

## Cambios de oferta (tópico `cep-cambios-oferta`)

Los tres los produce product-service en `UpsertProductAsync`, **solo cuando la oferta ya existía**,
comparando lo guardado con lo que llega, antes de `ApplyOffer`. Si en un mismo upsert baja el precio
y cambia la disponibilidad, se publican los dos eventos. Los consume notification-service (según el
filtro) y la cola de auditoría (todos). La publicación va **después** de guardar y es best-effort
(cómo y por qué, en [ADR-031](adr/031-publicacion-cambios-oferta.md)).

| Evento | Cuándo | `data` |
|---|---|---|
| `precio.bajo` | precio nuevo **menor** que el guardado | ver abajo |
| `oferta.agotada` | `active` pasa de `true` a `false` | los campos comunes + `lastPrice` |
| `oferta.repuesta` | `active` pasa de `false` a `true` | los campos comunes + `price` |

Campos comunes de `data`: `productId`, `slug`, `name`, `image`, `store`, `url`.

> El scraper ya manda `active = producto.available` (`product_service_sync.py`). Hoy el agotado se
> detecta cuando **la tienda** marca la prenda como no disponible. Que una prenda *desaparezca* del
> listado (la «ausencia» de la bitácora) no llega a product-service y queda fuera de este alcance.

### `precio.bajo` · v1

```json
{
  "eventId": "9a7e2c1b-0d4f-4b8a-a3e6-5f2d1c0b9e88",
  "type": "precio.bajo",
  "version": 1,
  "source": "product-service",
  "occurredAt": "2026-10-14T18:00:03Z",
  "data": {
    "productId": 123,
    "slug": "polera-basica-negra",
    "name": "Polera básica negra",
    "image": "https://tienda-ejemplo.cl/img/polera.jpg",
    "store": "tienda-ejemplo",
    "url": "https://tienda-ejemplo.cl/polera-basica-negra",
    "previousPrice": 19990,
    "newPrice": 14990,
    "discountPct": 25
  }
}
```

### `oferta.agotada` · v1

```json
{
  "eventId": "…", "type": "oferta.agotada", "version": 1,
  "source": "product-service", "occurredAt": "…",
  "data": {
    "productId": 123, "slug": "polera-basica-negra", "name": "Polera básica negra",
    "image": "…", "store": "tienda-ejemplo", "url": "…",
    "lastPrice": 14990
  }
}
```

`oferta.repuesta` es igual, con `price` en vez de `lastPrice`.

### Atributos del mensaje SNS

Obligatorios: **el filtro solo lee atributos, no el cuerpo**.

| Atributo | Tipo SNS | Cuándo | Valor |
|---|---|---|---|
| `type` | String | siempre | el mismo `type` del sobre |
| `discountPct` | Number | solo en `precio.bajo` | el mismo de `data.discountPct`, entero |

Filtro de `cep-notificaciones` (en `topologia.json`): `precio.bajo` **con** `discountPct ≥ 10`,
**o** cualquier `oferta.agotada` u `oferta.repuesta`. Agregar un tipo nuevo es sumarlo a esa lista.

### Bienvenida (tópico `cep-cuentas`) · `cuenta.creada` v1

El front llama `POST /cuenta/bienvenida` (con token) al volver de Google. El gateway publica en
`cep-cuentas` un sobre con `type = cuenta.creada`, `source = gateway` y `data = { sub }`, con el
atributo `type`. La suscripción (filtro `type = cuenta.creada`) lo deja en `cep-notificaciones`, y
notification-service le manda el correo de bienvenida **solo a esa persona**, sin preguntar por
seguidores, y **solo si la cuenta se acaba de crear** (Cognito `UserCreateDate`, menos de 15 min
antes del evento): a quien ya tenía cuenta no se le manda. El `eventId` es fijo para cada `sub` (SHA-256), así que la idempotencia de siempre
(`YaEnviado(eventId, sub)`) hace que llegue **una sola vez** aunque entre muchas veces. Sin `sub`
va a la DLQ como error definitivo. Decisión en [ADR-038](adr/038-bienvenida-por-topico-cuentas.md).

`discountPct = round((previousPrice - newPrice) * 100 / previousPrice)`.

## Confirmación, reintentos y errores

Regla general: **el mensaje se borra (`DeleteMessage`, el ACK) solo después de terminar el
trabajo**. Nunca antes.

| Situación | Tipo | Qué hace el consumidor | Qué pasa con el mensaje |
|---|---|---|---|
| Se procesó bien | éxito | `DeleteMessage` | sale de la cola |
| Base de datos caída, timeout, Gmail no responde | **recuperable** | no lo borra, registra el error | reaparece a los 60 s; en el último intento lo aparta el consumidor con diagnóstico `recuperable-agotado` (product-service y notification-service) |
| JSON roto, `type`/`version` desconocido, falla de validación, correo de destino inválido | **definitivo** | lo envía a la DLQ **con atributos de diagnóstico** y lo borra de la cola original | queda en la DLQ sin gastar 5 reintentos |

Atributos de diagnóstico que se agregan al mandar a la DLQ (además del cuerpo original intacto):

| Atributo | Ejemplo |
|---|---|
| `error-type` | `definitivo` |
| `error-reason` | `validacion: price debe ser > 0` |
| `error-exception` | `ArgumentException` |
| `failed-by` | `product-service` |
| `failed-at` | `2026-10-14T18:00:05Z` |
| `original-message-id` | el `MessageId` de SQS |

Todos los logs de los consumidores incluyen `eventId`, `MessageId` y `ApproximateReceiveCount`.

### Duplicados

SQS Standard entrega **al menos una vez**: el mismo mensaje puede llegar dos veces.

- **product-service** ya es idempotente: `UpsertProductAsync` + índices `UNIQUE` en
  `(Store, ExternalId)` y `CanonicalKey`. Repetir no cambia nada.
- **notification-service** no lo es por naturaleza (un correo mandado no se «des-manda»).
  Antes de enviar revisa la tabla `notificaciones_enviadas` con la clave
  `(seguimiento, eventId)`: un duplicado de SQS trae el mismo `eventId`. Si ya está, borra el
  mensaje sin reenviar.

## Productor de ofertas (scraper, flujo 1)

Con `MODO_PUBLICACION=cola`, el scraper deja cada prenda en `POST /ingesta` en vez de mandarla a
`POST /api/products` (`http`, por defecto en local). El barrido no cambia: `ProductServiceSync`
recibe un cliente con `sincronizar_producto()` y no sabe cuál le tocó; `main.construir_sync` elige
`IngestaColaClient` o `ProductServiceClient`.

- **Token:** `client_credentials` del client del scraper con el scope `ingesta`; se reutiliza hasta
  60 s antes de vencer. Ante un 401 pide uno nuevo **una vez** y reintenta.
- **Sobre:** `oferta.capturada` v1 con un `eventId` nuevo por prenda; `data` es el mismo payload
  del modo `http`.
- **Errores:** 200 = encolada. Otro 4xx falla solo esa prenda y el barrido sigue. 5xx o timeout se
  reintenta hasta 3 veces con espera creciente.
- **Si falta configuración** en modo cola (`API_GATEWAY_URL_INGESTA`, `COGNITO_DOMINIO`,
  `COGNITO_SCRAPER_CLIENT_ID/SECRET/SCOPE`), el scraper no arranca y dice cuál falta.

`tools/desplegar.sh` deja el servidor en modo cola cuando tiene `api-gateway.env`. Pruebas en
`scraper-service/tests/unit/infrastructure/test_ingesta_cola_client.py`.

## Consumidor de ofertas (product-service, flujo 1)

`ConsumidorOfertas` (un `BackgroundService`) lee `cep-ofertas-crudas` con long polling de 20 s, de a
10 mensajes. Por cada uno abre un scope nuevo y le pasa el cuerpo a `ProcesadorOfertaCapturada`,
que valida el sobre (`type=oferta.capturada`, `version=1`) y guarda `data` con
`UpsertProductAsync`, **sin modificar ese método**: es el mismo camino que `POST /api/products`.

| Salida | Cuándo | Qué hace |
|---|---|---|
| ok | se guardó | `DeleteMessage` |
| dlq | JSON roto, `type`/`version` desconocido, `data` que no es una oferta, precio ≤ 0, campo obligatorio vacío, prenda infantil | a `cep-ofertas-crudas-dlq` con los 6 atributos de diagnóstico, y se borra |
| reintento | base caída, timeout (incluido `TaskCanceledException`) | no se borra, se registra un warning y SQS lo reintenta |
| dlq-agotado | el mismo error recuperable en el **último** intento (`maxReceiveCount` de la cola, leído de su `RedrivePolicy`) | lo aparta el consumidor en la DLQ con `error-type=recuperable-agotado` y la razón del último error |

Cada log lleva `eventId`, `MessageId`, el intento y el resultado. Sin `SQS_OFERTAS_CRUDAS_URL` el
consumidor no arranca (registra «desactivado») y la API HTTP sigue igual. El negocio habla con
`IColaMensajes`, igual que notification-service. Probado en
`tests/product-service.Tests/ConsumidorOfertasTests.cs`.

## Administración (T11)

Panel para consultar la mensajería y operar sobre sus mensajes, en el gateway bajo
`/api/admin/mensajeria`. Exige el grupo `admin` de Cognito (403 sin él).

> ⚠️ **Cambió el 17-11-2026: el panel ya no crea, cambia ni borra infraestructura.** Se quitaron
> `POST`/`DELETE` de colas y tópicos, `POST`/`PUT`/`DELETE` de suscripciones y
> `POST /topologia/aplicar` (ahora responden 404/405). **Por qué:** con la mensajería en Terraform,
> una cola creada desde el panel choca por el nombre en el próximo `apply`, y una borrada desde el
> panel Terraform la vuelve a crear. Dos dueños de lo mismo terminan diciendo cosas distintas. El
> panel conserva lo que opera sobre **mensajes**, no sobre recursos: mirar, revisar una DLQ,
> devolverla a su cola y simular avisos. Detalle y costo en el
> [ADR-032](adr/032-administracion-de-mensajeria.md#actualización-del-17-11-2026-el-panel-solo-mira). Decisión en [ADR-032](adr/032-administracion-de-mensajeria.md);
demo con casos válidos e inválidos en [`gateway/Mensajeria.http`](../gateway/Mensajeria.http).

| Método y ruta | Qué hace |
|---|---|
| `GET /colas` · `GET /colas/{nombre}` | Mensajes visibles, en proceso y demorados, DLQ y `maxIntentos`, de qué colas es DLQ |
| `GET /colas/{nombre}/mensajes` | Lo que hay en una DLQ (con su diagnóstico) o en `cep-auditoria-precios`, **sin borrarlo**. Solo colas sin DLQ propia: para SQS mirar es una recepción y suma intentos (409) |
| `POST /colas/{dlq}/redrive` | Devolver los mensajes de la DLQ a su cola (`?destino=` si la usan varias). `mensajesMovidos` no confía solo en el contador aproximado de SQS: si al terminar no queda ninguno de los que había, informa cuántos había antes |
| `GET /topicos` | Tópicos con sus suscripciones y filtros |
| `GET /suscripciones` | Reglas de distribución |
| `GET /topologia` | `topologia.json` contra lo que existe (falta, distinta, extra). Si algo no coincide, se arregla con `tf.sh subir`, no desde aquí |
| `GET /correos` · `GET /correos/{id}` | La bandeja: los correos que generó notification-service, el destinatario enmascarado (`a•••@gmail.com`). Proxy de solo lectura a sus rutas internas; `502` si no responde. Ver [Bandeja de correos](#bandeja-de-correos) |
| `GET /correos/ejemplo/{tipo}` | El correo de un tipo armado con una prenda inventada, sin enviarlo |
| `GET /kinesis` | El flujo 3: estado del stream `cep-precios` según AWS, el checkpoint del lector, registros procesados (1 h y 24 h), precios que **cambiaron entre una lectura y la siguiente** (últimas 72 h) y precios **fuera de su rango habitual**. Proxy a `/internal/kinesis` de product-service |
| `POST /simular-aviso` | `{ productId, tipo, descuento? }` → `202`. Publica en `cep-cambios-oferta` un cambio inventado con los datos reales del producto, con el mismo sobre y atributos que product-service y `source = "panel-admin"`. Recorre el flujo 2 de verdad; **no cambia precios del catálogo**. `400` por campo, `404` si el producto no existe |

Errores: `400 { estado, error, mensaje, errores: [{ campo, error }] }` cuando la forma está mal
(por ejemplo, un `productId` o un `tipo` inválido en `simular-aviso`), `404` si la cola o el producto
no existen y `409` cuando la operación no aplica (mirar los mensajes de una cola que tiene DLQ
propia). Un permiso que el LabRole niega sale como `502`. Las rutas de escritura que se quitaron
responden `404`/`405`, y `tools/probar-mensajeria.py` lo comprueba.

⚠️ Los métodos de crear y borrar de `ServicioAdministracion` y sus validaciones
(`ValidadorSolicitudes`) siguen en el código y en `tests/gateway.Tests`, aunque ya ninguna ruta los
llama. `AplicarTopologiaAsync` también sigue: es lo que siembra el modo memoria. Anotado como deuda
en [CONTEXTO](CONTEXTO.md#deuda-abierta).

`MENSAJERIA_MODO=memoria` simula todo sin AWS (por defecto si no se configura); en la EC2 va `aws`.

**Pantalla (T12):** `/admin/mensajeria` en el frontend (`frontend/src/modules/admin/`), enlazada en el menú
de la cuenta solo para el grupo `admin`. Desde el 02-12 son **tres pestañas, una por flujo**: arriba
tres tarjetas con el estado de cada uno (Ingesta: en cola y en DLQ; Avisos: tópicos, por enviar y en DLQ;
Kinesis: lecturas en 24 h y en DLQ) y un punto rojo si su DLQ tiene mensajes. La pestaña queda en la URL
(`#ingesta`, `#avisos`, `#kinesis`).

Cada pestaña abre con el **mapa del flujo** (`MapaFlujo.vue`): cajas para servicios, colas, tópicos y el
stream, con su número en vivo y la DLQ como insignia, y flechas con la regla escrita encima. Debajo va
solo lo que sirve para operarlo:

1. **Ingesta:** el **último barrido de cada tienda** (ofertas guardadas, precios a Kinesis, cambios
   publicados, cuánto duró) y **«Ver logs ↗»**, que abre Grafana con ese `correlationId` ya buscado en
   Loki y el rango de tiempo del barrido: los logs de todos los servicios, en orden.
2. **Avisos:** el mapa es el **exchange**: los dos tópicos SNS reparten a sus colas y cada flecha lleva
   la *filter policy* de su suscripción, leída de AWS. **«Probar el exchange»** (bajó 30%, bajó 5%, se
   agotó) ilumina el recorrido en el mapa: verde por donde pasó, ✗ roja en la regla que lo frenó y, cuando
   aparece el correo, hasta Gmail. Debajo, los **correos enviados** con su vista previa.
3. **Kinesis:** el mapa con el stream, el lector (y su marcador), el historial y el precio habitual;
   enlaces a Grafana para el **atraso del lector** (`GetRecords.IteratorAgeMilliseconds`) y los precios
   que entran; debajo, los **precios que cambiaron** (un salto de 100% o más se marca «revisar»: suele ser
   un error de lectura del scraper) y los que están **fuera de lo habitual**, con enlace a la ficha.

Una DLQ con mensajes aparece bajo el mapa con los motivos agrupados y su conteo; el redrive solo se ofrece
si alguno es pasajero, y un enlace a la DLQ en Grafana. Cada pestaña abre con una línea de cómo usarla; la
explicación de los flujos va en la presentación y en este documento, no en el panel.

Los enlaces a Grafana (`frontend/src/modules/admin/data/grafana.js`) apuntan a `http://localhost:3000`:
Grafana solo escucha en la EC2 y se entra por túnel SSH (ver `docs/OPERAR-EN-AWS.md`). `VITE_GRAFANA_URL`
cambia esa dirección si el túnel usa otro puerto.

Hasta el 17-11 había una sección **Administrar** para crear colas, tópicos y reglas y borrarlas
escribiendo el nombre. Se quitó junto con las rutas de escritura.

Las colas se refrescan cada 10 s. El grupo se lee del access token solo para decidir qué mostrar: el
gateway responde 403 igual.

## Correo (notification-service)

Interfaz `IEnviadorCorreo` con dos implementaciones, elegidas por configuración:

| Implementación | Cuándo | Qué hace |
|---|---|---|
| `EnviadorCorreoSmtp` | servidor | Gmail por SMTP con MailKit: `smtp.gmail.com:587`, STARTTLS, contraseña de aplicación |
| `EnviadorCorreoLog` | local y pruebas | escribe el correo en el log, no envía nada |

### Bandeja de correos

Cada correo que genera el servicio, en cualquiera de los dos modos, se guarda también en
`notification.correos_generados` (migración `BandejaCorreos`): destinatario, asunto, HTML, texto,
tipo, `event_id`, modo (`log`/`smtp`) y fecha. Se quedan **los últimos 50**. Sirve para mostrar en el
panel el correo tal como le llega a la persona cuando el servicio corre en modo `log`, que es lo
normal en el Learner Lab. Si guardar la copia falla, el aviso igual queda enviado y el mensaje se
borra de la cola: la bandeja es un extra, no parte de la entrega.

Rutas internas (puerto 8082, solo en la red del compose; desde afuera se llega por el gateway con el
grupo `admin`): `GET /internal/correos?limite=`, `GET /internal/correos/{id}` y
`GET /internal/correos/ejemplo/{tipo}`.

El HTML del correo va con tablas y estilos en línea, porque Gmail y Outlook ignoran las hojas de estilo,
y usa los colores de la marca: franja y etiqueta según el tipo, foto, precio anterior tachado y botón
a la tienda.

⚠️ La contraseña de aplicación va **solo** en el `.env` del servidor. En el repo queda
`.env.example` con el valor vacío.

Para comprobar desde la EC2 que el puerto 587 sale (AWS bloquea el 25, no el 587):

```bash
timeout 5 bash -c '</dev/tcp/smtp.gmail.com/587' && echo "587 abierto" || echo "587 bloqueado"
```

## Variables de entorno

`tools/tf.sh` escribe `mensajeria.env` (no va al repo) a partir de las salidas de Terraform, con:

```
MENSAJERIA_REGION=us-east-1
SQS_OFERTAS_CRUDAS_URL=...
SQS_NOTIFICACIONES_URL=...
SQS_AUDITORIA_PRECIOS_URL=...
SQS_OFERTAS_CRUDAS_DLQ_URL=...
SQS_NOTIFICACIONES_DLQ_URL=...
SNS_CAMBIOS_OFERTA_ARN=...
```

Si la URL de una cola viene vacía, su consumidor **no arranca** y el servicio sigue funcionando
como antes. Así se puede programar en local sin cuenta de AWS.
