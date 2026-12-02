<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useColeccionStore } from '@/modules/cuenta/store/coleccion.store'
import { useComparadorStore } from '@/modules/comparador/store/comparador.store'
import { useOutfitStore } from '@/modules/outfits/store/outfit.store'
import ProductoCard from '@/modules/comparador/components/ProductoCard.vue'
import BaseButton from '@/shared/components/BaseButton.vue'
import BaseTicket from '@/shared/components/BaseTicket.vue'
import { PARTES } from '@/modules/outfits/data/partes'
import { precioMasBajo } from '@/shared/utils/precios'
import { slugProducto } from '@/shared/utils/slug'
const coleccion = useColeccionStore()
const catalogo = useComparadorStore()
const outfit = useOutfitStore()
const router = useRouter()
const limite = ref(24)
const productos = computed(() => catalogo.productos.filter(p => coleccion.deseados.includes(p.id)))
const ausentes = computed(() => coleccion.deseados.filter(id => !catalogo.productos.some(p => p.id === id)))
onMounted(() => Promise.all([coleccion.cargar(), catalogo.cargarProductos()]))
// Las prendas de un outfit guardado, en el orden de las capas (cabeza → calzado).
// Un vestido ocupa dos capas con el mismo id: se muestra una vez. Se resuelven
// contra el catálogo cargado, así la foto y el precio son los de hoy.
const clp = (x) => `$${x.toLocaleString('es-CL')}`
function prendasDe(datos) {
  const vistos = new Set()
  return PARTES.filter((p) => datos.seleccion?.[p.id] != null)
    .map((p) => ({ parte: p.nombre, id: String(datos.seleccion[p.id]) }))
    .filter((x) => !vistos.has(x.id) && vistos.add(x.id))
    .map((x) => {
      const producto = catalogo.productos.find((p) => String(p.id) === x.id)
      return { ...x, producto, oferta: producto ? precioMasBajo(producto, datos.tallaRopa ?? '') ?? precioMasBajo(producto) : null }
    })
}
function totalDe(prendas) {
  const conPrecio = prendas.filter((x) => x.oferta)
  return { monto: conPrecio.reduce((t, x) => t + x.oferta.precio, 0), faltan: prendas.length - conPrecio.length }
}
const outfits = computed(() =>
  coleccion.outfits.map((g) => {
    const prendas = prendasDe(g.datos)
    return { ...g, prendas, total: totalDe(prendas) }
  }),
)
function abrir(datos) {
  outfit.tallaRopa = datos.tallaRopa ?? ''
  outfit.tallaCalzado = datos.tallaCalzado ?? ''
  outfit.ponerOutfit(Object.fromEntries(Object.entries(datos.seleccion).map(([k, v]) => [k, String(v)])))
  router.push({ name: 'armar' })
}
</script>

