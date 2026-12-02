// Traducción entre el Product Service y el modelo del comparador.
//
//   API   Product { id, canonicalKey, name, brand, category, bodyArea, gender, layer, description,
//                   image, visits, createdAt, offers[] }
//         Offer   { id, externalId, store, price, sizes[], url, image,
//                   active, updatedAt, habitual? }
//         habitual { piso, techo, suficiente, ubicacion, muestras, ultimaCaptura }
//         historial[] { fecha, precios: { tienda: precio } }   (solo en la ficha)
//   App   Producto { id, nombre, categoria, precios[], historial[] }

import { TIENDAS_CONOCIDAS, nombreLegible } from '../data/tiendas.js'

// Fuente de respaldo para productos antiguos que no identifican la tienda.
export const FUENTE_UNICA = {
  id: 'catalogo',
  nombre: 'Precio publicado',
  color: '#0b5cad',
}

// Cuántos días pasaron desde la fecha (ISO-8601) que da la API. Si no viene o
// no se puede leer, null: el frontend oculta la antigüedad en vez de mentir.
function diasDesde(fecha) {
  if (!fecha) return null

  const instante = Date.parse(fecha)

  if (!Number.isFinite(instante)) return null

  const dias = Math.floor((Date.now() - instante) / 86_400_000)

  return dias >= 0 ? dias : null
}

// Los nombres y colores viven en `data/tiendas.js`, que es la única fuente.
// Estaban duplicados aquí, y una copia acaba envejeciendo distinto de la otra:
// este mapa ya conocía a Falabella cuando el otro todavía no.
const COLORES_TIENDA = ['#0b5cad', '#a8325e', '#1f7a4d', '#8a5a14', '#5d4bb7']

function texto(valor) {
  return typeof valor === 'string' ? valor.trim() : ''
}

