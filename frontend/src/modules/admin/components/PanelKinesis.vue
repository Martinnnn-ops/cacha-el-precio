<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import BaseButton from '@/shared/components/BaseButton.vue'
import * as api from '@/modules/admin/services/mensajeria.service'
import { TIENDAS_CONOCIDAS, nombreLegible } from '@/modules/comparador/data/tiendas'

const tienda = (id) => TIENDAS_CONOCIDAS[id]?.nombre ?? nombreLegible(id)

// El flujo 3 en vivo: el stream cep-precios según AWS, el marcador (checkpoint)
// del lector y lo que salió de ahí. Responde lo que se pregunta en la demo:
// «¿Kinesis ve cuando un precio cambia?». Sí: guarda cada lectura, así que se
// puede comparar con la anterior (cambios) y con su rango habitual (fuera de
// rango). Lo arma product-service (/internal/kinesis) y lo publica el gateway.

const datos = ref(null)
const error = ref('')
const cargando = ref(false)

async function cargar() {
  cargando.value = true
  try {
    datos.value = await api.verKinesis()
    error.value = ''
  } catch (e) {
    error.value = api.leerError(e).mensaje
  } finally {
    cargando.value = false
  }
}

let reloj = null
onMounted(() => {
  cargar()
  reloj = setInterval(() => document.visibilityState === 'visible' && cargar(), 30000)
})
onBeforeUnmount(() => clearInterval(reloj))

const clp = (n) => `$${Number(n).toLocaleString('es-CL')}`
const fecha = (f) => (f ? new Date(f).toLocaleString('es-CL', { dateStyle: 'short', timeStyle: 'short' }) : '—')

function haceCuanto(f) {
  if (!f) return '—'
  const min = Math.round((Date.now() - new Date(f).getTime()) / 60000)
  if (min < 1) return 'recién'
  if (min < 60) return `hace ${min} min`
  const h = Math.round(min / 60)
  return h < 48 ? `hace ${h} h` : `hace ${Math.round(h / 24)} días`
}

const variacion = (c) => Math.round((100 * (c.precio - c.anterior)) / c.anterior)
const ficha = (slug) => (slug ? `/producto/${slug}` : null)

const stream = computed(() => datos.value?.stream ?? {})
const estadoStream = computed(() => {
  const s = stream.value
  if (!s.configurado) return { texto: 'Sin configurar', clase: 'apagado' }
  if (s.error) return { texto: 'AWS no responde', clase: 'alerta' }
  return { texto: s.estado ?? '—', clase: s.estado === 'ACTIVE' ? 'ok' : 'alerta' }
})
</script>

