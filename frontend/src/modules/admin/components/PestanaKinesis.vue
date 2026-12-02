<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import MapaFlujo from '@/modules/admin/components/MapaFlujo.vue'
import ResumenDlq from '@/modules/admin/components/ResumenDlq.vue'
import { TIENDAS_CONOCIDAS, nombreLegible } from '@/modules/comparador/data/tiendas'
import * as api from '@/modules/admin/services/mensajeria.service'
import { PANELES, enlaceGrafana } from '@/modules/admin/data/grafana'

// Flujo 3: cada precio que lee el scraper, por el stream de Kinesis, hasta el
// historial y el «precio habitual» de la ficha. El mapa lleva los contadores
// en vivo (qué tan al día va el lector, cuánto guardó); abajo, lo que salió de
// ahí: los precios que cambiaron y los que se salieron de lo habitual.
const props = defineProps({
  colas: { type: Array, default: () => [] },
  ocupado: { type: Boolean, default: false },
})
defineEmits(['redrive'])

const datos = ref(null)
const error = ref('')
async function cargar() {
  try {
    datos.value = await api.verKinesis(8)
    error.value = ''
  } catch (e) {
    error.value = api.leerError(e).mensaje
  }
}
let reloj = null
onMounted(() => {
  cargar()
  reloj = setInterval(() => document.visibilityState === 'visible' && cargar(), 30000)
})
onBeforeUnmount(() => clearInterval(reloj))

const tienda = (id) => TIENDAS_CONOCIDAS[id]?.nombre ?? nombreLegible(id)
const n = (x) => (x ?? 0).toLocaleString('es-CL')
const clp = (x) => `$${Number(x).toLocaleString('es-CL')}`
const variacion = (c) => Math.round((100 * (c.precio - c.anterior)) / c.anterior)
function haceCuanto(f) {
  if (!f) return '—'
  const min = Math.round((Date.now() - new Date(f).getTime()) / 60000)
  if (min < 1) return 'recién'
  if (min < 60) return `hace ${min} min`
  const h = Math.round(min / 60)
  return h < 48 ? `hace ${h} h` : `hace ${Math.round(h / 24)} días`
}

// Un salto de 100% o más entre dos lecturas rara vez es una oferta real: suele
// ser el scraper leyendo otro precio (el de lista, el de otra talla). Se marca
// para abrir la ficha y compararla con la tienda.
const SALTO_RARO = 100
const raro = (c) => Math.abs(variacion(c)) >= SALTO_RARO
const atrasoEnGrafana = enlaceGrafana({ panel: PANELES.kinesisAtraso })
const entranEnGrafana = enlaceGrafana({ panel: PANELES.kinesisEntran })

const dlq = computed(() => props.colas.find((c) => c.nombre === 'cep-precios-dlq'))
const s = computed(() => datos.value?.stream ?? {})
const k = computed(() => datos.value?.contadores ?? {})
const marcador = computed(() => datos.value?.checkpoints?.[0]?.actualizadoEn ?? null)
const leyendo = computed(() => (k.value.procesadosUltimaHora ?? 0) > 0)

const nodos = computed(() => [
  { id: 'scraper', col: 1, fila: 1, tipo: 'servicio', titulo: 'Scraper', tecnico: 'precio.capturado' },
  {
    id: 'stream', col: 3, fila: 1, tipo: 'stream', titulo: 'cep-precios', tecnico: `${s.value.shards ?? '·'} shard · guarda ${s.value.retencionHoras ?? '·'} h`,
    insignia: { texto: s.value.estado ?? 'sin datos', alerta: s.value.estado !== 'ACTIVE' },
  },
  {
    id: 'lector', col: 5, fila: 1, tipo: 'servicio', titulo: 'Lector', tecnico: 'product-service',
    cifra: n(k.value.procesadosUltimaHora), etiqueta: 'en la última hora',
    insignia: dlq.value ? { texto: `DLQ ${n(dlq.value.mensajesVisibles)}`, alerta: dlq.value.mensajesVisibles > 0 } : undefined,
    estado: leyendo.value ? 'activa' : undefined,
  },
  { id: 'historial', col: 7, fila: 1, tipo: 'destino', titulo: 'Historial', tecnico: 'ObservacionesPrecio', cifra: n(k.value.lecturasGuardadas), etiqueta: 'lecturas' },
  { id: 'ficha', col: 9, fila: 1, tipo: 'destino', titulo: 'Precio habitual', tecnico: `rango con ${k.value.muestrasMinimas ?? 5}+ lecturas`, cifra: n(k.value.ofertasConRango), etiqueta: `de ${n(k.value.ofertasConHistorial)} ofertas` },
])
const aristas = computed(() => [
  { de: 'scraper', a: 'stream', etiqueta: 'tienda#producto', estado: leyendo.value ? 'activa' : undefined },
  { de: 'stream', a: 'lector', etiqueta: `marcador ${haceCuanto(marcador.value)}`, estado: leyendo.value ? 'activa' : undefined },
  { de: 'lector', a: 'historial' },
  { de: 'historial', a: 'ficha' },
])
</script>

