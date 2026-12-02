<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

// El mapa de un flujo: cajas (servicios, colas, tópicos, el stream) en una
// rejilla y flechas entre ellas, con el número en vivo de cada caja. Es lo que
// reemplaza a los párrafos del panel (02-12): se ve el recorrido en vez de
// leerlo.
//
// Las cajas se ubican con columna y fila de la rejilla (CSS grid), así el mapa
// se acomoda al ancho sin coordenadas a mano. Las flechas se dibujan después,
// en un SVG encima, midiendo dónde quedó cada caja; se vuelven a medir si
// cambia el tamaño. Una flecha va de la derecha de una caja a la izquierda de
// la otra, o hacia abajo si están en la misma columna (la DLQ).
//
// nodos:   { id, col, fila, filas?, tipo, titulo, tecnico?, cifra?, etiqueta?, insignia?, estado? }
// aristas: { de, a, etiqueta?, estado? }  estado: 'pasa' | 'bloqueada' | 'activa' | undefined
const props = defineProps({
  nodos: { type: Array, required: true },
  aristas: { type: Array, default: () => [] },
  columnas: { type: Number, default: 5 },
  // Columnas a mano (grid-template-columns), con columnas angostas o anchas
  // entre cajas para que la regla de cada flecha tenga dónde ir.
  plantilla: { type: String, default: '' },
})

// Un punto de la curva (Bézier cúbica) en t: la regla va ahí, cerca de su
// destino, para que dos flechas que salen del mismo tópico no se pisen.
function punto(p0, p1, p2, p3, t) {
  const u = 1 - t
  return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3
}

const TIPOS = {
  servicio: 'Servicio',
  cola: 'Cola SQS',
  topico: 'Tópico SNS',
  stream: 'Stream Kinesis',
  destino: 'Destino',
  externo: 'Fuera de AWS',
}

const mapa = ref(null)
const cajas = ref({})
const trazos = ref([])
const alto = ref(0)
const ancho = ref(0)

function medir() {
  const raiz = mapa.value
  if (!raiz) return
  const base = raiz.getBoundingClientRect()
  ancho.value = base.width
  alto.value = base.height
  const pos = {}
  for (const [id, el] of Object.entries(cajas.value)) {
    if (!el) continue
    const r = el.getBoundingClientRect()
    pos[id] = { x: r.left - base.left, y: r.top - base.top, w: r.width, h: r.height }
  }
  trazos.value = props.aristas
    .map((a) => {
      const o = pos[a.de]
      const d = pos[a.a]
      if (!o || !d) return null
      let x1, y1, x2, y2, camino
      if (d.x > o.x + o.w / 2) {
        // A la derecha: curva suave de borde a borde.
        x1 = o.x + o.w
        y1 = o.y + o.h / 2
        x2 = d.x - 6
        y2 = d.y + d.h / 2
        const m = (x1 + x2) / 2
        camino = `M ${x1} ${y1} C ${m} ${y1}, ${m} ${y2}, ${x2} ${y2}`
        const t = a.posicion ?? 0.5
        return { ...a, camino, mx: punto(x1, m, m, x2, t), my: punto(y1, y1, y2, y2, t) }
      } else {
        // Abajo, en la misma columna.
        x1 = o.x + o.w / 2
        y1 = o.y + o.h
        x2 = d.x + d.w / 2
        y2 = d.y - 6
        camino = `M ${x1} ${y1} L ${x2} ${y2}`
      }
      return { ...a, camino, mx: (x1 + x2) / 2, my: (y1 + y2) / 2 }
    })
    .filter(Boolean)
}

let observador = null
onMounted(async () => {
  await nextTick()
  medir()
  observador = new ResizeObserver(() => medir())
  observador.observe(mapa.value)
})
onBeforeUnmount(() => observador?.disconnect())
// Las cifras cambian el alto de las cajas: se vuelve a medir.
watch(() => [props.nodos, props.aristas], () => nextTick(medir), { deep: true })

const ref_ = (id) => (el) => (cajas.value[id] = el)
</script>

<template>
  <div ref="mapa" class="mapa" :class="{ 'con-plantilla': plantilla }"
    :style="plantilla ? { gridTemplateColumns: plantilla } : { '--columnas': columnas }">
    <svg class="mapa__lineas" :viewBox="`0 0 ${ancho} ${alto}`" :width="ancho" :height="alto" aria-hidden="true">
      <defs>
        <marker id="punta" viewBox="0 0 8 8" refX="4" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
          <path d="M 0 0 L 8 4 L 0 8 z" fill="currentColor" />
        </marker>
      </defs>
      <path v-for="t in trazos" :key="`${t.de}-${t.a}`" :d="t.camino" class="linea" :class="t.estado"
        marker-end="url(#punta)" />
    </svg>

    <!-- Las reglas, sobre su flecha. -->
    <span v-for="t in trazos.filter((x) => x.etiqueta)" :key="`e-${t.de}-${t.a}`" class="regla" :class="t.estado"
      :style="{ left: `${t.mx}px`, top: `${t.my}px` }">
      <template v-if="t.estado === 'bloqueada'">✗ </template>{{ t.etiqueta }}
    </span>

    <article v-for="nodo in nodos" :key="nodo.id" :ref="ref_(nodo.id)" class="nodo" :class="[nodo.tipo, nodo.estado]"
      :style="{ gridColumn: nodo.col, gridRow: nodo.filas ? `${nodo.fila} / span ${nodo.filas}` : nodo.fila }">
      <span class="nodo__tipo mono">{{ TIPOS[nodo.tipo] ?? nodo.tipo }}</span>
      <strong class="nodo__titulo">{{ nodo.titulo }}</strong>
      <code v-if="nodo.tecnico" class="nodo__tecnico">{{ nodo.tecnico }}</code>
      <span v-if="nodo.cifra !== undefined" class="nodo__cifra">
        <b>{{ nodo.cifra }}</b> {{ nodo.etiqueta }}
      </span>
      <span v-if="nodo.insignia" class="nodo__insignia mono" :class="nodo.insignia.alerta ? 'alerta' : 'ok'">
        {{ nodo.insignia.texto }}
      </span>
    </article>
  </div>
