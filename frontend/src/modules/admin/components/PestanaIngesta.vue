<script setup>
import { computed, onMounted, ref } from 'vue'
import MapaFlujo from '@/modules/admin/components/MapaFlujo.vue'
import ResumenDlq from '@/modules/admin/components/ResumenDlq.vue'
import { TIENDAS_CONOCIDAS, nombreLegible } from '@/modules/comparador/data/tiendas'
import * as api from '@/modules/admin/services/mensajeria.service'

// Flujo 1: de la tienda al catálogo. Arriba el mapa con lo que hay en la cola
// ahora; abajo lo que de verdad se pregunta un admin: ¿el último barrido de
// cada tienda funcionó? Cuántas ofertas guardó, cuántos precios leyó Kinesis y
// cuántos cambios salieron, por tienda, con su número de seguimiento.
const props = defineProps({
  colas: { type: Array, default: () => [] },
  ocupado: { type: Boolean, default: false },
})
defineEmits(['redrive'])

const cola = computed(() => props.colas.find((c) => c.nombre === 'cep-ofertas-crudas'))
const dlq = computed(() => props.colas.find((c) => c.nombre === 'cep-ofertas-crudas-dlq'))
const tienda = (id) => TIENDAS_CONOCIDAS[id]?.nombre ?? nombreLegible(id)
const n = (x) => (x ?? 0).toLocaleString('es-CL')

// ── El último barrido de cada tienda ───────────────────────────────────────
const barridos = ref([])
const cargando = ref(false)
const error = ref('')
const abierto = ref(null)
const copiado = ref(null)

async function cargar() {
  cargando.value = true
  try {
    const lista = await api.listarBarridos(30)
    const ultimos = new Map()
    for (const b of lista) {
      const previo = ultimos.get(b.tienda)
      if (!previo || new Date(b.inicio) > new Date(previo.inicio)) ultimos.set(b.tienda, b)
    }
    const trazas = await Promise.all(
      [...ultimos.values()].map((b) => api.verTraza(b.correlationId).then((t) => ({ ...b, traza: t })).catch(() => ({ ...b, traza: null }))),
    )
    barridos.value = trazas.sort((a, b) => tienda(a.tienda).localeCompare(tienda(b.tienda)))
    error.value = ''
  } catch (e) {
    error.value = api.leerError(e).mensaje
  } finally {
    cargando.value = false
  }
}
onMounted(cargar)

const etapa = (b, nombre) => b.traza?.etapas?.find((e) => e.etapa === nombre)?.cantidad ?? 0
const fin = (b) => {
  const fechas = (b.traza?.etapas ?? []).map((e) => e.ultimaVez).filter(Boolean).sort()
  return fechas.at(-1) ?? null
}
const duracion = (b) => {
  const f = fin(b)
  if (!f || !b.inicio) return ''
  const min = Math.round((new Date(f) - new Date(b.inicio)) / 60000)
  return min < 1 ? '< 1 min' : `${min} min`
}
const hora = (iso) =>
  iso ? new Intl.DateTimeFormat('es-CL', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso)) : '—'
const estadoDe = (b) => (etapa(b, 'oferta-guardada') > 0 ? 'ok' : 'vacio')

const guardadas = computed(() => barridos.value.reduce((s, b) => s + etapa(b, 'oferta-guardada'), 0))
const ultimo = computed(() => barridos.value.map((b) => b.inicio).sort().at(-1))

async function copiar(id) {
  try {
    await navigator.clipboard.writeText(`docker compose logs --no-log-prefix | grep '${id}'`)
    copiado.value = id
    setTimeout(() => (copiado.value = null), 1500)
  } catch {
    copiado.value = null
  }
}

// ── El mapa ────────────────────────────────────────────────────────────────
const nodos = computed(() => {
  const c = cola.value
  const d = dlq.value
  const enCola = (c?.mensajesVisibles ?? 0) + (c?.mensajesEnVuelo ?? 0)
  return [
    { id: 'scraper', col: 1, fila: 1, tipo: 'servicio', titulo: 'Scraper', tecnico: 'scraper-service', cifra: barridos.value.length || '·', etiqueta: 'tiendas' },
    { id: 'gateway', col: 3, fila: 1, tipo: 'servicio', titulo: 'API Gateway', tecnico: 'POST /ingesta' },
    {
      id: 'cola', col: 5, fila: 1, tipo: 'cola', titulo: 'Ofertas recién capturadas', tecnico: 'cep-ofertas-crudas',
      cifra: n(enCola), etiqueta: enCola === 1 ? 'en cola' : 'en cola', estado: enCola ? 'activa' : undefined,
      insignia: d ? { texto: `DLQ ${n(d.mensajesVisibles)}`, alerta: d.mensajesVisibles > 0 } : undefined,
    },
    { id: 'product', col: 7, fila: 1, tipo: 'servicio', titulo: 'Catálogo', tecnico: 'product-service' },
    { id: 'base', col: 9, fila: 1, tipo: 'destino', titulo: 'Base de datos', tecnico: 'PostgreSQL', cifra: n(guardadas.value), etiqueta: 'ofertas en el último barrido' },
  ]
})
const aristas = computed(() => {
  const activa = ((cola.value?.mensajesVisibles ?? 0) + (cola.value?.mensajesEnVuelo ?? 0)) > 0 ? 'activa' : undefined
  return [
    { de: 'scraper', a: 'gateway', etiqueta: 'oferta.capturada', estado: activa },
    { de: 'gateway', a: 'cola', estado: activa },
    { de: 'cola', a: 'product', etiqueta: 'lee y confirma (ACK)', estado: activa },
    { de: 'product', a: 'base', estado: activa },
  ]
})
</script>

