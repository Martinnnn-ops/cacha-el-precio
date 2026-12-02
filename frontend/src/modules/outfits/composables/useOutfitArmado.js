import { computed } from 'vue'

import { useComparadorStore } from '@/modules/comparador/store/comparador.store'
import { IDS_PARTES, parteDeProducto, vaEnUnOutfit } from '@/modules/outfits/data/partes'
import { sirveParaEstilo } from '@/modules/outfits/data/estilo'
import { precioMasBajo } from '@/shared/utils/precios'

// Rellena una plantilla con prendas reales del catálogo.
//
// Vive aquí y no en el store porque la galería muestra varios outfits a la vez
// sin que ninguno sea "el que estoy armando": son cálculos sobre el catálogo,
// no estado de la aplicación.
export function useOutfitArmado() {
  const catalogo = useComparadorStore()

  // La prenda más barata de una parte, acotada a unas categorías, a un género
  // (las unisex sirven para los dos), a una lista de palabras a excluir y al
  // estilo del outfit (oficina = formal, etc.). Juntos evitan mezclar un polerón
  // de mujer con una sandalia de hombre, o meter un buzo en un look formal.
  function masBarataDe(parte, categorias, genero = '', excluir = [], estilo) {
    const deLaParte = catalogo.productos.filter((p) => {
      if (parteDeProducto(p) !== parte) return false
      if (!vaEnUnOutfit(p, excluir)) return false

      if (!categorias?.length) return true

      return categorias.some(
        (c) => c.toLowerCase() === p.categoria.trim().toLowerCase(),
      )
    })
    // Primero las del género (y las unisex); si no hay, las de género
    // desconocido. Nunca las del otro género.
    const delGenero = genero ? deLaParte.filter((p) => [genero, 'Unisex'].includes(p.genero)) : deLaParte
    const candidatas = delGenero.length > 0 ? delGenero : deLaParte.filter((p) => !p.genero)

    // Sin oferta con stock no sirve: no se puede comprar.
    const conPrecio = candidatas
      .map((producto) => ({ producto, oferta: precioMasBajo(producto) }))
      .filter(({ oferta }) => oferta !== null)

    if (conPrecio.length === 0) return null

    // Primero las que pegan con el estilo del outfit (oficina = formal, etc.); si
    // ninguna pega, se cae a todas: mejor una prenda aunque no sea ideal que
    // dejar la ranura vacía.
    const delEstilo = estilo
      ? conPrecio.filter(({ producto }) => sirveParaEstilo(producto, estilo))
      : conPrecio
    const pool = delEstilo.length ? delEstilo : conPrecio

    return pool.sort((a, b) => a.oferta.precio - b.oferta.precio)[0].producto
  }

  /** Plantilla automática → ids por parte. */
  function armarAutomatica(plantilla, genero) {
    const prendas = {}
    const porParte = plantilla.porParte ?? {}
    const especifica = Object.keys(porParte).length > 0

    IDS_PARTES.forEach((parte) => {
      // Una plantilla solo usa las partes que nombra (null = cualquier
      // categoría de esa parte); la que no nombra ninguna coge de todas.
      if (especifica && !(parte in porParte)) return
      const categorias = porParte[parte]

      const producto = masBarataDe(parte, categorias, genero, plantilla.excluir, plantilla.estilo)

      if (producto) prendas[parte] = producto.id
    })

    return prendas
  }

  /** Plantilla fija → ids por parte, descartando lo que ya no exista. */
  function armarFija(plantilla) {
    const prendas = {}

    IDS_PARTES.forEach((parte) => {
      const id = plantilla.prendas?.[parte]

      if (id && catalogo.productoById(id)) prendas[parte] = id
    })

    return prendas
  }

  function armar(plantilla, genero = '') {
    return plantilla.prendas ? armarFija(plantilla) : armarAutomatica(plantilla, genero)
  }

  // Resumen de un outfit ya armado, para pintarlo en la galería.
  function resumir(prendasPorParte) {
    const piezas = Object.entries(prendasPorParte)
      .map(([parte, id]) => ({ parte, producto: catalogo.productoById(id) }))
      .filter(({ producto }) => producto !== null)
      .map((pieza) => ({ ...pieza, oferta: precioMasBajo(pieza.producto) }))
      .filter(({ oferta }) => oferta !== null)

    return {
      piezas,
      total: piezas.reduce((suma, { oferta }) => suma + oferta.precio, 0),
      tiendas: new Set(piezas.map(({ oferta }) => oferta.tienda)).size,
      // Cuántas ranuras de la plantilla no se pudieron llenar.
      faltantes: Object.keys(prendasPorParte).length - piezas.length,
    }
  }

  const listo = computed(() => catalogo.productos.length > 0)

  return { armar, resumir, listo, masBarataDe }
}
