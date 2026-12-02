import { computed } from 'vue'
import { storeToRefs } from 'pinia'

import { TIENDAS_CONOCIDAS, nombreLegible } from '@/modules/comparador/data/tiendas'
import { useComparadorStore } from '@/modules/comparador/store/comparador.store'

// Resuelve el id de una fuente de precio a su nombre y su color.
//
// Antes esto se leía de la constante TIENDAS del código, y por eso la ficha de
// producto mostraba "Más barato en catalogo": con backend real las fuentes
// vienen de la API y no están en esa constante. Aquí se resuelven contra la
// lista que tiene el store, sea la de ejemplo o la del servicio.
export function useTiendas() {
  const { tiendas } = storeToRefs(useComparadorStore())

  const porId = computed(
    () => new Map(tiendas.value.map((t) => [t.id, t])),
  )

  // Si el id no está en la lista del store se busca en TIENDAS_CONOCIDAS, y
  // recién después se devuelve el id. Pasaba al entrar DIRECTO a una ficha
  // (30-11-2026): la lista del store todavía no cargaba y salía «falabella» y
  // «marathon» en minúscula y con el punto gris.
  const nombreTienda = (id) =>
    porId.value.get(id)?.nombre ?? TIENDAS_CONOCIDAS[id]?.nombre ?? nombreLegible(id)
  const colorTienda = (id) =>
    porId.value.get(id)?.color ?? TIENDAS_CONOCIDAS[id]?.color ?? 'var(--cep-muted)'

  return { tiendas, nombreTienda, colorTienda }
}