<template>
  <section>
    <p class="eyebrow">Tu selección personal</p>
    <h1 class="display">Mi armario</h1>
    <p class="muted">Tus deseados y outfits guardados en tu cuenta. Los precios y el stock se actualizan al abrirlos.</p>
    <p v-if="coleccion.error || catalogo.error" role="alert">{{ coleccion.error || catalogo.error }}</p>
    <BaseButton v-if="coleccion.error" @click="coleccion.cargar()">Reintentar</BaseButton>
    <p v-if="!coleccion.cargado && !coleccion.error" role="status">Cargando tu armario…</p>
    <h2>Lista de deseados</h2>
    <p v-if="coleccion.cargado && !coleccion.deseados.length" class="muted">Guarda prendas con el corazón del catálogo.</p>
    <div class="coleccion-grid">
      <ProductoCard v-for="producto in productos.slice(0, limite)" :key="producto.id" :producto="producto" />
    </div>
    <BaseButton v-if="productos.length > limite" @click="limite += 24">Ver más deseados</BaseButton>
    <div v-if="!catalogo.cargando && !catalogo.error">
      <p v-for="id in ausentes" :key="id">Producto ya no disponible
        <BaseButton :disabled="coleccion.ocupado" @click="coleccion.alternar(id)">Quitar</BaseButton>
      </p>
    </div>
    <h2>Outfits guardados</h2>
    <p v-if="coleccion.cargado && !coleccion.outfits.length" class="muted">Arma una combinación y guárdala con un nombre.</p>
    <div class="coleccion-grid">
      <BaseTicket v-for="guardado in outfits" :key="guardado.id" columna>
        <div class="outfit__cabeza">
          <h3>{{ guardado.datos.nombre }}</h3>
          <span v-if="guardado.total.monto" class="outfit__total">
            <small class="muted">hoy desde</small> {{ clp(guardado.total.monto) }}
          </span>
        </div>
        <p class="muted outfit__meta">
          {{ guardado.prendas.length }} {{ guardado.prendas.length === 1 ? 'prenda' : 'prendas' }} ·
          {{ guardado.datos.tallaRopa ? `talla ${guardado.datos.tallaRopa}` : 'sin talla de ropa' }}
          <template v-if="guardado.datos.tallaCalzado"> · calzado {{ guardado.datos.tallaCalzado }}</template>
        </p>
        <ul class="prendas">
          <li v-for="x in guardado.prendas" :key="x.id" class="prenda" :class="{ ausente: !x.producto }">
            <RouterLink v-if="x.producto" class="prenda__foto"
              :to="{ name: 'producto-detalle', params: { slug: slugProducto(x.producto) } }">
              <img v-if="x.producto.imagen" :src="x.producto.imagen" :alt="x.producto.nombre" loading="lazy" />
            </RouterLink>
            <span v-else class="prenda__foto" aria-hidden="true"></span>
            <span class="prenda__texto">
              <small class="muted">{{ x.parte }}</small>
              <RouterLink v-if="x.producto" :to="{ name: 'producto-detalle', params: { slug: slugProducto(x.producto) } }">
                {{ x.producto.nombre }}
              </RouterLink>
              <span v-else-if="catalogo.cargando" class="muted">Cargando…</span>
              <span v-else class="muted">Ya no está en el catálogo</span>
            </span>
            <span class="prenda__precio mono">
              <template v-if="x.oferta">{{ clp(x.oferta.precio) }}</template>
              <template v-else-if="x.producto">agotado</template>
            </span>
          </li>
        </ul>
        <p v-if="guardado.total.faltan && !catalogo.cargando" class="muted outfit__nota">
          {{ guardado.total.faltan }} sin precio hoy: no suma al total.
        </p>
        <div class="outfit__acciones">
          <BaseButton :disabled="catalogo.cargando || !!catalogo.error" @click="abrir(guardado.datos)">Usar outfit</BaseButton>
          <BaseButton variante="texto" :disabled="coleccion.ocupado" @click="coleccion.quitarOutfit(guardado.id)">Eliminar</BaseButton>
        </div>
      </BaseTicket>
    </div>
  </section>
</template>

<style scoped>
.coleccion-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1.25rem; }
@media (min-width: 620px) { .coleccion-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (min-width: 1180px) { .coleccion-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
h2 { margin-top: 2.5rem; }
.outfit__cabeza { display: flex; justify-content: space-between; align-items: baseline; gap: 0.75rem; }
.outfit__cabeza h3 { margin: 0; }
.outfit__total { font-family: var(--cep-font-display); font-size: var(--cep-fs-lg); white-space: nowrap; font-variant-numeric: tabular-nums; }
.outfit__total small { font-family: var(--cep-font-sans); font-size: var(--cep-fs-xs); }
.outfit__meta { margin: 0.25rem 0 0.75rem; font-size: var(--cep-fs-sm); }
.prendas { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.5rem; }
.prenda { display: grid; grid-template-columns: 3rem minmax(0, 1fr) auto; align-items: center; gap: 0.75rem; font-size: var(--cep-fs-sm); }
.prenda__foto { width: 3rem; aspect-ratio: 1; border-radius: var(--cep-r-md); overflow: hidden; background: var(--cep-bg); border: 1px solid var(--cep-line); display: block; }
.prenda__foto img { width: 100%; height: 100%; object-fit: cover; display: block; }
.prenda__texto { display: grid; min-width: 0; line-height: 1.3; }
.prenda__texto small { font-size: var(--cep-fs-xs); }
.prenda__texto a { color: var(--cep-ink); text-decoration: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.prenda__texto a:hover { text-decoration: underline; }
.prenda__precio { white-space: nowrap; font-variant-numeric: tabular-nums; }
.prenda.ausente { opacity: 0.6; }
.outfit__nota { font-size: var(--cep-fs-xs); margin: 0.5rem 0 0; }
.outfit__acciones { display: flex; gap: 0.5rem; align-items: center; margin-top: auto; padding-top: 1rem; }
</style>