<template>
  <div class="vista">
    <div class="uso">
      <p>
        Comprueba que el lector va al día y revisa qué precios se movieron. Un salto marcado <b>revisar</b> suele
        ser un error de lectura del scraper: ábrelo y compáralo con la tienda.
      </p>
      <span class="enlaces mono">
        <a :href="atrasoEnGrafana" target="_blank" rel="noopener">Atraso del lector ↗</a>
        <a :href="entranEnGrafana" target="_blank" rel="noopener">Precios que entran ↗</a>
      </span>
    </div>
    <MapaFlujo :nodos="nodos" :aristas="aristas" plantilla="minmax(0,1fr) 7.5rem minmax(0,1fr) 7.5rem minmax(0,1fr) 2.5rem minmax(0,1fr) 2.5rem minmax(0,1fr)" />
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <ResumenDlq v-if="dlq?.mensajesVisibles" :cola="dlq" :ocupado="ocupado" @redrive="$emit('redrive', $event)" />

    <div v-if="datos" class="listas">
      <section class="lista">
        <h3>Precios que cambiaron</h3>
        <p class="muted">Cada lectura contra la anterior de la misma oferta, últimas 72 h.</p>
        <p v-if="!datos.cambios.length" class="muted vacio">Ningún precio cambió en las últimas 72 h.</p>
        <ul v-else>
          <li v-for="c in datos.cambios" :key="c.store + c.externalId + c.capturadoEn">
            <span class="nombre">
              <RouterLink v-if="c.slug" :to="`/producto/${c.slug}`">{{ c.nombre }}</RouterLink>
              <code v-else>{{ c.externalId }}</code>
              <small class="muted">{{ tienda(c.store) }} · {{ haceCuanto(c.capturadoEn) }}</small>
            </span>
            <span class="precios mono"><s>{{ clp(c.anterior) }}</s> {{ clp(c.precio) }}</span>
            <span class="pct mono" :class="c.precio < c.anterior ? 'baja' : 'sube'">
              {{ c.precio < c.anterior ? '▼' : '▲' }} {{ Math.abs(variacion(c)) }}%
            </span>
            <span class="marca-raro mono" :class="{ visible: raro(c) }" :aria-hidden="!raro(c)">revisar</span>
          </li>
        </ul>
      </section>

      <section class="lista">
        <h3>Fuera de lo habitual</h3>
        <p class="muted">El precio de hoy contra su rango habitual: lo mismo que la ficha muestra como barato o caro.</p>
        <p v-if="!datos.fueraDeRango.length" class="muted vacio">Todo está dentro de lo habitual.</p>
        <ul v-else>
          <li v-for="f in datos.fueraDeRango" :key="f.store + f.externalId">
            <span class="nombre">
              <RouterLink v-if="f.slug" :to="`/producto/${f.slug}`">{{ f.nombre }}</RouterLink>
              <code v-else>{{ f.externalId }}</code>
              <small class="muted">{{ tienda(f.store) }} · suele {{ clp(f.piso) }}–{{ clp(f.techo) }}</small>
            </span>
            <span class="precios mono">{{ clp(f.precio) }}</span>
            <span class="pct mono" :class="f.ubicacion === 'bajo' ? 'baja' : 'sube'">
              {{ f.ubicacion === 'bajo' ? '▼' : '▲' }} {{ f.desvioPct }}%
            </span>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.listas { display: grid; gap: var(--cep-sp-6); grid-template-columns: minmax(0, 1fr); margin-top: var(--cep-sp-8); }
@media (min-width: 1024px) { .listas { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.lista h3 { margin: 0; }
.lista > p { margin: var(--cep-sp-1) 0 var(--cep-sp-3); font-size: var(--cep-fs-sm); }
.lista ul { list-style: none; margin: 0; padding: 0; border: 1px solid var(--cep-line); border-radius: var(--cep-r-lg); background: var(--cep-surface); overflow: hidden; }
.lista li { display: flex; align-items: center; gap: var(--cep-sp-3); padding: var(--cep-sp-2) var(--cep-sp-3); border-bottom: 1px solid var(--cep-line); font-size: var(--cep-fs-sm); }
.lista li:last-child { border-bottom: 0; }
.nombre { flex: 1; min-width: 0; display: grid; }
.nombre a { color: var(--cep-ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nombre small { font-size: var(--cep-fs-xs); }
.precios { white-space: nowrap; font-variant-numeric: tabular-nums; }
.precios s { color: var(--cep-muted); margin-right: var(--cep-sp-1); }
.pct { min-width: 4.2rem; text-align: right; font-weight: 600; }
.baja { color: var(--cep-exito); }
.sube { color: var(--cep-alerta); }
.vacio { padding: var(--cep-sp-4); border: 1px dashed var(--cep-line); border-radius: var(--cep-r-lg); }
.error { color: var(--cep-alerta); }
.uso { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: var(--cep-sp-2) var(--cep-sp-6); margin-bottom: var(--cep-sp-4); }
.uso p { margin: 0; max-width: 80ch; font-size: var(--cep-fs-sm); color: var(--cep-muted); }
.uso b { color: var(--cep-alerta); font-weight: 600; }
.enlaces { display: flex; gap: var(--cep-sp-4); font-size: var(--cep-fs-sm); }
.enlaces a { color: var(--cep-ink); text-underline-offset: 3px; white-space: nowrap; }
.marca-raro { visibility: hidden; font-size: var(--cep-fs-xs); padding: 0 var(--cep-sp-2); border: 1px solid var(--cep-alerta); border-radius: var(--cep-r-pill); color: var(--cep-alerta); }
.marca-raro.visible { visibility: visible; }
code { font-family: var(--cep-font-mono); font-size: var(--cep-fs-xs); }
</style>
