<script setup>
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'

import { useComparadorStore } from '@/modules/comparador/store/comparador.store'
import { registrarVisita } from '@/modules/comparador/services/comparador.service'
import { rutaNoEncontrada } from '@/modules/comparador/routes'
import { formatearPrecio } from '@/shared/utils/formato'
import { maximoHistorico, minimoHistorico, precioMasBajo } from '@/shared/utils/precios'
import { slugProducto, slugProductoAnterior } from '@/shared/utils/slug'
import DetalleSkeleton from '@/modules/comparador/components/DetalleSkeleton.vue'
import EligeTuTienda from '@/modules/comparador/components/EligeTuTienda.vue'
import FichaCaracteristicas from '@/modules/comparador/components/FichaCaracteristicas.vue'
import GraficoPrecios from '@/modules/comparador/components/GraficoPrecios.vue'
import PrecioHabitual from '@/modules/comparador/components/PrecioHabitual.vue'
import { useTiendas } from '@/modules/comparador/composables/useTiendas'
import SelloDescuento from '@/modules/comparador/components/SelloDescuento.vue'
import AdSlot from '@/shared/components/AdSlot.vue'
import BaseButton from '@/shared/components/BaseButton.vue'
import MigasDePan from '@/shared/components/MigasDePan.vue'
import BaseTicket from '@/shared/components/BaseTicket.vue'
import PrendaArt from '@/shared/components/PrendaArt.vue'
import BotonDeseado from '@/modules/cuenta/components/BotonDeseado.vue'

const props = defineProps({
  slug: { type: String, required: true },
})

const store = useComparadorStore()
const router = useRouter()
const { producto, cargando, error } = storeToRefs(store)

// La URL del detalle usa el mismo slug canónico que Product Service V2, así
// que una entrada directa no necesita descargar el catálogo completo antes de
// pedir la ficha. El catálogo sólo se consulta como compatibilidad cuando el
// backend responde 404 y la URL podría tener la forma antigua `nombre-id`.
//
// Si el slug no corresponde a ningún producto, se va al 404 de verdad y no se
// pinta la ficha vacía. El motivo no es estético:
//
//   · el patrón `/producto/:slug` acepta CUALQUIER texto, así que hay
//     infinitas URLs válidas. Quedándose aquí, todas responden como página
//     buena: para Google eso es un «soft 404» y penaliza el sitio entero;
//   · la ruta del 404 lleva `meta.sinAnuncios`, y esta no. Pintando la ficha
//     vacía, el layout muestra igual su bloque de cierre — un anuncio en una
//     página sin contenido propio, que es lo que las políticas de AdSense
//     prohíben y puede costar la cuenta completa.
//
// Se usa `replace` y no `push` para que la URL mala no quede en el historial:
// el botón de atrás no debe devolver a una página que no existe.
async function cargarPorSlug(slug) {
  await store.cargarProducto(slug)

  if (store.error) return

  if (store.producto) {
    const canonico = slugProducto(store.producto)

    // También cubre la entrada numérica V2: el navegador sigue el 302 del
    // gateway, axios obtiene la ficha y la SPA deja visible la URL canónica.
    if (canonico !== slug) {
      router.replace({ name: 'producto-detalle', params: { slug: canonico } })
      return
    }

    avisarVisita(store.producto.id)
    return
  }

  if (store.productos.length === 0) await store.cargarProductos()

  // `cargarProductos` conserva el error en el store. Si también falla el
  // catálogo no hay evidencia para afirmar que el producto no existe.
  if (store.error && store.productos.length === 0) return

  const anterior = store.productos.find(
    (producto) => slugProductoAnterior(producto) === slug,
  )

  if (anterior) {
    router.replace({
      name: 'producto-detalle',
      params: { slug: slugProducto(anterior) },
    })
    return
  }

  router.replace(rutaNoEncontrada('producto', slug))
}

// Fecha en YYYY-MM-DD, suficiente para comparar el día, no la hora.
const hoy = () => new Date().toISOString().slice(0, 10)

