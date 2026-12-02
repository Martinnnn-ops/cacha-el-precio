# ADR-037 · Barrido enfocado en modelos ancla, tiendas en paralelo y clave más fina

Fecha: 30-11-2026 · Estado: aceptado (EFT). Complementa el [ADR-022](022-identidad-de-producto-entre-tiendas.md),
que sigue como propuesta: esto no es el emparejamiento asistido, es lo que se puede hacer con la
clave canónica que ya existe.

## Contexto

La promesa del proyecto es comparar **la misma prenda entre tiendas**, y no lo hacía: medido el
30-11 sobre la EC2, de **749 productos, 1** estaba en dos tiendas. La causa no era la clave
canónica sino **qué se barría**:

- cada tienda entregaba una muestra al azar de miles de productos (los primeros 250 de 1 de los 43
  sitemaps de Paris, 3 páginas por categoría en Falabella), y las muestras casi no coincidían;
- los mismos modelos **sí** están en varias tiendas: Grand Court, Court Vision, Carina, 515 y Air
  Max aparecen en los sitemaps de Paris, Hites y Marathon.

Simulado con el código real (parser + `canonical_key`, sin guardar): buscando 6 modelos en
Falabella, Paris y Hites salían **9** productos en 2+ tiendas; sumando Marathon, **11**.

El barrido además era lento: un solo candado ponía las tiendas en fila porque el repositorio
PostgreSQL compartía una conexión, así que con 6 tiendas y 500 fichas el ciclo tardaba la **suma**
(~100 min).

## Alternativas

- **Traer el catálogo completo.** Con un pedido por segundo, solo el primer sitemap de Paris son
  más de 4 h por barrido: no cabe en el ciclo de 3 h y le carga a la tienda. Descartado.
- **Bajar la pausa entre pedidos.** Más rápido, pero más invasivo. Descartado: la regla es 1 pedido
  cada 1–2 s por tienda ([AGENTS.md](../../AGENTS.md)).
- **Emparejar por código de estilo** (`HM4771-606`). Solo Nike lo trae y Falabella no lo publica
  (medido el 27-08: 0% en New Balance, adidas, Asics y Puma). Queda para después de la EFT.
- **Barrido enfocado + paralelo + clave más fina** (la elegida).

## Decisión

1. **Modelos ancla** (`MODELOS_ANCLA`, 39 al 30-11): cada barrido los busca **primero** en todas las
   tiendas. Falabella con su buscador (`/search?Ntt=`, su `robots.txt` lo permite); en los sitemaps,
   las fichas cuyo slug calza con un ancla van primero y el resto del cupo sigue como antes. No se
   descarta nada: solo cambia el orden.
2. **Tiendas en paralelo**: un candado y una conexión a la base **por tienda**. El ciclo tarda lo
   de la más lenta (medido: **21 min** en vez de ~100). Cada tienda sigue recibiendo un pedido por
   segundo; dos barridos de la misma tienda van en fila.
3. **Más tiendas que venden lo mismo**: Falabella, H&M y La Polar entran al timer; se suman
   **Marathon** (multimarca deportiva) y **Skechers** (tienda oficial). Ripley queda fuera: desde
   las IP de AWS su Cloudflare responde 403.
4. **Clave más fina**: 45 palabras más que no definen el modelo (uso, colores en plural, «wns»),
   medidas sobre el catálogo real. Las que sí distinguen modelos («low», «mid», «jr», «cuero») se
   quedan fuera a propósito: **juntar de más muestra un precio que no corresponde**, que es peor que
   juntar de menos.
5. **`tools/reagrupar-catalogo.py`** para las ofertas que ya existían, que no cambian de producto
   solas (se buscan por tienda + SKU). Audita por defecto y `--apply` exige un respaldo previo.

## Consecuencias

**Buenas**

- Medido el 30-11: el catálogo pasó de 749 a **2.533 productos**, y los productos en 2+ tiendas de
  **1 a 66** (50 tras los barridos, 66 tras reagrupar).
- El historial de precios no se toca al reagrupar: Kinesis guarda por tienda + SKU.
- El barrido cabe con holgura en el ciclo de 3 h, aunque el cupo subió de 250 a 500 por tienda.

**Malas**

- **La ficha mezcla colores**: un producto es el *modelo*, y el «desde $40.015» puede ser de otro
  color que la oferta de otra tienda. El front además deja una oferta por tienda y junta las tallas
  de todos los colores. Se arregla en el front (una fila por oferta con su foto), no aquí.
  ✅ Hecho el 30-11 (rama `feature/ficha-por-oferta`): la ficha recibe `allOffers` y muestra cada
  oferta con su foto y sus tallas.
- La lista de anclas **se mantiene a mano**: un modelo nuevo no se compara hasta que alguien lo
  agrega.
- Lo que no es ancla sigue siendo una muestra: el catálogo general **no crece** en cada ciclo
  (vuelve a las mismas fichas). Una ventana que rote queda para después de la EFT.
- Reagrupar **borra productos** (128 el 30-11): sus direcciones `/producto/<slug>` dejan de existir.
- Seis barridos a la vez usan más CPU y RAM de la EC2 durante ~20 min cada 3 h.

## Ver también

- [README del scraper](../../scraper-service/README.md#4--las-tiendas): cómo se extrae cada tienda
- [EL-PROYECTO §7](../EL-PROYECTO.md#7--emparejar-la-misma-prenda-entre-tiendas): el problema del emparejamiento
- [ADR-022](022-identidad-de-producto-entre-tiendas.md): el emparejamiento asistido, todavía propuesta
