<script setup>
import { computed, ref } from 'vue'

import { useTiendas } from '@/modules/comparador/composables/useTiendas'
import EnlaceTienda from '@/shared/components/EnlaceTienda.vue'
import { formatearPrecio } from '@/shared/utils/formato'
import { descuento } from '@/shared/utils/precios'

// El bloque donde se decide la compra.
//
// Antes era una tabla compacta de cuatro columnas. Aquí cada tienda es una
// fila con espacio para lo que de verdad cambia la decisión: el medio de pago
// —un precio que sólo aplica con la tarjeta de la tienda no es el mismo
// precio— y la condición de la prenda.
const props = defineProps({
  ofertas: { type: Array, default: () => [] },
  // Con una sola fuente de precio no hay nada que elegir: cambia el título y
  // se ocultan los controles de orden.
  comparando: { type: Boolean, default: true },
})

const { nombreTienda, colorTienda } = useTiendas()

const orden = ref('precio')

const CONDICIONES = {
  nueva: null, // lo normal no necesita etiqueta
  'ultima-talla': { texto: 'Últimas tallas', tono: 'aviso' },
  'segunda-mano': { texto: 'Segunda mano', tono: 'aviso' },
  outlet: { texto: 'Outlet', tono: 'aviso' },
}

// Falabella publica una oferta por variante de la MISMA página: la misma
// zapatilla salía 2 o 3 veces con el mismo enlace (02-12). Se juntan en una,
// con la suma de sus tallas, el precio más bajo y en stock si alguna lo está.
const unicas = computed(() => {
  const porUrl = new Map()
  const sueltas = []
  for (const o of props.ofertas) {
    if (!o.url) {
      sueltas.push(o)
      continue
    }
    const ya = porUrl.get(o.url)
    if (!ya) {
      porUrl.set(o.url, { ...o, tallas: [...(o.tallas ?? [])] })
      continue
    }
    for (const t of o.tallas ?? []) if (!ya.tallas.includes(t)) ya.tallas.push(t)
    if (o.stock && (!ya.stock || o.precio < ya.precio)) Object.assign(ya, { ...o, tallas: ya.tallas })
    else if (!ya.stock && !o.stock && o.precio < ya.precio) ya.precio = o.precio
  }
  return [...porUrl.values(), ...sueltas]
})

const listadas = computed(() => {
  const copia = [...unicas.value]

  return copia.sort((a, b) => {
    // Lo que no se puede comprar va al final, se ordene por lo que se ordene:
    // una oferta agotada no compite por el primer puesto aunque sea la barata.
    if (a.stock !== b.stock) return a.stock ? -1 : 1

    if (orden.value === 'tienda') {
      return nombreTienda(a.tienda).localeCompare(nombreTienda(b.tienda))
    }

    return a.precio - b.precio
  })
})

// Una fila por TIENDA (02-12). Un modelo puede traer 60+ ofertas, casi todas
// colores de una misma tienda, y tapaban a las otras: lo que se compara aquí
// son tiendas. Cada fila muestra la opción más conveniente de esa tienda (la
// primera de `listadas`, que ya pone lo que tiene stock primero) y el resto de
// sus colores se despliega debajo.
const grupos = computed(() => {
  const porTienda = new Map()
  for (const o of listadas.value) {
    if (!porTienda.has(o.tienda)) porTienda.set(o.tienda, { oferta: o, otras: [] })
    else porTienda.get(o.tienda).otras.push(o)
  }
  return [...porTienda.values()]
})

const VISIBLES = 5
const todas = ref(false)
const mostradas = computed(() =>
  todas.value ? grupos.value : grupos.value.slice(0, VISIBLES),
)
const ocultas = computed(() => grupos.value.length - VISIBLES)

// Las tiendas con los colores desplegados.
const abiertas = ref(new Set())
function alternar(tienda) {
  const s = new Set(abiertas.value)
  if (s.has(tienda)) s.delete(tienda)
  else s.add(tienda)
  abiertas.value = s
}
const desde = (otras) => Math.min(...otras.map((o) => o.precio))

const masBarata = computed(() => listadas.value.find((o) => o.stock) ?? null)

// Un producto es un MODELO: sus ofertas pueden ser de colores distintos, y una
// tienda puede tener varias (30-11-2026). Si las ofertas traen más de una foto
// distinta, cada fila muestra la suya: así se ve que la barata es otro color
// y no se compara una roja contra una negra sin notarlo. Con una sola foto
// (o ninguna) la miniatura no aporta y se omite.
const conFotos = computed(
  () => new Set(unicas.value.map((o) => o.imagen).filter(Boolean)).size > 1,
)