async function avisarVisita(id) {
  const clave = `cep:visto:${id}`
  let diaAnterior

  try {
    diaAnterior = localStorage.getItem(clave)
  } catch {
    // Almacenamiento bloqueado (privado): se registra igual, sin recordar.
    registrarVisita(id)
    return
  }

  if (diaAnterior === hoy()) return

  try {
    await registrarVisita(id)
    localStorage.setItem(clave, hoy())
  } catch {
    // El contador no debe romper la visita: si el servicio falla, la ficha
    // sigue. No es un dato por el que valga una pantalla de error.
  }
}

watch(() => props.slug, cargarPorSlug, { immediate: true })

const masBarato = computed(() => precioMasBajo(producto.value))

// La franja del gráfico: el rango habitual de la oferta más barata que ya lo
// tenga (el mismo criterio que usa PrecioHabitual para el veredicto).
const { nombreTienda, colorTienda } = useTiendas()
const banda = computed(() => {
  const candidatas = (producto.value?.precios ?? []).filter(
    (o) => o.stock && o.habitual?.suficiente,
  )
  if (candidatas.length === 0) return null
  const o = candidatas.reduce((a, b) => (b.precio < a.precio ? b : a))
  return {
    piso: o.habitual.piso,
    techo: o.habitual.techo,
    color: colorTienda(o.tienda),
    nombre: nombreTienda(o.tienda),
  }
})

// Con una sola fuente de precio no hay comparación: la ficha deja de hablar de
// "la más barata" y de titular una tabla como "Precio por tienda".
const comparando = computed(() => (producto.value?.precios?.length ?? 0) > 1)

const tallasDisponibles = computed(() =>
  [...new Set(
    (producto.value?.precios ?? [])
      .filter((oferta) => oferta.stock)
      .flatMap((oferta) => oferta.tallas ?? []),
  )],
)

// La descripción va en la columna de las tiendas: una de 1.500 caracteres
// estiraba la ficha. Se muestran unas líneas y el resto a un clic.
const descripcionEntera = ref(false)
const descripcionLarga = computed(() => (producto.value?.descripcion?.length ?? 0) > 420)

const ofertasDisponibles = computed(
  () => (producto.value?.precios ?? []).filter((oferta) => oferta.stock).length,
)

// Todas las ofertas del modelo, una por color y tienda (30-11-2026). Los datos
// de ejemplo (USAR_MOCK) no traen `ofertas`: ahí se usan las consolidadas.
const ofertasDelModelo = computed(
  () => producto.value?.ofertas ?? producto.value?.precios ?? [],
)

// Más de una foto distinta = más de un color publicado. Entonces el «Desde» es
// el precio del modelo, no necesariamente el del color de la foto.
const variosColores = computed(
  () => new Set(ofertasDelModelo.value.map((o) => o.imagen).filter(Boolean)).size > 1,
)

// La marca no siempre viene (la API no la guarda). Sin este guard el eyebrow
// salía como " · Poleras", con el separador colgando al principio.
// Hueco de anuncio de la ficha: la columna del dinero es donde más tiempo se
// mira, así que es donde un anuncio vale algo sin estorbar la lectura.
const BLOQUE_FICHA = import.meta.env.VITE_ADSENSE_SLOT_FICHA ?? ''

const minimo = computed(() => minimoHistorico(producto.value))

// El máximo solo se muestra si es distinto del mínimo: con un único precio
// visto, "máximo $X" junto a "mínimo $X" no dice nada.
const maximo = computed(() => {
  const max = maximoHistorico(producto.value)
  return max && minimo.value && max.precio > minimo.value.precio ? max : null
})

// Cuánto se aparta el precio de hoy del mínimo que hemos visto nunca. Es el
// número que da sentido al sello: el descuento que declara la tienda compara
// contra su propia referencia, esto compara contra la realidad.
const sobreElMinimo = computed(() => {
  const hoy = masBarato.value
  const min = minimo.value

  if (!hoy || !min || min.precio <= 0) return null

  return ((hoy.precio - min.precio) / min.precio) * 100
})