<template>
  <div class="kinesis">
    <div class="encabezado">
      <h3 class="sub">En vivo</h3>
      <BaseButton variante="texto" tamano="chico" :disabled="cargando" @click="cargar">
        {{ cargando ? 'Actualizando…' : 'Actualizar' }}
      </BaseButton>
    </div>

    <p v-if="error" role="alert" class="error">{{ error }}</p>

    <template v-if="datos">
      <!-- El stream y el lector, lado a lado -->
      <div class="tarjetas">
        <div class="tarjeta">
          <p class="etiqueta">Stream</p>
          <p class="valor"><code>{{ stream.nombre || '—' }}</code></p>
          <p><span class="estado" :class="estadoStream.clase">{{ estadoStream.texto }}</span></p>
          <p v-if="stream.shards != null" class="muted">
            {{ stream.shards }} shard(s) · guarda {{ stream.retencionHoras }} h · {{ stream.modo }}
          </p>
          <p v-if="stream.error" class="muted">{{ stream.error }}</p>
        </div>

        <div class="tarjeta">
          <p class="etiqueta">Marcador del lector (checkpoint)</p>
          <template v-if="datos.checkpoints.length">
            <div v-for="c in datos.checkpoints" :key="c.shard">
              <p class="valor">{{ haceCuanto(c.actualizadoEn) }}</p>
              <p class="muted"><code>{{ c.shard }}</code></p>
              <p class="muted secuencia" :title="c.secuencia">secuencia …{{ c.secuencia.slice(-12) }}</p>
            </div>
          </template>
          <p v-else class="muted">El lector todavía no lee nada del stream.</p>
        </div>

        <div class="tarjeta">
          <p class="etiqueta">Registros procesados</p>
          <p class="valor">{{ datos.contadores.procesados24h.toLocaleString('es-CL') }} <small>en 24 h</small></p>
          <p class="muted">{{ datos.contadores.procesadosUltimaHora.toLocaleString('es-CL') }} en la última hora</p>
        </div>

        <div class="tarjeta">
          <p class="etiqueta">Precio habitual</p>
          <p class="valor">{{ datos.contadores.ofertasConRango.toLocaleString('es-CL') }} <small>ofertas con rango</small></p>
          <p class="muted">
            de {{ datos.contadores.ofertasConHistorial.toLocaleString('es-CL') }} con historial
            (el rango pide {{ datos.contadores.muestrasMinimas }} lecturas o más)
          </p>
        </div>
      </div>

      <!-- Cambios entre lecturas seguidas -->
      <h3 class="sub">Precios que cambiaron entre una lectura y la siguiente</h3>
      <p class="muted">
        Cada precio que lee el scraper queda en el stream, no solo el último. Aquí se compara cada lectura con
        la anterior de la misma oferta (últimas {{ datos.horasCambios }} h).
      </p>
      <p v-if="!datos.cambios.length" class="muted vacio">Ningún precio cambió en esa ventana.</p>
      <div v-else class="caja">
        <table>
          <thead>
            <tr>
              <th scope="col">Prenda</th>
              <th scope="col">Tienda</th>
              <th scope="col" class="num">Antes</th>
              <th scope="col" class="num">Ahora</th>
              <th scope="col" class="num">Cambio</th>
              <th scope="col">Leído</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in datos.cambios" :key="c.store + c.externalId + c.capturadoEn">
              <td>
                <RouterLink v-if="ficha(c.slug)" :to="ficha(c.slug)">{{ c.nombre }}</RouterLink>
                <code v-else>{{ c.externalId }}</code>
              </td>
              <td>{{ tienda(c.store) }}</td>
              <td class="num">{{ clp(c.anterior) }}</td>
              <td class="num">{{ clp(c.precio) }}</td>
              <td class="num" :class="c.precio < c.anterior ? 'baja' : 'sube'">
                {{ c.precio < c.anterior ? '▼' : '▲' }} {{ Math.abs(variacion(c)) }}%
              </td>
              <td>{{ fecha(c.capturadoEn) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Fuera de lo habitual -->
      <h3 class="sub">Fuera de su precio habitual</h3>
      <p class="muted">
        El último precio comparado con su rango habitual (promedio ± una desviación). Es lo mismo que la ficha
        muestra como «bajo» o «sobre lo habitual».
      </p>
      <p v-if="!datos.fueraDeRango.length" class="muted vacio">Todos los precios están dentro de lo habitual.</p>
      <div v-else class="caja">
        <table>
          <thead>
            <tr>
              <th scope="col">Prenda</th>
              <th scope="col">Tienda</th>
              <th scope="col" class="num">Precio</th>
              <th scope="col" class="num">Rango habitual</th>
              <th scope="col">Dónde cae</th>
              <th scope="col" class="num">Lecturas</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="f in datos.fueraDeRango" :key="f.store + f.externalId">
              <td>
                <RouterLink v-if="ficha(f.slug)" :to="ficha(f.slug)">{{ f.nombre }}</RouterLink>
                <code v-else>{{ f.externalId }}</code>
              </td>
              <td>{{ tienda(f.store) }}</td>
              <td class="num">{{ clp(f.precio) }}</td>
              <td class="num">{{ clp(f.piso) }} – {{ clp(f.techo) }}</td>
              <td :class="f.ubicacion === 'bajo' ? 'baja' : 'sube'">
                {{ f.ubicacion === 'bajo' ? '▼ bajo' : '▲ sobre' }} {{ f.desvioPct }}%
              </td>
              <td class="num">{{ f.muestras }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Lo último que llegó -->
      <details class="ultimas">
        <summary>Últimas lecturas que llegaron por el stream</summary>
        <ul>
          <li v-for="l in datos.ultimasLecturas" :key="l.store + l.externalId + l.capturadoEn">
            <span class="muted">{{ fecha(l.capturadoEn) }}</span>
            · {{ tienda(l.store) }} · {{ l.nombre ?? l.externalId }} · <strong>{{ clp(l.precio) }}</strong>
          </li>
        </ul>
      </details>
    </template>
  </div>
</template>

<style scoped>
.encabezado { display: flex; align-items: baseline; justify-content: space-between; gap: var(--cep-sp-2); }
/* Flex y no grid: cada tarjeta crece desde 13rem y baja de fila sola, sin que un
   texto largo ensanche la columna (regla del humo). */
.tarjetas { display: flex; flex-wrap: wrap; gap: var(--cep-sp-3); margin: var(--cep-sp-3) 0; }
.tarjeta { flex: 1 1 13rem; min-width: 0; overflow-wrap: anywhere; border: 1px solid var(--cep-line-media); border-radius: var(--cep-r-lg); background: var(--cep-surface); padding: var(--cep-sp-3); display: grid; gap: 2px; align-content: start; }
.tarjeta p { margin: 0; }
.etiqueta { font-size: var(--cep-fs-sm); text-transform: uppercase; letter-spacing: 0.03em; color: var(--cep-muted); }
.valor { font-size: var(--cep-fs-lg); font-weight: 600; font-variant-numeric: tabular-nums; }
.valor small { font-size: var(--cep-fs-sm); font-weight: normal; color: var(--cep-muted); }
.secuencia { font-family: var(--cep-font-mono); font-size: var(--cep-fs-xs); }
.estado { font-size: 0.75rem; font-weight: 700; letter-spacing: 0.04em; padding: 1px var(--cep-sp-2); border-radius: var(--cep-r-pill); border: 1px solid; }
.estado.ok { color: var(--cep-exito); }
.estado.alerta { color: var(--cep-alerta); }
.estado.apagado { color: var(--cep-muted); }
.caja { overflow-x: auto; border: 1px solid var(--cep-line-media); border-radius: var(--cep-r-lg); background: var(--cep-surface); margin-bottom: var(--cep-sp-3); }
table { width: 100%; min-width: 640px; border-collapse: collapse; font-size: var(--cep-fs-md); }
thead th { white-space: nowrap; background: var(--cep-sunken); font-size: var(--cep-fs-sm); text-transform: uppercase; letter-spacing: 0.03em; color: var(--cep-muted); }
th, td { text-align: left; padding: var(--cep-sp-2) var(--cep-sp-3); border-bottom: 1px solid var(--cep-line); }
tbody tr:last-child > * { border-bottom: 0; }
.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.baja { color: var(--cep-exito); font-weight: 600; }
.sube { color: var(--cep-alerta); font-weight: 600; }
.vacio { padding: var(--cep-sp-2) 0; }
.error { color: var(--cep-alerta); }
.ultimas ul { margin: var(--cep-sp-2) 0 0; padding-left: var(--cep-sp-4); font-size: var(--cep-fs-sm); }
code { font-family: var(--cep-font-mono); font-size: var(--cep-fs-sm); }
</style>