function esLaMasBarata(oferta) {
  // Por oferta y no por tienda: con dos colores en la misma tienda, marcar
  // por tienda pintaba de verde también el caro.
  return masBarata.value !== null && oferta === masBarata.value
}

function condicionDe(oferta) {
  return CONDICIONES[oferta.condicion] ?? null
}
</script>

<template>
  <section class="tiendas" aria-labelledby="elige-tienda">
    <header class="tiendas__cabecera">
      <h2 id="elige-tienda" class="display tiendas__titulo">
        {{ comparando ? 'Elige tu tienda' : 'Dónde comprarla' }}
      </h2>

      <label v-if="comparando && listadas.length > 1" class="orden">
        <span class="orden__etiqueta mono">Ordenar por</span>
        <select v-model="orden" class="orden__control">
          <option value="precio">Precio</option>
          <option value="tienda">Tienda</option>
        </select>
      </label>
    </header>

    <ul class="tiendas__lista">
      <li
        v-for="{ oferta, otras } in mostradas"
        :key="oferta.tienda"
        class="oferta"
        :class="{
          'oferta--mejor': comparando && esLaMasBarata(oferta),
          'oferta--agotada': !oferta.stock,
        }"
      >
        <div class="oferta__quien">
          <img
            v-if="conFotos && oferta.imagen"
            :src="oferta.imagen"
            :alt="`El color que vende ${nombreTienda(oferta.tienda)}`"
            class="oferta__foto"
            loading="lazy"
            decoding="async"
          />
          <div class="oferta__quien-texto">
            <p class="oferta__tienda">
              <span
                class="oferta__punto"
                :style="{ background: colorTienda(oferta.tienda) }"
              />
              {{ nombreTienda(oferta.tienda) }}
            </p>

            <p class="oferta__etiquetas">
              <span
                v-if="condicionDe(oferta)"
                class="etiqueta etiqueta--aviso"
              >
                {{ condicionDe(oferta).texto }}
              </span>

              <span v-if="oferta.medioPago" class="etiqueta mono">
                {{ oferta.medioPago }}
              </span>
            </p>
          </div>
        </div>

        <div class="oferta__precio">
          <p class="oferta__monto">{{ formatearPrecio(oferta.precio) }}</p>

          <!-- El precio normal sólo se tacha si de verdad es mayor: tachar uno
               igual o menor sugiere un descuento que no existe. -->
          <p v-if="descuento(oferta)" class="oferta__normal mono">
            <span class="oferta__tachado">
              {{ formatearPrecio(oferta.precioLista) }}
            </span>
            <span class="oferta__rebaja">−{{ descuento(oferta) }}%</span>
          </p>
        </div>

        <div class="oferta__accion">
          <span v-if="!oferta.stock" class="mono oferta__sinstock">Agotado</span>

          <EnlaceTienda
            v-else
            :url="oferta.url"
            :tienda="nombreTienda(oferta.tienda)"
            tamano="chico"
          />
        </div>

        <div class="oferta__tallas">
          <span class="mono oferta__tallas-etiqueta">
            {{ oferta.stock ? 'Tallas disponibles' : 'Tallas informadas' }}
          </span>

          <ul v-if="oferta.tallas?.length" class="oferta__tallas-lista">
            <li v-for="talla in oferta.tallas" :key="talla" class="talla mono">
              {{ talla }}
            </li>
          </ul>

          <span v-else class="mono muted oferta__tallas-vacio">
            La tienda no informó las tallas.
          </span>
        </div>

        <!-- Los demás colores de esta tienda, a un clic. -->
        <div v-if="otras.length" class="oferta__otras">
          <button
            type="button"
            class="otras__boton mono"
            :aria-expanded="abiertas.has(oferta.tienda)"
            @click="alternar(oferta.tienda)"
          >
            {{ abiertas.has(oferta.tienda) ? 'Ocultar' : `+${otras.length}` }}
            {{ otras.length === 1 ? 'opción más' : 'opciones más' }} en {{ nombreTienda(oferta.tienda) }}
            <template v-if="!abiertas.has(oferta.tienda)">· desde {{ formatearPrecio(desde(otras)) }}</template>
          </button>

          <ul v-if="abiertas.has(oferta.tienda)" class="otras__lista">
            <li v-for="(o, i) in otras" :key="o.url ?? i" class="otra" :class="{ 'otra--agotada': !o.stock }">
              <img
                v-if="o.imagen"
                :src="o.imagen"
                :alt="`Otro color en ${nombreTienda(o.tienda)}`"
                class="otra__foto"
                loading="lazy"
                decoding="async"
              />
              <span class="otra__datos">
                <strong class="otra__monto">{{ formatearPrecio(o.precio) }}</strong>
                <span class="mono otra__tallas">
                  {{ o.tallas?.length ? `Tallas ${o.tallas.join(' · ')}` : 'Sin tallas informadas' }}
                </span>
              </span>
              <span v-if="!o.stock" class="mono oferta__sinstock">Agotado</span>
              <a
                v-else
                :href="o.url"
                target="_blank"
                rel="sponsored noopener noreferrer"
                class="otra__ir mono"
                :aria-label="`Ver este color en ${nombreTienda(o.tienda)} (abre en otra pestaña)`"
              >Ver ↗</a>
            </li>
          </ul>
        </div>
      </li>
    </ul>

    <button
      v-if="ocultas > 0"
      type="button"
      class="tiendas__mas mono"
      :aria-expanded="todas"
      @click="todas = !todas"
    >
      {{ todas ? 'Ver menos' : `Ver las ${grupos.length} tiendas (${ocultas} más)` }}
    </button>
    <p v-if="listadas.length === 0" class="muted tiendas__vacio">
      Ninguna tienda la tiene publicada ahora mismo.
    </p>
  </section>