</template>

<style scoped>
.mapa {
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--columnas), minmax(0, 1fr));
  gap: var(--cep-sp-6) var(--cep-sp-10);
  align-items: center;
  padding: var(--cep-sp-6);
  border: 1px solid var(--cep-line);
  border-radius: var(--cep-r-lg);
  background:
    radial-gradient(circle, var(--cep-line) 1px, transparent 1.2px) 0 0 / 18px 18px,
    var(--cep-surface);
  overflow-x: auto;
  overflow-y: hidden;
}
.mapa.con-plantilla { column-gap: 0; }
.mapa__lineas { position: absolute; inset: 0; pointer-events: none; overflow: visible; }
.linea {
  fill: none; stroke: var(--cep-line-fuerte); stroke-width: 1.5; color: var(--cep-line-fuerte);
  transition: stroke 0.3s, color 0.3s;
}
.linea.activa { stroke: var(--cep-accent); color: var(--cep-accent); stroke-dasharray: 6 5; animation: correr 0.8s linear infinite; }
.linea.pasa { stroke: var(--cep-exito); color: var(--cep-exito); stroke-width: 2.5; }
.linea.bloqueada { stroke: var(--cep-alerta); color: var(--cep-alerta); stroke-dasharray: 3 4; opacity: 0.8; }
@keyframes correr { to { stroke-dashoffset: -22; } }
@media (prefers-reduced-motion: reduce) { .linea.activa { animation: none; } }

.regla {
  position: absolute; transform: translate(-50%, -50%); z-index: 2; max-width: 9rem; text-align: center;
  font-size: var(--cep-fs-xs); line-height: 1.3; padding: 2px var(--cep-sp-2);
  border: 1px solid var(--cep-line-fuerte); border-radius: var(--cep-r-pill); background: var(--cep-bg);
  color: var(--cep-ink);
}
.regla.pasa { border-color: var(--cep-exito); color: var(--cep-exito); }
.regla.bloqueada { border-color: var(--cep-alerta); color: var(--cep-alerta); font-weight: 600; }

.nodo {
  position: relative; z-index: 1; display: grid; gap: 2px; align-content: start;
  padding: var(--cep-sp-3); border: 1px solid var(--cep-line-fuerte); border-radius: var(--cep-r-md);
  background: var(--cep-surface); min-width: 0;
  transition: border-color 0.3s, box-shadow 0.3s;
}
.nodo__tipo { font-size: 0.65rem; letter-spacing: 0.06em; text-transform: uppercase; color: var(--cep-muted); }
.nodo__titulo { font-size: var(--cep-fs-md); line-height: 1.25; }
.nodo__tecnico { font-family: var(--cep-font-mono); font-size: var(--cep-fs-xs); color: var(--cep-muted); overflow-wrap: anywhere; }
.nodo__cifra { margin-top: var(--cep-sp-1); font-size: var(--cep-fs-sm); color: var(--cep-muted); }
.nodo__cifra b { font-size: var(--cep-fs-lg); color: var(--cep-ink); font-variant-numeric: tabular-nums; }
.nodo__insignia {
  justify-self: start; margin-top: var(--cep-sp-1); font-size: var(--cep-fs-xs);
  padding: 1px var(--cep-sp-2); border-radius: var(--cep-r-pill); border: 1px solid;
}
.nodo__insignia.ok { color: var(--cep-exito); }
.nodo__insignia.alerta { color: var(--cep-alerta); background: color-mix(in srgb, var(--cep-alerta) 8%, transparent); }

/* Cada tipo con su borde: las colas y tópicos (lo de AWS) se distinguen de los servicios. */
.nodo.cola { border-style: solid; border-left: 3px solid var(--cep-accent); }
.nodo.topico { border-left: 3px solid var(--cep-exito); }
.nodo.stream { border-left: 3px solid #b5651d; }
.nodo.externo, .nodo.destino { border-style: dashed; background: var(--cep-bg); }

.nodo.pasa { border-color: var(--cep-exito); box-shadow: 0 0 0 3px color-mix(in srgb, var(--cep-exito) 18%, transparent); }
.nodo.activa { border-color: var(--cep-accent); box-shadow: 0 0 0 3px color-mix(in srgb, var(--cep-accent) 18%, transparent); }
.nodo.apagada { opacity: 0.45; }
</style>