const migas = computed(() => {
  const p = producto.value

  if (!p) return []

  const camino = [{ texto: 'Inicio', a: { name: 'inicio' } }]

  if (p.categoria) {
    camino.push({
      texto: p.categoria,
      a: { name: 'comparador', query: { categoria: p.categoria } },
    })
  }

  // El último sin enlace: es la página donde ya estás.
  camino.push({ texto: p.nombre })

  return camino
})

// Las specs pueden venir agrupadas (array) o planas (objeto): las dos formas
// cuentan como "tiene ficha".
const tieneFicha = computed(() => {
  const specs = producto.value?.specs

  if (Array.isArray(specs)) {
    return specs.some((g) => Object.keys(g?.filas ?? {}).length > 0)
  }

  return Object.keys(specs ?? {}).length > 0
})

const tieneDestacadas = computed(
  () => (producto.value?.destacadas?.length ?? 0) > 0,
)
const tieneJuicio = computed(
  () =>
    (producto.value?.pros?.length ?? 0) > 0 ||
    (producto.value?.contras?.length ?? 0) > 0,
)

// «Volver al catálogo» llevaba a la portada (`/`), no al catálogo: el texto y el
// destino no coincidían. Si se llegó desde otra pantalla de la app se vuelve de
// verdad (`router.back()`), que conserva los filtros, la página y el punto
// exacto del listado donde estaba la persona; si se entró directo por un
// enlace, se va al catálogo.
function volver() {
  if (window.history.state?.back) {
    router.back()
  } else {
    router.push({ name: 'comparador' })
  }
}

const subtitulo = computed(() =>
  [producto.value?.marca, producto.value?.categoria].filter(Boolean).join(' · '),
)

</script>

