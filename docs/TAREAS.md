# Tareas

> **Qué es.** La bolsa de tareas pendientes hasta la EFT y las reglas para trabajar sin pisarse.
> **Para quién.** Los tres. El porqué de cada tarea está en [PLAN-EFT](PLAN-EFT.md).
> **Última revisión:** 30-11-2026. La historia del EP1 quedó en
> [HISTORIA](HISTORIA.md).

> 📍 **En 10 segundos:** **no hay dueños.** El que puede, toma una tarea 🟢, la pasa a 🟡 y la sube
> de inmediato para que nadie la duplique. Una rama por tarea, PR a `development`, y que lo revise
> otro. Entrega de la EFT: **miércoles 2-dic-2026 a las 17:00**.

**Leyenda:** 🟢 libre · 🟡 en curso · ✅ hecho · 🔴 espera otra tarea · ⏸️ después de la EFT

---

## Cómo funciona

1. **Tomas una tarea:** la pasas de 🟢 a 🟡 en esta tabla y la subes de inmediato. Eso es lo único
   que evita que dos personas hagan lo mismo.
2. **Miras la columna *Toca* antes de empezar.** Si otra tarea 🟡 toca los mismos archivos, hablas
   primero con quien la tiene.
3. **Trabajas en tu rama** (`feature/loquesea`), nunca directo en `development`.
4. **Al terminar:** ✅ aquí y dos líneas en la [bitácora](BITACORA.md).

**Lo que se atrasa no se borra:** se le pone fecha nueva o se decide que no se hace (⏸️).

---

## Camino a la EFT · 17-nov → 2-dic

### Base