export function idTienda(nombre) {
  const limpio = texto(nombre).toLowerCase()

  if (limpio === 'h&m' || limpio === 'h & m') return 'hym'

  return limpio
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

// El precio habitual lo calcula el lector de Kinesis (product-service). Viene
// solo en la ficha; en el listado no está y la oferta queda con `null`.
const UBICACIONES = new Set(['bajo', 'dentro', 'sobre', 'insuficiente'])

function adaptarHabitual(h) {
  if (!h || typeof h !== 'object') return null

  const piso = Number(h.piso)
  const techo = Number(h.techo)
  const muestras = Number(h.muestras ?? 0)

  if (!Number.isFinite(piso) || !Number.isFinite(techo)) return null

  return {
    piso,
    techo,
    suficiente: h.suficiente === true,
    ubicacion: UBICACIONES.has(h.ubicacion) ? h.ubicacion : 'insuficiente',
    muestras: Number.isFinite(muestras) ? muestras : 0,
    ultimaCaptura: texto(h.ultimaCaptura) || null,
  }
}

// La API trae la tienda tal como la guarda el scraper ("paris"); el gráfico
// usa el id del front, que es el mismo salvo casos como H&M.
function adaptarHistorial(historial) {
  if (!Array.isArray(historial)) return []

  return historial
    .filter((dia) => texto(dia?.fecha) && dia?.precios && typeof dia.precios === 'object')
    .map((dia) => ({
      fecha: texto(dia.fecha),
      precios: Object.fromEntries(
        Object.entries(dia.precios)
          .filter(([, precio]) => Number.isFinite(Number(precio)))
          .map(([tienda, precio]) => [idTienda(tienda), Number(precio)]),
      ),
    }))
}

function tallasDisponibles(sizes) {
  if (Array.isArray(sizes)) {
    return [...new Set(sizes.map((talla) => texto(String(talla)).toUpperCase()).filter(Boolean))]
  }

  if (!sizes || typeof sizes !== 'object') return []

  return ['XS', 'S', 'M', 'L', 'XL', 'XXL'].filter(
    (talla) => sizes[talla] === true || sizes[talla.toLowerCase()] === true,
  )
}

// Durante el despliegue puede convivir brevemente el contrato nuevo con la
// forma plana anterior. Tratar la propia fila como oferta mantiene la web
// compatible mientras se renuevan las instancias del backend.
function ofertasDe(producto) {
  return Array.isArray(producto?.offers) ? producto.offers : [producto]
}

// Una oferta de la API, tal como la usa el front.
function adaptarOferta(oferta) {
  return {
    id: oferta.id == null ? null : String(oferta.id),
    codigo: texto(oferta.externalId),
    tienda: idTienda(oferta.store) || FUENTE_UNICA.id,
    precio: Number(oferta.price),
    precioLista: null,
    stock: oferta.active !== false,
    url: texto(oferta.url) || null,
    tallas: tallasDisponibles(oferta.sizes),
    imagen: texto(oferta.image) || null,
    habitual: adaptarHabitual(oferta.habitual),
  }
}

function conPrecio(ofertas) {
  return ofertas.filter((oferta) => Number.isFinite(Number(oferta?.price)))
}

// Todas las ofertas, SIN consolidar (30-11-2026). Un producto es un MODELO y
// sus ofertas pueden ser de colores distintos: la ficha las muestra una por
// una, cada una con su foto y sus tallas, para no comparar un color contra
// otro sin que se note. Caso real: Nike Pacific blanca/negra en Marathon a
// $40.015 contra la roja en Falabella a $86.990, que salían como «la misma».
function todasLasOfertas(ofertas) {
  return conPrecio(ofertas).map(adaptarOferta)
}

// Las tarjetas, los filtros y la vista de comparar siguen trabajando con una
// oferta por tienda (la más barata): ahí lo que importa es «desde cuánto».
function consolidarOfertas(ofertas) {
  const porTienda = new Map()

  conPrecio(ofertas)
    .forEach((oferta) => {
      const candidata = adaptarOferta(oferta)
      const tienda = candidata.tienda
      const actual = porTienda.get(tienda)

      if (!actual) {
        porTienda.set(tienda, candidata)
        return
      }

      const tallas = [...new Set([...actual.tallas, ...candidata.tallas])]
      const reemplaza =
        (!actual.stock && candidata.stock) ||
        (actual.stock === candidata.stock && candidata.precio < actual.precio)
      const elegida = reemplaza ? candidata : actual

      porTienda.set(tienda, {
        ...elegida,
        tallas,
        imagen: elegida.imagen ?? actual.imagen ?? candidata.imagen,
        habitual: elegida.habitual ?? actual.habitual ?? candidata.habitual,
      })
    })

  return [...porTienda.values()]
}

export function adaptarCategorias(productos = []) {
  return [...new Set(productos.map((p) => texto(p?.category)).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, 'es'))
    .map((nombre) => ({ id: nombre, nombre }))
}

export function adaptarTiendas(productos = []) {
  const nombres = new Map()
  let hayProductoSinTienda = false

  productos.flatMap(ofertasDe).forEach((oferta) => {
    const nombre = texto(oferta?.store)
    const id = idTienda(nombre)

    if (!id) {
      hayProductoSinTienda = true
    } else if (!nombres.has(id)) {
      nombres.set(id, nombre)
    }
  })

  if (nombres.size === 0) return [FUENTE_UNICA]

  const tiendas = [...nombres.entries()]
    .sort(([, a], [, b]) => a.localeCompare(b, 'es'))
    .map(([id, nombre], indice) => ({
      id,
      nombre: TIENDAS_CONOCIDAS[id]?.nombre ?? nombreLegible(nombre),
      color:
        TIENDAS_CONOCIDAS[id]?.color ??
        COLORES_TIENDA[indice % COLORES_TIENDA.length],
    }))

  return hayProductoSinTienda ? [FUENTE_UNICA, ...tiendas] : tiendas
}

// ——— Taxonomía: el nombre manda cuando es explícito ———
//
// El catálogo agrupa el modelo de hombre y el de mujer en un mismo producto
// (p. ej. «Air Force 1») y el producto queda con el género de la primera
// oferta, aunque el nombre diga lo contrario: 127 prendas «Mujer» salían en
// Hombre o Unisex y 43 al revés (1-12-2026). Y el scraper leía «Slip-Ins» de
// Skechers como un slip (calzoncillo). Aquí se corrige al entrar, en un solo
// lugar, para que el armario y los filtros vean lo mismo.

const sinTildes = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
const palabras = (s) => new Set(sinTildes(s).split(/[^a-z0-9]+/).filter(Boolean))

const FEMENINO = ['mujer', 'mujeres', 'dama', 'damas', 'femenino', 'femenina', 'women', 'wmns']
const MASCULINO = ['hombre', 'hombres', 'varon', 'masculino', 'masculina', 'men']
const SOLO_MUJER = ['Vestidos', 'Faldas', 'Blusas', 'Ropa interior femenina']
// Prenda que nombra el nombre → [categoría, zona, capa]. «keep» = prendas que
// el catálogo ya clasifica bien y que no deben moverse por una palabra que
// venga después (un «Vestido camisero» no es una camisa).
const PRENDAS = [
  [['gorro', 'gorros', 'beanie'], ['Gorros', 'Cabeza', 'Accesorio']],
  [['jockey', 'jockeys'], ['Jockeys', 'Cabeza', 'Accesorio']],
  [['sombrero', 'sombreros'], ['Sombreros', 'Cabeza', 'Accesorio']],
  [['polera', 'poleras', 'camiseta', 'camisetas'], ['Poleras', 'Torso', 'Base']],
  [['camisa', 'camisas'], ['Camisas', 'Torso', 'Base']],
  [['blusa', 'blusas'], ['Blusas', 'Torso', 'Base']],
  [['poleron', 'polerones', 'hoodie', 'sudadera'], ['Polerones', 'Torso', 'Intermedia']],
  [['sweater', 'sueter', 'chaleco', 'chalecos', 'cardigan'], ['Chalecos', 'Torso', 'Intermedia']],
  [['chaqueta', 'chaquetas', 'blazer', 'cortaviento'], ['Chaquetas', 'Torso', 'Abrigo']],
  [['parka', 'parkas', 'abrigo', 'abrigos'], ['Abrigos', 'Torso', 'Abrigo']],
  [['pantalon', 'pantalones', 'jogger', 'joggers'], ['Pantalones', 'Piernas', 'Inferior']],
  [['jean', 'jeans'], ['Jeans', 'Piernas', 'Inferior']],
  [['short', 'shorts', 'bermuda', 'bermudas'], ['Shorts', 'Piernas', 'Inferior']],
  [['calza', 'calzas', 'legging', 'leggings'], ['Calzas', 'Piernas', 'Inferior']],
  [['falda', 'faldas'], ['Faldas', 'Piernas', 'Inferior']],
  [['zapatilla', 'zapatillas', 'sneaker', 'sneakers'], ['Zapatillas', 'Pies', 'Calzado']],
  [['zapato', 'zapatos', 'mocasin', 'mocasines'], ['Zapatos', 'Pies', 'Calzado']],
  [['bota', 'botas', 'botin', 'botines'], ['Botas', 'Pies', 'Calzado']],
  [['sandalia', 'sandalias'], ['Sandalias', 'Pies', 'Calzado']],
  [
    ['vestido', 'vestidos', 'enterito', 'enterizo', 'overol', 'conjunto', 'pijama', 'bikini',
      'traje', 'calzon', 'calzones', 'colaless', 'tanga', 'boxer', 'boxers', 'slip', 'sosten',
      'brasier', 'bralette', 'calcetin', 'calcetines', 'media', 'medias', 'disfraz'],
    'keep',
  ],
]
const PRENDA_POR_PALABRA = new Map(PRENDAS.flatMap(([ps, destino]) => ps.map((w) => [w, destino])))

export function generoDe(nombre, categoria, genero) {
  const p = palabras(nombre)
  const dice = (lista) => lista.some((w) => p.has(w))
  const mujer = dice(FEMENINO)
  const hombre = dice(MASCULINO)
  if (mujer && !hombre) return 'Mujer'
  if (hombre && !mujer) return 'Hombre'
  if (p.has('unisex')) return 'Unisex'
  if (SOLO_MUJER.includes(categoria)) return 'Mujer'
  if (categoria === 'Ropa interior masculina') return 'Hombre'
  // El «Unisex» del catálogo casi siempre es «no se sabe»: es lo que pone el
  // scraper cuando ni el nombre ni la URL dicen nada (p. ej. las chaquetas de
  // Paris que salían en Hombre). Sin certeza queda vacío y solo se ve en «Todos».
  return genero === 'Unisex' ? '' : genero
}

/**
 * Categoría, zona y capa según la PRIMERA prenda que nombra el nombre. El
 * scraper usa una lista de prioridades fija, así que «Polerón Mujer con Gorro»
 * caía en Cabeza y «Pack Polera Jockey» también (01-12). Solo se corrige cuando
 * esa primera prenda es de otra zona: dentro de la misma zona manda el catálogo.
 */
export function taxonomiaDe(nombre, categoria, zona, capa) {
  const primera = sinTildes(nombre)
    .split(/[^a-z0-9]+/)
    .map((w) => PRENDA_POR_PALABRA.get(w))
    .find(Boolean)
  // Sin zona del catálogo no hay contradicción que corregir: se respeta lo que trae.
  if (!zona || !primera || primera === 'keep' || primera[1] === zona) return { categoria, zona, capa }
  return { categoria: primera[0], zona: primera[1], capa: primera[2] }
}

export function adaptarProductos(filas = []) {
  return filas
    .filter((fila) => texto(fila?.name))
    .map((fila) => {
      const ofertasOriginales = ofertasDe(fila)
      // Una tienda puede mantener varios SKU del mismo modelo. La API nueva
      // ya los consolida, pero esta segunda barrera evita tarjetas gigantes
      // mientras haya instancias antiguas sirviendo el contrato anterior.
      const ofertas = consolidarOfertas(ofertasOriginales)

      const primera = ofertasOriginales[0] ?? {}
      const ultimaActualizacion = ofertasOriginales
        .map((oferta) => oferta?.updatedAt)
        .filter(Boolean)
        .sort()
        .at(-1)

      const nombre = fila.name.trim()
      const tax = taxonomiaDe(nombre, texto(fila.category), texto(fila.bodyArea), texto(fila.layer))

      return {
        id: String(fila.id),
        slug: texto(fila.slug) || null,
        nombre,
        descripcion: texto(fila.description),
        marca: texto(fila.brand),
        categoria: tax.categoria,
        zona: tax.zona,
        genero: generoDe(nombre, tax.categoria, texto(fila.gender)),
        capa: tax.capa,
        imagen: texto(fila.image) || ofertas.find((oferta) => oferta.imagen)?.imagen || null,
        vistas: Number(fila.visits ?? 0) || 0,
        agregadoHace: diasDesde(fila.createdAt ?? ultimaActualizacion),
        codigo: texto(fila.canonicalKey) || texto(primera.externalId),
        specs: {},
        pros: [],
        contras: [],
        precios: ofertas,
        // La ficha trae `allOffers` (product-service, 30-11-2026): todas, sin
        // consolidar. El listado no la trae y ahí basta con `offers`.
        ofertas: todasLasOfertas(
          Array.isArray(fila.allOffers) ? fila.allOffers : ofertasOriginales,
        ),
        historial: adaptarHistorial(fila.historial),
      }
    })
    .filter((producto) => producto.precios.length > 0)
}

export function adaptarProducto(fila) {
  if (!fila) return null

  return adaptarProductos([fila])[0] ?? null
}