</template>

<style scoped>
.tiendas__cabecera {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--cep-sp-4);
  flex-wrap: wrap;
  margin-bottom: var(--cep-sp-3);
}
.tiendas__titulo {
  margin: 0;
  font-size: var(--cep-fs-xl);
}

.orden {
  display: inline-flex;
  align-items: center;
  gap: var(--cep-sp-2);
}
.orden__etiqueta {
  font-size: var(--cep-fs-2xs);
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--cep-muted);
}
.orden__control {
  min-height: var(--cep-control-h-sm);
  padding: 0 var(--cep-sp-2);
  background: var(--cep-surface);
  color: var(--cep-ink);
  border: 1px solid var(--cep-line-fuerte);
  border-radius: var(--cep-r-sm);
  font-size: var(--cep-fs-sm);
  cursor: pointer;
}

.tiendas__lista {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--cep-sp-2);
}

.oferta {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--cep-sp-2) var(--cep-sp-4);
  align-items: center;
  padding: var(--cep-sp-3) var(--cep-sp-4);
  background: var(--cep-surface);
  border-radius: var(--cep-r-lg);
  box-shadow: var(--cep-shadow-1);
}
@media (min-width: 560px) {
  .oferta {
    /* Anchos MÍNIMOS, no `auto`.
       Cada oferta es su propia rejilla, así que con `auto` cada fila medía sus
       columnas por su cuenta: un botón «Ver en Mango» y otro «Ver en Ripley»
       daban anchos distintos y la columna de precios bailaba de fila en fila.
       En un comparador eso es lo peor que puede pasar, porque la columna de
       precios es justo lo que la gente recorre con la vista.
       Siguen siendo `minmax(…, auto)` y no anchos fijos para que un nombre de
       tienda inesperadamente largo se salga de la fila en vez de recortarse. */
    grid-template-columns: minmax(0, 1fr) minmax(7rem, auto) minmax(8.5rem, auto);
  }
}
/* La más barata se marca con un borde de acento a la izquierda, no con un
   fondo de color: se distingue sin gritar. */
.oferta--mejor {
  border-left: 3px solid var(--cep-exito);
}
.oferta--agotada {
  opacity: 0.6;
}

.oferta__quien {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: var(--cep-sp-3);
}
.oferta__quien-texto {
  min-width: 0;
}
/* La foto de la oferta: chica, porque solo tiene que decir «este color». */
.oferta__foto {
  flex: none;
  width: 56px;
  height: 56px;
  object-fit: contain;
  background: var(--cep-wash);
  border: 1px solid var(--cep-line-media);
  border-radius: var(--cep-r-sm);
}
.oferta__tienda {
  display: flex;
  align-items: center;
  gap: var(--cep-sp-2);
  margin: 0;
  font-size: var(--cep-fs-base);
  font-weight: 600;
}
.oferta__punto {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex: none;
}
.oferta__etiquetas {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cep-sp-15);
  margin: var(--cep-sp-15) 0 0;
}
.etiqueta {
  padding: 2px var(--cep-sp-2);
  border: 1px solid var(--cep-line-fuerte);
  border-radius: var(--cep-r-pill);
  font-size: var(--cep-fs-xs);
  color: var(--cep-muted);
}
.etiqueta--aviso {
  border-color: var(--cep-rate);
  color: var(--cep-rate);
}

