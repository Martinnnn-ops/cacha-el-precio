// Estilo aproximado de una prenda, para que los outfits por ocasión no mezclen
// cosas que no pegan: "Para la oficina" no debería armar con jeans ni con un
// chaleco acolchado, y "Fin de semana" no debería meter un blazer.
//
// No hay un campo de estilo en el dato (el grupo de specs "Uso" es sólo de
// calzado), así que se deriva del nombre, la categoría y las specs. Es
// heurístico a propósito; ante la duda, 'neutro', que sirve para cualquier
// ocasión.

const DEPORTIVO =
  /deportiv|running|c[aá]mara de aire|jogger|buzo|calza|trote|gimnas|cinta|trekking|trail/
const CASUAL =
  /jeans|polera|jockey|gorro|lona|acolchad|cargo|sudader|poler[oó]n|hoodie|urban|b[aá]sic|beanie|short/
const FORMAL =
  /camisa|blazer|americana|de vestir|oxford|chino|pa[ñn]o|blusa|falda|traje|formal|mocas[ií]n|cuero con cordones|sastre|plisad|elegante/

function textoDe(producto) {
  const specs = Array.isArray(producto.specs)
    ? producto.specs.flatMap((g) => Object.values(g?.filas ?? {})).join(' ')
    : Object.values(producto.specs ?? {}).join(' ')
  return `${producto.nombre ?? ''} ${producto.categoria ?? ''} ${specs}`.toLowerCase()
}

/** 'deportivo' | 'formal' | 'casual' | 'neutro' */
export function estiloDePrenda(producto) {
  const t = textoDe(producto)
  if (DEPORTIVO.test(t)) return 'deportivo'
  // Lo formal pierde si además grita casual ("camisa de jeans", "blusa básica").
  if (FORMAL.test(t) && !CASUAL.test(t)) return 'formal'
  if (CASUAL.test(t)) return 'casual'
  return 'neutro'
}

// ¿Esta prenda sirve para el estilo que pide el outfit? 'neutro' siempre sirve;
// así una prenda sin señal clara no bloquea una ranura.
export function sirveParaEstilo(producto, objetivo) {
  if (!objetivo) return true
  const e = estiloDePrenda(producto)
  if (e === 'neutro') return true
  if (objetivo === 'formal') return e === 'formal'
  if (objetivo === 'casual') return e === 'casual' || e === 'deportivo'
  if (objetivo === 'deportivo') return e === 'deportivo'
  return true
}