<template>
  <div class="vista">
    <MapaFlujo :nodos="nodos" :aristas="aristas" plantilla="minmax(0,1fr) 7.5rem minmax(0,1fr) 2.5rem minmax(0,1fr) 7.5rem minmax(0,1fr) 2.5rem minmax(0,1fr)" />

    <ResumenDlq v-if="dlq?.mensajesVisibles" :cola="dlq" :ocupado="ocupado" @redrive="$emit('redrive', $event)" />

    <section class="bloque">
      <header class="bloque__cabeza">
        <div>
          <h3>Último barrido de cada tienda</h3>
          <p class="muted">El timer barre las 7 tiendas cada 3 horas. Último: {{ hora(ultimo) }}</p>
        </div>
        <button type="button" class="enlace mono" :disabled="cargando" @click="cargar">
          {{ cargando ? 'Actualizando…' : 'Actualizar' }}
        </button>
      </header>
      <p v-if="error" role="alert" class="error">{{ error }}</p>

      <table v-else class="tabla">
        <thead>
          <tr>
            <th>Tienda</th>
            <th>Empezó</th>
            <th class="num">Ofertas guardadas</th>
            <th class="num">Precios a Kinesis</th>
            <th class="num">Cambios publicados</th>
            <th class="num">Duró</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <template v-for="b in barridos" :key="b.correlationId">
            <tr :class="estadoDe(b)" @click="abierto = abierto === b.correlationId ? null : b.correlationId">
              <td><span class="punto" :class="estadoDe(b)" />{{ tienda(b.tienda) }}</td>
              <td class="mono">{{ hora(b.inicio) }}</td>
              <td class="num">{{ n(etapa(b, 'oferta-guardada')) }}</td>
              <td class="num">{{ n(etapa(b, 'precio-procesado')) }}</td>
              <td class="num">{{ n(etapa(b, 'cambio-publicado')) }}</td>
              <td class="num mono">{{ duracion(b) }}</td>
              <td class="num"><button type="button" class="enlace mono" :aria-expanded="abierto === b.correlationId">
                {{ abierto === b.correlationId ? 'Cerrar' : 'Rastrear' }}</button></td>
            </tr>
            <tr v-if="abierto === b.correlationId" class="detalle">
              <td colspan="7">
                <span class="muted">Número de seguimiento</span> <code>{{ b.correlationId }}</code>
                <span class="muted"> · viaja en cada mensaje (SQS, Kinesis y SNS). Para verlo en los logs de la EC2:</span>
                <div class="comando">
                  <code>docker compose logs --no-log-prefix | grep '{{ b.correlationId }}'</code>
                  <button type="button" class="enlace mono" @click.stop="copiar(b.correlationId)">
                    {{ copiado === b.correlationId ? 'Copiado' : 'Copiar' }}
                  </button>
                </div>
              </td>
            </tr>
          </template>
          <tr v-if="!barridos.length && !cargando"><td colspan="7" class="muted">Todavía no hay barridos registrados.</td></tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.bloque { margin-top: var(--cep-sp-8); }
.bloque__cabeza { display: flex; justify-content: space-between; align-items: flex-end; gap: var(--cep-sp-3); margin-bottom: var(--cep-sp-3); }
.bloque__cabeza h3 { margin: 0; }
.bloque__cabeza p { margin: var(--cep-sp-1) 0 0; font-size: var(--cep-fs-sm); }
.enlace { padding: 0; font: inherit; font-size: var(--cep-fs-sm); color: var(--cep-ink); text-decoration: underline; text-underline-offset: 3px; background: none; border: 0; cursor: pointer; }
.enlace:disabled { opacity: 0.5; cursor: default; }
.tabla { width: 100%; border-collapse: collapse; font-size: var(--cep-fs-sm); background: var(--cep-surface); border: 1px solid var(--cep-line); border-radius: var(--cep-r-lg); overflow: hidden; }
.tabla th { text-align: left; font-weight: 600; font-size: var(--cep-fs-xs); text-transform: uppercase; letter-spacing: 0.04em; color: var(--cep-muted); padding: var(--cep-sp-2) var(--cep-sp-3); border-bottom: 1px solid var(--cep-line); }
.tabla td { padding: var(--cep-sp-2) var(--cep-sp-3); border-bottom: 1px solid var(--cep-line); }
.tabla tbody tr:not(.detalle) { cursor: pointer; }
.tabla tbody tr:not(.detalle):hover { background: var(--cep-sunken); }
.tabla tr.vacio td { color: var(--cep-muted); }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.punto { display: inline-block; width: 0.5rem; height: 0.5rem; border-radius: 50%; margin-right: var(--cep-sp-2); }
.punto.ok { background: var(--cep-exito); }
.punto.vacio { background: var(--cep-line-fuerte); }
.detalle td { background: var(--cep-sunken); }
.comando { display: flex; justify-content: space-between; align-items: center; gap: var(--cep-sp-3); margin-top: var(--cep-sp-2); padding: var(--cep-sp-2) var(--cep-sp-3); background: var(--cep-surface); border-radius: var(--cep-r-md); }
code { font-family: var(--cep-font-mono); font-size: var(--cep-fs-xs); overflow-wrap: anywhere; }
.error { color: var(--cep-alerta); }
</style>