.oferta__precio {
  text-align: right;
}
.oferta__monto {
  margin: 0;
  font-family: var(--cep-font-display);
  font-size: var(--cep-fs-xl);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.oferta--mejor .oferta__monto {
  color: var(--cep-exito);
}
.oferta__normal {
  display: flex;
  align-items: baseline;
  justify-content: flex-end;
  gap: var(--cep-sp-15);
  margin: 2px 0 0;
  font-size: var(--cep-fs-xs);
}
.oferta__tachado {
  color: var(--cep-muted);
  text-decoration: line-through;
  text-decoration-color: var(--cep-alerta);
}
.oferta__rebaja {
  color: var(--cep-alerta);
  font-weight: 600;
}

.oferta__accion {
  grid-column: 1 / -1;
  justify-self: stretch;
}
@media (min-width: 560px) {
  .oferta__accion {
    grid-column: auto;
    justify-self: end;
  }
}
.oferta__sinstock {
  font-size: var(--cep-fs-xs);
  color: var(--cep-muted);
}

.oferta__tallas {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: var(--cep-sp-2) var(--cep-sp-3);
  flex-wrap: wrap;
  padding-top: var(--cep-sp-2);
  border-top: 1px dashed var(--cep-line-media);
}
.oferta__tallas-etiqueta,
.oferta__tallas-vacio {
  font-size: var(--cep-fs-2xs);
}
.oferta__tallas-etiqueta {
  color: var(--cep-muted);
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.oferta__tallas-lista {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cep-sp-1);
  margin: 0;
  padding: 0;
  list-style: none;
}
.talla {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: var(--cep-control-h-sm);
  min-height: var(--cep-sp-7);
  padding: 0 var(--cep-sp-2);
  background: var(--cep-wash);
  border: 1px solid var(--cep-line-media);
  border-radius: var(--cep-r-sm);
  color: var(--cep-ink);
  font-size: var(--cep-fs-xs);
}

.tiendas__vacio {
  margin: 0;
  padding: var(--cep-sp-6) 0;
  font-size: var(--cep-fs-sm);
}
.tiendas__mas {
  width: 100%;
  margin-top: var(--cep-sp-2);
  padding: var(--cep-sp-2) var(--cep-sp-3);
  font: inherit;
  font-size: var(--cep-fs-sm);
  color: var(--cep-ink);
  background: transparent;
  border: 1px dashed var(--cep-line-fuerte);
  border-radius: var(--cep-r-md);
  cursor: pointer;
}
.tiendas__mas:hover { background: var(--cep-sunken); }
.tiendas__mas:focus-visible { outline: 2px solid var(--cep-accent); outline-offset: 2px; }
.oferta__otras {
  grid-column: 1 / -1;
  border-top: 1px dashed var(--cep-line);
  padding-top: var(--cep-sp-2);
}
.otras__boton {
  padding: 0;
  font: inherit;
  font-size: var(--cep-fs-sm);
  color: var(--cep-ink);
  text-decoration: underline;
  text-underline-offset: 3px;
  background: none;
  border: 0;
  cursor: pointer;
}
.otras__boton:focus-visible { outline: 2px solid var(--cep-accent); outline-offset: 2px; }
.otras__lista {
  list-style: none;
  margin: var(--cep-sp-2) 0 0;
  padding: 0;
  display: grid;
  gap: var(--cep-sp-1);
  max-height: 22rem;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.otra {
  display: flex;
  align-items: center;
  gap: var(--cep-sp-3);
  padding: var(--cep-sp-1) var(--cep-sp-2);
  border-radius: var(--cep-r-md);
}
.otra:hover { background: var(--cep-sunken); }
.otra--agotada { opacity: 0.6; }
.otra__foto {
  width: 40px;
  height: 40px;
  flex: none;
  object-fit: contain;
  background: #fff;
  border: 1px solid var(--cep-line);
  border-radius: var(--cep-r-sm);
}
.otra__datos {
  flex: 1;
  min-width: 0;
  display: grid;
}
.otra__monto { font-size: var(--cep-fs-md); }
.otra__tallas {
  font-size: var(--cep-fs-xs);
  color: var(--cep-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.otra__ir {
  flex: none;
  font-size: var(--cep-fs-sm);
  color: var(--cep-ink);
  font-weight: 600;
  text-decoration: none;
  padding: var(--cep-sp-1) var(--cep-sp-2);
  border: 1px solid var(--cep-line-fuerte);
  border-radius: var(--cep-r-md);
}
.otra__ir:hover { background: var(--cep-ink); color: var(--cep-surface); }
.otra__ir:focus-visible { outline: 2px solid var(--cep-accent); outline-offset: 2px; }
</style>