<template>
  <section class="detalle">
    <BaseButton variante="texto" @click="volver">← Volver al catálogo</BaseButton>

    <DetalleSkeleton v-if="cargando" />

    <div v-else-if="error" class="aviso aviso--error" role="alert">
      <p>{{ error }}</p>
      <BaseButton @click="cargarPorSlug(props.slug)">Reintentar</BaseButton>
    </div>

    <div v-else-if="!producto" class="aviso">
      <p class="aviso__titulo">Este producto ya no está</p>
      <p>Puede que la tienda lo haya retirado del catálogo.</p>
    </div>

    <template v-else>
      <MigasDePan :items="migas" />

      <!-- ——— titular editorial, a todo el ancho ——— -->
      <header class="ficha-head">
        <div class="ficha-head__texto">
          <p v-if="subtitulo" class="eyebrow">
            {{ subtitulo
            }}<template v-if="producto.codigo"> · {{ producto.codigo }}</template>
          </p>
          <h1 class="display ficha-head__titulo">{{ producto.nombre }}</h1>
        </div>
        <BotonDeseado :producto-id="producto.id" />
      </header>

      <div class="ficha-grid">
        <!-- ——— izquierda: la prenda, el precio y su historial ——— -->
        <div class="columna columna--principal">
          <div class="compra">
          <BaseTicket class="compra__imagen" :relleno="false">
            <div class="detalle__marco">
              <img
                v-if="producto.imagen"
                :src="producto.imagen"
                :alt="producto.nombre"
                class="detalle__foto"
                fetchpriority="high"
                decoding="async"
              />
              <PrendaArt v-else :alto="220" :fondo="false" />
            </div>
          </BaseTicket>

          <BaseTicket v-if="masBarato" class="compra__precio" columna>
            <div class="compra__fila">
              <div>
                <p class="mono precio__etiqueta">Desde</p>
                <p class="precio__monto">{{ formatearPrecio(masBarato.precio) }}</p>
              </div>
              <!-- El sello: de un vistazo dice si hoy es buen momento. -->
              <SelloDescuento :porcentaje="sobreElMinimo" />
            </div>

            <p v-if="variosColores" class="mono precio__nota">
              Precio del modelo: abajo está el color de cada oferta.
            </p>

            <dl class="datos">
              <div v-if="minimo" class="datos__par">
                <dt class="mono">Mínimo visto</dt>
                <dd class="mono datos__min">{{ formatearPrecio(minimo.precio) }}</dd>
              </div>
              <div v-if="maximo" class="datos__par">
                <dt class="mono">Máximo visto</dt>
                <dd class="mono datos__max">{{ formatearPrecio(maximo.precio) }}</dd>
              </div>
              <div class="datos__par">
                <dt class="mono">Disponible</dt>
                <dd class="mono">{{ ofertasDisponibles }} {{ ofertasDisponibles === 1 ? 'tienda' : 'tiendas' }}<template v-if="tallasDisponibles.length"> · {{ tallasDisponibles.length }} {{ tallasDisponibles.length === 1 ? 'talla' : 'tallas' }}</template></dd>
              </div>
            </dl>
          </BaseTicket>
          </div>

          <!-- Historial: sube a la izquierda para verse sin bajar hasta el final. -->
          <section class="panel">
            <h2 class="panel__titulo">Historial de precios</h2>
            <PrecioHabitual
              :ofertas="producto.precios ?? []"
              :historial="producto.historial ?? []"
            />
            <GraficoPrecios :historial="producto.historial ?? []" :banda="banda" />
          </section>
        </div>

        <!-- ——— derecha: dónde comprarla (lo que resuelve la visita) ——— -->
        <div class="columna columna--lateral">
          <EligeTuTienda :ofertas="ofertasDelModelo" :comparando="comparando" />

          <!-- La descripción va bajo las tiendas (02-12): a todo el ancho quedaba
               debajo de la lista y del historial, y casi no se veía. -->
          <section v-if="producto.descripcion" class="bloque">
            <h2 class="display bloque__titulo">Descripción</h2>
            <BaseTicket>
              <p class="bloque__parrafo" :class="{ 'bloque__parrafo--corto': descripcionLarga && !descripcionEntera }">
                {{ producto.descripcion }}
              </p>
              <button
                v-if="descripcionLarga"
                type="button"
                class="leer-mas mono"
                :aria-expanded="descripcionEntera"
                @click="descripcionEntera = !descripcionEntera"
              >
                {{ descripcionEntera ? 'Leer menos' : 'Leer más' }}
              </button>
            </BaseTicket>
          </section>
        </div>
      </div>

      <!-- ——— contenido largo, a todo el ancho y en dos columnas ——— -->
      <div class="ficha-extra">
        <section v-if="tieneFicha" class="bloque">
          <h2 class="display bloque__titulo">Características</h2>
          <FichaCaracteristicas :specs="producto.specs" />
        </section>

        <section v-if="tieneDestacadas" class="bloque">
          <h2 class="display bloque__titulo">Lo que hay que saber</h2>
          <BaseTicket>
            <ul class="destacadas">
              <li v-for="(x, i) in producto.destacadas" :key="i">{{ x }}</li>
            </ul>
          </BaseTicket>
        </section>

        <section v-if="tieneJuicio" class="bloque">
          <h2 class="display bloque__titulo">A favor y en contra</h2>
          <BaseTicket>
            <div class="juicio">
              <div v-if="producto.pros?.length">
                <p class="eyebrow juicio__pros">A favor</p>
                <ul class="juicio__lista juicio__lista--pros">
                  <li v-for="(x, i) in producto.pros" :key="i">{{ x }}</li>
                </ul>
              </div>

              <div v-if="producto.contras?.length">
                <p class="eyebrow juicio__contras">En contra</p>
                <ul class="juicio__lista juicio__lista--contras">
                  <li v-for="(x, i) in producto.contras" :key="i">{{ x }}</li>
                </ul>
              </div>
            </div>
          </BaseTicket>
        </section>

        <AdSlot :bloque="BLOQUE_FICHA" :alto="96" class="detalle__anuncio" />
      </div>
    </template>
  </section>
</template>

<style scoped>
/* ——— cabecera: la prenda y su sello ——— */
.cabecera {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--cep-sp-5);
  align-items: center;
  margin: var(--cep-sp-4) 0 var(--cep-sp-7);
}
@media (min-width: 560px) {
  .cabecera {
    grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr);
  }
}
.cabecera__titulo {
  margin: 0 0 var(--cep-sp-3);
  font-size: var(--cep-fs-2xl);
}
/* El botón quedaba pegado al "Desde" del precio. Se separa aquí y no en
   BotonDeseado, que también va dentro de las tarjetas. */
