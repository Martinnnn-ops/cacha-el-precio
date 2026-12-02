<div align="center">

<img src="frontend/public/favicon.svg" alt="Logo de Cacha el Precio" width="96">

<h1>Cacha el Precio</h1>

**¿Ese 50% de descuento es de verdad? Cáchalo antes de comprar.**

Comparador de precios de ropa y calzado en Chile. Junta las prendas de varias tiendas, guarda cómo
cambia su precio y te avisa cuando lo que sigues baja o vuelve.

[![Sitio](https://img.shields.io/badge/sitio-cacha--el--precio.com-1e3a2f?style=flat-square&logo=googlechrome&logoColor=f0eae0)](https://www.cacha-el-precio.com)
![Ramo](https://img.shields.io/badge/DSY1107-Cloud_Native_I-f0eae0?style=flat-square&labelColor=1e3a2f)
![Duoc UC](https://img.shields.io/badge/Duoc_UC-2026-1e3a2f?style=flat-square)

<img src="https://skillicons.dev/icons?i=cs,dotnet,py,fastapi,vue,vite,postgres,aws,terraform,docker,cloudflare&perline=11" alt="C#, .NET, Python, FastAPI, Vue, Vite, PostgreSQL, AWS, Terraform, Docker y Cloudflare">

[Cómo funciona](#cómo-funciona) · [Estado](#estado) · [Documentación](#documentación) · [Equipo](#equipo)

</div>

---

Antes del Cyber, el SERNAC ya persiguió a grandes tiendas por inflar el «precio normal»: un
producto anunciado con 65% de descuento en realidad tenía 30%. Quien compra no tiene cómo darse
cuenta, porque solo ve el precio de hoy y el que la tienda dice que tenía antes. **Cacha el Precio**
revisa las ofertas de siete tiendas chilenas, guarda cómo cambia el precio de cada prenda y te deja
comparar contra el precio que **nosotros vimos**, no contra el que dice la tienda.

- **Un catálogo, siete tiendas.** Falabella, Paris, Hites, H&M, La Polar, Marathon y Skechers en un solo lugar,
  con filtros por talla, tipo de prenda y presupuesto.
- **El descuento, con historia.** Cada prenda muestra cómo se movió su precio, para saber si la
  oferta de hoy es de verdad.
- **Tu armario.** Con tu cuenta de Google guardas las prendas que te gustan y armas outfits de la
  cabeza a los pies.
- **Avisos por correo.** Si algo que sigues baja de precio, se agota o vuelve, te llega un correo.
- **No vendemos nada.** Ves dónde está más barato y vas directo a comprar a la tienda.

---

## Cómo funciona

### Arquitectura

Todo entra por el **API Gateway**. La máquina responde **403** a quien llegue sin el encabezado
secreto que solo el borde pone, así que no hay forma de saltárselo.

```mermaid
flowchart TD
    U(["👤 Persona"])
    FE["Sitio Vue<br/>S3 + Cloudflare"]
    AG["API Gateway<br/>JWT · CORS · límite"]
    GW["Gateway / BFF"]
    PS["Product Service"]
    NS["Notification Service"]
    SC["Scraper"]
    PG[("PostgreSQL<br/>un esquema por servicio")]

    U --> FE --> AG --> GW
    GW --> PS
    GW --> NS
    SC -->|"cola SQS"| PS
    PS -->|"tópico SNS"| NS
    PS --> PG
    NS --> PG
    SC --> PG
```

| Pieza | Tecnología | Para qué |
|---|---|---|
| **Sitio** | Vue 3 · Pinia · Vite | catálogo, ficha, armario y panel admin |
| **Borde** | AWS API Gateway | valida el token, aplica CORS y el límite de tráfico |
| **Gateway / BFF** | ASP.NET Core 10 | revalida el token y arma el contrato público |
| **Product Service** | ASP.NET Core 10 · EF Core | catálogo, ofertas por tienda y armario |
| **Notification Service** | ASP.NET Core 10 · MailKit | avisos por correo, sin repetir |
| **Scraper** | Python 3.14 · FastAPI | captura las tiendas y guarda el historial |
| **Identidad** | Amazon Cognito | login con Google y permisos por grupo |

Un solo PostgreSQL aloja a los tres servicios con datos, **cada uno en su esquema**: ninguno lee las
tablas de otro. Por qué está hecho así, en las [decisiones (ADR)](docs/adr/README.md).

<details>
<summary><b>Ver todo el stack</b></summary>

| Área | Tecnologías |
|---|---|
| **Backend** | C# · ASP.NET Core 10 · Entity Framework Core 10 · Npgsql · MailKit · Asp.Versioning · Scalar |
| **Scraper** | Python 3.14 · FastAPI · Uvicorn · httpx · Beautiful Soup · Pydantic · psycopg 3 · boto3 |
| **Frontend** | Vue 3 · Vue Router · Pinia · Vite 8 · Axios |
| **Datos** | PostgreSQL 16 · Amazon S3 |
| **Identidad** | Amazon Cognito · OAuth 2.0 / OIDC · PKCE · JWT · Google |
| **Nube** | AWS API Gateway · EC2 · SQS · SNS · S3 · Cognito |
| **Borde** | Cloudflare (DNS y CDN) · Caddy 2 |
| **Contenedores** | Docker · Docker Compose · imágenes sin root |
| **Infraestructura** | Terraform 1.15 · AWS CLI v2 |
| **Pruebas y calidad** | xUnit · pytest · pruebas de humo · `dotnet format` · Ruff · mypy |

</details>

### Mensajería

Dos flujos independientes. Si un servicio está caído, los mensajes **esperan en la cola**; si uno
no se puede procesar, termina en una **DLQ** con su diagnóstico.

```mermaid
flowchart TD
    SC["Scraper"] -->|"1 · cada oferta capturada"| Q1[["Cola de ofertas"]]
    Q1 --> PS["Product Service"]
    PS -->|"2 · bajó, se agotó o volvió"| T{{"Tópico de cambios"}}
    T --> Q2[["Cola de avisos"]] --> NS["Notification Service"] --> M(["✉️ correo"])
    T --> Q3[["Cola de auditoría"]]
    Q1 -. falla .-> D[("DLQ")]
    Q2 -. falla .-> D
```

| Garantía | Cómo se cumple |
|---|---|
| Nada se pierde si un servicio cae | la cola guarda el mensaje y lo reintenta |
| Un mensaje roto no traba al resto | va a su DLQ con el diagnóstico |
| Nadie recibe el mismo correo dos veces | una llave única por evento y destinatario |

Contratos y errores en [MENSAJERÍA](docs/MENSAJERIA.md).

### Seguridad

El token se valida **dos veces**: en el borde y otra vez en el BFF. El catálogo es público a
propósito; lo personal y lo administrativo, no.

```mermaid
flowchart TD
    R(["Petición"])
    A["1 · API Gateway<br/>¿ruta pública o JWT válido?"]
    B["2 · Caddy<br/>¿viene del borde?"]
    C["3 · BFF<br/>¿tiene el permiso?"]
    E401["401"]
    E403a["403"]
    E403b["403"]
    OK["200"]

    R --> A
    A -->|no| E401
    A -->|sí| B
    B -->|no| E403a
    B -->|sí| C
    C -->|no| E403b
    C -->|sí| OK
```

| Quién | Cómo entra | Qué puede |
|---|---|---|
| Visitante | sin cuenta | ver el catálogo, las fichas y el historial |
| Usuario | Google, con PKCE | guardar prendas y outfits, recibir avisos |
| Admin | Google, grupo `admin` | ver el panel de mensajería |
| Scraper | token de máquina | solo publicar ofertas |

Ningún secreto vive en el repositorio: un hook de pre-commit frena cualquier intento de subir uno.

### Infraestructura

Toda la cuenta de AWS está escrita en **Terraform**. El mismo código sirve para las tres cuentas
del equipo, y montar, prender y apagar es un comando cada uno.

```mermaid
flowchart TD
    DEV(["💻 laptop"]) --> TF["tools/tf.sh"]
    TF --> PLAN["plan<br/>si borra algo, pide confirmación"]
    PLAN --> AWS["Cuenta de AWS<br/>EC2 · Cognito · API Gateway · SQS · SNS"]
    AWS --> DEP["despliegue<br/>servicios + sitio"]
    TF -. "antes de apagar" .-> RES[("respaldo<br/>al laptop")]
```

| Barrera | Qué evita |
|---|---|
| Revisa la cuenta antes de empezar | trabajar con credenciales vencidas o ajenas |
| Pide escribir `BORRAR` antes de destruir | perder usuarios o colas por un error |
| No apaga sin un respaldo que no esté vacío | perder el historial de precios |

Probado desde cero en una cuenta vacía: **81 recursos**, la app desplegada y los datos restaurados
con un comando. Paso a paso en [OPERAR EN AWS](docs/OPERAR-EN-AWS.md).

---

## Estado

Lo que corre hoy, no lo planificado. Revisado el **01-12-2026**; el detalle vive en
[CONTEXTO](docs/CONTEXTO.md).

**Leyenda:** 🟢 funciona · 🟡 funciona con una condición · ⬜ falta

### Lo que ve la gente

| | Pieza | Estado | Más |
|:---:|---|---|---|
| 🟢 | Sitio | `www.cacha-el-precio.com`, publicado por Cloudflare | [CICD](docs/CICD.md) |
| 🟡 | API | `api.cacha-el-precio.com`, **solo en las sesiones de trabajo**: la EC2 del Learner Lab no queda prendida | [OPERAR EN AWS](docs/OPERAR-EN-AWS.md) |
| 🟢 | Login | Google vía Cognito, con correo de bienvenida la primera vez; el panel de admin, por grupo | [ARQUITECTURA §6](docs/ARQUITECTURA.md#6--seguridad-e-identidad) |
| 🟢 | Catálogo | 7 tiendas en vivo, barrido automático cada 3 h en paralelo y enfocado en los modelos que venden varias; 2.533 productos, 66 en 2+ tiendas (30-11) | [scraper](scraper-service/README.md) |
| 🟢 | Ficha | historial real, **precio habitual** y máximo histórico | [ADR-035](docs/adr/035-kinesis-precios-capturados.md) |

### Lo que corre por dentro

| | Pieza | Estado | Más |
|:---:|---|---|---|
| 🟢 | Mensajería | SQS + SNS, dos flujos con DLQ y dos tópicos (cambios de oferta y cuentas); los consumidores descartan repetidos (idempotencia); avisos reales por Gmail | [MENSAJERIA](docs/MENSAJERIA.md) |
| 🟢 | Streaming | Kinesis `cep-precios`: cada precio capturado alimenta el precio habitual; el panel lo muestra en vivo | [ADR-035](docs/adr/035-kinesis-precios-capturados.md) |
| 🟢 | Trazabilidad | un `correlationId` por pedido y por barrido, en los logs JSON y en «Seguir un barrido» del panel | [PLAN-EFT §3](docs/PLAN-EFT.md#3--correlationid-y-logs-en-json) |
| 🟢 | Monitoreo | Prometheus + Grafana + Loki en el perfil `monitoreo`, por túnel SSH; incluye Kinesis y SQS desde CloudWatch | [ADR-036](docs/adr/036-monitoreo-prometheus-grafana-loki.md) |

### La operación

| | Pieza | Estado | Más |
|:---:|---|---|---|
| 🟢 | Infraestructura | toda la cuenta en Terraform (`tools/tf.sh subir` / `apagar`), probada en una cuenta vacía; EC2 `t3.medium` | [Terraform](infra/terraform/README.md) |
| 🟢 | CI/CD | GitHub Actions: pruebas en cada PR y despliegue automático **solo desde `main`**, con *rollback* | [ADR-034](docs/adr/034-cicd-con-github-actions.md) |
| 🟢 | Respaldos | cada hora a S3, y al laptop antes de cada apagado | [OPERAR EN AWS §6](docs/OPERAR-EN-AWS.md#6--apagar-sin-perder-datos-tfsh-apagar) |
| ⬜ | Red privada | la EC2 usa la red por defecto; la protege el encabezado del borde | [ADR-015](docs/adr/015-red-privada-con-vpc-link.md) |

---

## Documentación

Todo está en [`docs/`](docs/), y cada documento parte con un resumen de diez segundos. **Empieza
por [CONTEXTO](docs/CONTEXTO.md)**: cómo está todo hoy y qué leer para cada cosa.

| Para… | Documento |
|---|---|
| La idea, el alcance y las reglas del producto | [EL PROYECTO](docs/EL-PROYECTO.md) |
| Cómo está construido y por qué | [ARQUITECTURA](docs/ARQUITECTURA.md) · [ADR](docs/adr/README.md) |
| Las colas, los eventos y el panel | [MENSAJERÍA](docs/MENSAJERIA.md) |
| Montar, prender, apagar y cambiar de cuenta | [OPERAR EN AWS](docs/OPERAR-EN-AWS.md) |
| Programar en local y antes de un PR | [DESARROLLO](docs/DESARROLLO.md) |
| Lo que falta y las tareas | [PLAN EFT](docs/PLAN-EFT.md) · [TAREAS](docs/TAREAS.md) |
| Cada servicio por dentro | [Gateway](gateway/README.md) · [Product](product-service/README.md) · [Notification](notification-service/README.md) · [Scraper](scraper-service/README.md) · [Frontend](frontend/README.md) |

<details>
<summary><b>Más documentos</b></summary>

| Para… | Documento |
|---|---|
| Qué evalúa cada entrega del ramo | [EVALUACIONES](docs/EVALUACIONES.md) |
| Qué se hizo cada día | [BITÁCORA](docs/BITACORA.md) |
| Cómo cambió el proyecto desde agosto | [HISTORIA](docs/HISTORIA.md) |
| Cómo está escrita la infraestructura | [Terraform](infra/terraform/README.md) |

</details>

---

## Equipo

<table align="center">
  <tr>
    <td align="center"><a href="https://github.com/MartinMDevv"><img src="https://github.com/MartinMDevv.png" width="80" alt=""><br><b>Martin Mora</b></a></td>
    <td align="center"><a href="https://github.com/OrionTheProgrammer"><img src="https://github.com/OrionTheProgrammer.png" width="80" alt=""><br><b>Leandro Pedraza</b><br>«Orion»</a></td>
    <td align="center"><a href="https://github.com/Panditax727"><img src="https://github.com/Panditax727.png" width="80" alt=""><br><b>Juan Pizarro</b><br>«Panditax»</a></td>
  </tr>
</table>

Cada cambio nace en su rama, pasa por un PR hacia `development` y recién después llega a `main`.
**Nadie mergea su propio PR**, y cada decisión técnica queda en un ADR, con sus consecuencias,
incluidas las malas.

---

<div align="center">

Hecho en Chile 🇨🇱 por tres estudiantes de **Duoc UC** · 2026

</div>