| | Tarea | Toca | Límite |
|---|---|---|---|
| ✅ | ~~Terraform fases 0 a 7~~: toda la cuenta, `tools/tf.sh`, el DNS y la prueba en una cuenta vacía ([ADR-033](adr/033-terraform-para-la-infraestructura.md)) | `infra/terraform/`, `tools/` | 17-nov |
| ✅ | ~~El panel de mensajería solo mira~~ ([ADR-032](adr/032-administracion-de-mensajeria.md)) | `gateway/Mensajeria/`, `frontend/src/modules/admin/` | 17-nov |
| ✅ | ~~Docs ordenados y al día con Terraform~~: 10 documentos con el mismo estilo, README de servicios y `tests/` | `docs/`, los README | 18-nov |
| ✅ | ~~**Revisar y mergear el PR de `feature/terraform`**~~ — PR #52, 18-nov | — | 20-nov |
| ✅ | ~~Sincronizar el frontend con el repo de Panditax (allá sigue «Administrar»)~~ — hecho: `www` sale de `development` y el 02-12 ya muestra el panel nuevo | `frontend/` (subtree, [DESARROLLO](DESARROLLO.md#el-frontend-y-el-repo-de-panditax)) | antes de desplegar `www` |
| 🟢 | Quitar o justificar el código de crear/borrar que quedó sin rutas en el gateway | `gateway/Mensajeria/`, `tests/gateway.Tests/` | 2-dic |
| 🟢 | `respaldar.sh` también vuelca el esquema `notification` | `tools/respaldar.sh` | 2-dic |

### Protección y trazabilidad

| | Tarea | Toca | Límite |
|---|---|---|---|
| ✅ | ~~**CI** con GitHub Actions: compilar y probar cada PR~~ — PR #55, 23-nov | `.github/workflows/` | 22-nov |
| ✅ | ~~**CD**: imágenes en GHCR y despliegue **solo desde `main`**~~ — PR #55. ✅ Primer despliegue real el 02-12 (`c8c5e87`, con el PR #82) | `.github/workflows/`, `docker-compose.yml`, `tools/desplegar.sh` | 25-nov |
| ✅ | ~~**correlationId** en los pedidos y los eventos, y **logs JSON** en todos los servicios~~ — 28-nov, `feature/trazabilidad` | `Program.cs` de cada servicio, scraper | 25-nov |
| ✅ | ~~**Lector de `cep-auditoria-precios`**: guarda todos los cambios y marca los sospechosos~~ — 28-nov, con DLQ y la pantalla «Seguir un barrido» | `product-service/`, `infra/mensajeria/topologia.json` | 27-nov |

### Kinesis

| | Tarea | Toca | Límite |
|---|---|---|---|
| ✅ | ~~Probar permisos del Academy~~ — 27-nov: crear stream, `put-record`, `get-records`, alarma y borrar pasan; el `LabRole` de la EC2 tiene `kinesis:*` de lectura/escritura y `sqs:SendMessage` (simulado). `terraform plan` limpio: solo agrega | — | 20-nov |
| ✅ | ~~**Kinesis con los precios capturados**: stream, envío desde el scraper y lector del precio habitual~~ — PR #56 y #60, desplegado 27-nov | `infra/terraform/cuenta/`, `scraper-service/`, `product-service/` | 28-nov |
| ✅ | ~~DLQ del lector de Kinesis (`cep-precios-dlq`)~~ — PR #56, 27-nov | `infra/mensajeria/`, `product-service/` | 28-nov |

> La prueba de permisos del Academy (6a) pasó el 27-nov: lo que queda es desplegar.

### Historial, ficha y monitoreo

| | Tarea | Toca | Límite |
|---|---|---|---|
| ✅ | ~~Limpiar el catálogo con `tools/limpiar-catalogo.py`~~ — 28-nov: la auditoría contra la EC2 dio **0 prendas** para borrar; no se aplicó nada | datos, con AWS prendido | 24-nov |
| ✅ | ~~Barrido automático cada 3 h en la EC2~~ — PR #62; desde el 30-11 son 7 tiendas en paralelo (~21 min) | `tools/desplegar.sh` (timer) | 24-nov |
| 🟢 | Guardar 3 precios (normal, internet, tarjeta) para que aparezca el tachado | `scraper-service/`, `product-service/` | 26-nov |
| 🟡 | Ficha pulida: ✅ precio habitual e historial real (PR #63); **falta** repasar lo visual roto tras los merges y revisar `USAR_MOCK` en `www` | `frontend/` | 28-nov |
| ✅ | ~~**Prometheus + Grafana + Loki** (perfil `monitoreo`)~~ — PR #65 y #66, desplegado en la EC2 `t3.medium` el 28-nov; CloudWatch funciona con el `LabRole` ([ADR-036](adr/036-monitoreo-prometheus-grafana-loki.md)) | `docker-compose.yml`, `infra/monitoreo/` | 29-nov |
| ✅ | ~~**Que se compare entre tiendas:** Marathon y Skechers, barrido enfocado en modelos ancla y en paralelo, clave más fina y reagrupar~~ — 30-11, rama `feature/mas-tiendas`: de 1 a 66 productos en 2+ tiendas ([ADR-037](adr/037-barrido-enfocado-y-tiendas-en-paralelo.md)) | `scraper-service/`, `tools/` | 30-11 |
| ✅ | ~~**La ficha no mezcla colores:** una fila por oferta con su foto y sus tallas, y el «desde» dice que es el precio del modelo~~ — 30-11, rama `feature/ficha-por-oferta` (`allOffers` en product-service) | `frontend/`, `product-service/` | 1-dic |

### Cierre

| | Tarea | Toca | Límite |
|---|---|---|---|
| ✅ | ~~**Correo real (Gmail):** `smtp.env` en `.gitignore` y leído por `desplegar.sh` (hoy cada despliegue vuelve el correo a `log`), contraseña de aplicación de una cuenta del proyecto y prueba ❤️ → «Simular aviso» → el correo llega~~ — 01-12, PR #72: los avisos y la bienvenida salen por Gmail | `tools/desplegar.sh`, `.gitignore` | 1-dic |
| 🔎 | ¿Los parsers de las otras tiendas cuentan tallas **agotadas**, como pasaba con Marathon? | `scraper-service/src/scraper/scrapers/` | 1-dic |
| ✅ | ~~**PR `development` → `main`**: el lanzamiento (423 commits al 02-12). Publica también el front: acordarlo con Panditax y después `MONO_BRANCH: main` en su repo~~ — 02-12, PR #82: el CD desplegó `c8c5e87` en la EC2; **falta** que Panditax cambie `MONO_BRANCH` a `main` | — | 1-dic |
| 🟢 | Video, informes y ensayo de la defensa individual | fuera del repo | 2-dic |
| ⏸️ | Feed personalizado, rediseño visual completo, Kafka, ventana que rota por los sitemaps | — | después de la EFT |

---

## Deuda que no entra en la EFT

| Qué | Por qué espera |
|---|---|
| Un gestor de secretos (Parameter Store o Secrets Manager) en vez de `.env` en la EC2 | calidad, no rúbrica |
| Emparejamiento entre tiendas por número de modelo ([ADR-022](adr/022-identidad-de-producto-entre-tiendas.md)) | el problema difícil del proyecto; necesita tiempo |
| Medir el emparejamiento sobre 30 prendas a mano | da un número real para el informe; si sobra tiempo, antes |
| Red privada y base gestionada | cuestan por hora ([ARQUITECTURA §7](ARQUITECTURA.md#7--despliegue-lo-que-hay-y-por-qué-difiere-del-diseño)) |
| Rotar el token de Cloudflare o ponerle vencimiento | después del 2-dic |

---

## Modo de trabajo

```mermaid
flowchart LR
    F["feature/loquesea"] -->|PR| D["development<br/>(acá se prueba)"] -->|PR| M["main<br/>(lo publicado)"]
```

| Rama | Regla |
|---|---|
| `main` | protegida: **1 revisión**, sin force-push ni borrado. Con el CD, lo que entra aquí se despliega |
| `development` | sin aprobación obligatoria en GitHub, pero **nadie mergea su propio PR** (acuerdo entre nosotros) |

| Acuerdo | Por qué |
|---|---|
| Cada uno commitea lo suyo | la nota es individual: el historial es la evidencia de quién hizo qué |
| Nadie mergea su propio PR | un segundo par de ojos, y deja evidencia de revisión cruzada |
| Pasas la tarea a 🟡 antes de empezar | es lo único que evita el trabajo duplicado |
| Cero secretos en el repo | un secreto subido queda en el historial para siempre: se rota |
| Antes de pedir revisión, las comprobaciones de [DESARROLLO](DESARROLLO.md#comprobaciones-antes-de-un-pr) | hasta que exista el CI, es lo único que frena algo roto |

**Lo que va a revisar el CI** (cuando exista): que compile y pasen las pruebas, **gitleaks** (que no
se cuele un secreto), **Trivy** (vulnerabilidades en las imágenes) y **Dependabot**.

## Ver también

- [PLAN-EFT](PLAN-EFT.md): el porqué y el orden de cada tarea
- [CONTEXTO](CONTEXTO.md): el estado de hoy
- [BITACORA](BITACORA.md): lo que ya se hizo