.cabecera__acciones {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--cep-sp-2);
  margin-bottom: var(--cep-sp-6);
}
.cabecera__resumen {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--cep-sp-4);
  flex-wrap: wrap;
}
.cabecera__etiqueta {
  margin: 0;
  font-size: var(--cep-fs-xs);
  color: var(--cep-muted);
}
.cabecera__monto {
  margin: 0;
  font-family: var(--cep-font-display);
  font-size: var(--cep-fs-3xl);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}
.cabecera__aviso {
  margin: var(--cep-sp-15) 0 0;
  font-size: var(--cep-fs-xs);
  color: var(--cep-muted);
}
.cabecera__minimo {
  margin: var(--cep-sp-15) 0 0;
  font-size: var(--cep-fs-xs);
  color: var(--cep-exito);
}
.cabecera__maximo {
  margin: var(--cep-sp-1, 4px) 0 0;
  font-size: var(--cep-fs-xs);
  color: var(--cep-alerta);
}
.cabecera__disponibilidad {
  margin: var(--cep-sp-2) 0 0;
  color: var(--cep-muted);
  font-size: var(--cep-fs-xs);
}
@media (min-width: 560px) {
  .cabecera__texto {
    padding-left: var(--cep-sp-6);
    border-left: 1px dashed var(--cep-line-media);
  }
}
/* ——— rework editorial: titular a todo el ancho + dos columnas ——— */
.ficha-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--cep-sp-4);
  margin: var(--cep-sp-5) 0 var(--cep-sp-6);
}
.ficha-head__titulo {
  margin: var(--cep-sp-1) 0 0;
  font-size: var(--cep-fs-3xl);
  line-height: 1.05;
  letter-spacing: -0.01em;
}
.ficha-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--cep-sp-6);
}
@media (min-width: 860px) {
  .ficha-grid {
    /* La principal más ancha: ahí va el gráfico, que con 0.82fr quedaba chico
       y no se distinguía. Las tiendas caben en la lateral (02-12). */
    grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
    gap: var(--cep-sp-8);
    align-items: start;
  }
}
.columna {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: var(--cep-sp-5);
}
.columna > .panel {
  margin: 0;
}
.columna .bloque {
  margin: 0;
}
/* Foto y precio lado a lado: el historial sube a la primera pantalla. */
.compra {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--cep-sp-5);
  align-items: start;
}
@media (min-width: 560px) {
  .compra {
    grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
  }
}
.compra__fila {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--cep-sp-4);
}
.precio__etiqueta {
  margin: 0;
  font-size: var(--cep-fs-xs);
  color: var(--cep-muted);
}
.precio__monto {
  margin: var(--cep-sp-05) 0 0;
  font-family: var(--cep-font-display);
  font-size: var(--cep-fs-4xl);
  font-weight: 600;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.precio__nota {
  margin: var(--cep-sp-3) 0 0;
  font-size: var(--cep-fs-xs);
  color: var(--cep-muted);
}
.datos {
  margin: var(--cep-sp-4) 0 0;
  padding: var(--cep-sp-3) 0 0;
  border-top: 1px solid var(--cep-line);
  display: flex;
  flex-direction: column;
  gap: var(--cep-sp-2);
}
.datos__par {
  display: flex;
  justify-content: space-between;
  gap: var(--cep-sp-3);
  font-size: var(--cep-fs-xs);
}
.datos__par dt {
  color: var(--cep-muted);
}
.datos__par dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
.datos__min {
  color: var(--cep-exito);
}
.datos__max {
  color: var(--cep-alerta);
}
/* Contenido largo (características, descripción, pros/contras) a todo el ancho,
   en dos columnas para no dejar líneas de texto larguísimas ni huecos. */
.ficha-extra {
  margin-top: var(--cep-sp-8);
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--cep-sp-6);
}
@media (min-width: 860px) {
  .ficha-extra {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    align-items: start;
  }
}
.ficha-extra .bloque {
  margin-top: 0;
}
.ficha-extra .detalle__anuncio {
  grid-column: 1 / -1;
}

.detalle__anuncio {
  margin-top: var(--cep-sp-10);
}

/* ——— bloques de la ficha ——— */
.bloque {
  margin-top: var(--cep-sp-8);
}
.bloque__titulo {
  margin: 0 0 var(--cep-sp-3);
  font-size: var(--cep-fs-xl);
}
.bloque__parrafo {
  margin: 0;
  font-size: var(--cep-fs-base);
  line-height: var(--cep-lh-normal);
}

.destacadas {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--cep-sp-25);
}
.destacadas li {
  display: flex;
  gap: var(--cep-sp-2);
  font-size: var(--cep-fs-base);
  line-height: var(--cep-lh-snug);
}
.destacadas li::before {
  content: '·';
  color: var(--cep-accent);
  font-weight: 700;
}


/* Tres columnas en escritorio; en pantallas medias el dinero pasa debajo de la
   prenda y la ficha ocupa el ancho, que se lee mejor que tres tiras estrechas. */

.detalle__marco {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--cep-sp-25);
  min-height: 280px;
}
.detalle__foto {
  width: 100%;
  height: 280px;
  /* `contain` y no `cover`: las fotos de ropa suelen ser verticales y con
     `cover` un vestido o un pantalón salía sin los pies o sin el cuello. */
  object-fit: contain;
  border-radius: var(--cep-r-xs);
}
/* En móvil lo que decide la visita es el precio, y con 280px de foto más la
   cabecera quedaba justo por debajo del pliegue: había que bajar para saber
   cuánto cuesta. Con la foto más baja el precio entra en la primera pantalla. */
@media (max-width: 559px) {
  .detalle__marco {
    min-height: 200px;
  }
  .detalle__foto {
    height: 200px;
  }
}
.detalle__nota {
  margin: var(--cep-sp-2) 0 0;
  font-size: var(--cep-fs-2xs);
}


/* ——— ficha técnica ——— */

/* ——— a favor / en contra ——— */
.juicio {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--cep-sp-4);
}
@media (min-width: 560px) {
  .juicio {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  }
}
.juicio__pros {
  color: var(--cep-exito);
}
.juicio__contras {
  color: var(--cep-alerta);
}
.juicio__lista {
  list-style: none;
  margin: var(--cep-sp-2) 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--cep-sp-2);
}
.juicio__lista li {
  display: flex;
  gap: var(--cep-sp-2);
  font-size: var(--cep-fs-sm);
  line-height: var(--cep-lh-snug);
}
.juicio__lista--pros li::before {
  content: '+';
  color: var(--cep-exito);
  font-weight: 700;
}
.juicio__lista--contras li::before {
  content: '–';
  color: var(--cep-alerta);
  font-weight: 700;
}

.panel {
  margin: var(--cep-sp-8) 0 var(--cep-sp-6);
  padding: var(--cep-sp-5);
  background: var(--cep-surface);
  border: 1px solid var(--cep-line);
  border-radius: var(--cep-r-lg);
  box-shadow: var(--cep-shadow-1);
}
.panel__titulo {
  margin: 0 0 var(--cep-sp-3);
  font-family: var(--cep-font-display);
  font-size: var(--cep-fs-lg);
  letter-spacing: 0.06em;
}
.panel__vacio {
  margin: 0;
  color: var(--cep-muted);
}

.aviso {
  padding: var(--cep-sp-16) var(--cep-sp-5);
  text-align: center;
  color: var(--cep-muted);
}
.aviso__titulo {
  margin: 0 0 var(--cep-sp-1);
  font-size: var(--cep-fs-lg);
  font-weight: 600;
  color: var(--cep-ink);
}
.aviso--error {
  color: var(--cep-alerta);
}
.aviso--error p {
  margin-bottom: var(--cep-sp-4);
}
.bloque__parrafo--corto {
  display: -webkit-box;
  -webkit-line-clamp: 7;
  line-clamp: 7;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.leer-mas {
  margin-top: var(--cep-sp-2);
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
.leer-mas:focus-visible { outline: 2px solid var(--cep-accent); outline-offset: 2px; }
</style>
