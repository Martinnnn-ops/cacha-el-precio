<script setup>
import { computed } from 'vue'
import { useTiendas } from '@/modules/comparador/composables/useTiendas'
import { formatearPrecio } from '@/shared/utils/formato'

// ¿El precio de hoy es bueno para ESTA prenda? Lo responde el rango habitual
// que calcula el lector de Kinesis en product-service (promedio ± una
// desviación, con al menos 5 lecturas). Cómo se calcula se explica en el panel
// de administración (Mensajería › Flujo 3), no aquí: a quien compra no le sirve.

const props = defineProps({
  ofertas: { type: Array, default: () => [] },
  historial: { type: Array, default: () => [] },
})

const { nombreTienda, colorTienda } = useTiendas()

// Cuántas lecturas pide el backend para opinar (EstadisticasPrecioHabitual).
const MUESTRAS_MINIMAS = 5

const conHabitual = computed(() =>
  props.ofertas.filter((o) => o.habitual && typeof o.precio === 'number'),
)

// La oferta de referencia: la más barata con stock que ya tenga rango; si
// ninguna lo tiene, la que lleve más lecturas.
const referencia = computed(() => {
  const lista = conHabitual.value
  if (lista.length === 0) return null

  const listas = lista.filter((o) => o.stock && o.habitual.suficiente)
  if (listas.length > 0) {
    return listas.reduce((a, b) => (b.precio < a.precio ? b : a))
  }

  return lista.reduce((a, b) => (b.habitual.muestras > a.habitual.muestras ? b : a))
})

const VEREDICTOS = {
  bajo: { titulo: 'Bajo lo habitual', clase: 'bajo', frase: 'Buen momento para comprar.' },
  dentro: { titulo: 'Precio normal', clase: 'dentro', frase: 'Está en lo que suele costar.' },
  sobre: { titulo: 'Sobre lo habitual', clase: 'sobre', frase: 'Suele estar más barato: si puedes, espera.' },
}

const veredicto = computed(() => {
  const r = referencia.value
  if (!r || !r.habitual.suficiente) return null
  return VEREDICTOS[r.habitual.ubicacion] ?? null
})

// La barra: una escala que abarca el rango y el precio de hoy, con margen.
const barra = computed(() => {
  const r = referencia.value
  if (!r || !r.habitual.suficiente) return null

  const { piso, techo } = r.habitual
  const desde = Math.min(piso, r.precio)
  const hasta = Math.max(techo, r.precio)
  const margen = Math.max((hasta - desde) * 0.15, hasta * 0.03, 1)
  const a = desde - margen
  const b = hasta + margen
  const pos = (v) => ((v - a) / (b - a)) * 100

  return {
    izq: pos(piso),
    ancho: Math.max(pos(techo) - pos(piso), 1.5),
    hoy: pos(r.precio),
  }
})

// Las otras tiendas, en una línea: "Paris · normal", "Hites · juntando 2/5".
const otras = computed(() =>
  conHabitual.value
    .filter((o) => o !== referencia.value)
    .map((o) => ({
      tienda: o.tienda,
      texto: o.habitual.suficiente
        ? (VEREDICTOS[o.habitual.ubicacion]?.titulo ?? '').toLowerCase()
        : `juntando historial ${Math.min(o.habitual.muestras, MUESTRAS_MINIMAS)}/${MUESTRAS_MINIMAS}`,
    })),
)

</script>

<template>
  <div v-if="referencia" class="habitual">
    <!-- veredicto con rango -->
    <div v-if="veredicto" class="habitual__veredicto" :class="`habitual--${veredicto.clase}`">
      <div class="habitual__cabecera">
        <span class="habitual__sello">
          <span class="habitual__punto" aria-hidden="true" />{{ veredicto.titulo }}
        </span>
        <!-- Con la tienda (02-12): el veredicto es de UNA oferta, y sin nombrarla
             «Precio normal» chocaba con el «Mínimo histórico» de la más barata. -->
        <span class="muted habitual__frase">En {{ nombreTienda(referencia.tienda) }}: {{ veredicto.frase.charAt(0).toLowerCase() + veredicto.frase.slice(1) }}</span>
      </div>

      <div
        class="barra"
        role="img"
        :aria-label="`Rango habitual de ${formatearPrecio(referencia.habitual.piso)} a ${formatearPrecio(referencia.habitual.techo)}; hoy ${formatearPrecio(referencia.precio)}`"
      >
        <span class="barra__pista" />
        <span
          class="barra__rango"
          :style="{ left: `${barra.izq}%`, width: `${barra.ancho}%`, '--color': colorTienda(referencia.tienda) }"
        />
        <span class="barra__hoy" :style="{ left: `${barra.hoy}%` }">
          <b class="mono">Hoy en {{ nombreTienda(referencia.tienda) }} {{ formatearPrecio(referencia.precio) }}</b>
        </span>
      </div>

      <p class="mono muted habitual__escala">
        <span>Suele costar en {{ nombreTienda(referencia.tienda) }}</span>
        <span>
          {{ formatearPrecio(referencia.habitual.piso) }}<template v-if="referencia.habitual.techo !== referencia.habitual.piso">
            a {{ formatearPrecio(referencia.habitual.techo) }}</template>
        </span>
      </p>
    </div>

    <!-- todavía sin rango: se dice cuánto falta -->
    <div v-else class="habitual__veredicto habitual--juntando">
      <div class="habitual__cabecera">
        <span class="habitual__sello">
          <span class="habitual__progreso" aria-hidden="true">
            <i v-for="n in MUESTRAS_MINIMAS" :key="n" :class="{ lleno: n <= referencia.habitual.muestras }" />
          </span>
          Juntando historial
        </span>
        <span class="mono muted">{{ Math.min(referencia.habitual.muestras, MUESTRAS_MINIMAS) }}/{{ MUESTRAS_MINIMAS }} lecturas</span>
      </div>
      <p class="habitual__texto muted">
        Revisamos el precio de {{ nombreTienda(referencia.tienda) }} cada 3 horas. Con
        {{ MUESTRAS_MINIMAS }} lecturas te decimos si hoy está barato o caro para esta prenda.
      </p>
    </div>

    <p v-if="otras.length" class="mono muted habitual__otras">
      <span v-for="o in otras" :key="o.tienda">
        <i :style="{ background: colorTienda(o.tienda) }" />{{ nombreTienda(o.tienda) }} · {{ o.texto }}
      </span>
    </p>
  </div>
</template>

<style scoped>
.habitual {
  display: grid;
  gap: var(--cep-sp-3);
  margin-bottom: var(--cep-sp-6);
}
.habitual--bajo { --tono: var(--cep-exito); }
.habitual--sobre { --tono: var(--cep-alerta); }
.habitual--dentro,
.habitual--juntando { --tono: var(--cep-muted); }

.habitual__cabecera {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--cep-sp-2) var(--cep-sp-3);
}
/* El veredicto como sello: lo primero que se lee, sin una caja gris alrededor. */
.habitual__sello {
  display: inline-flex;
  align-items: center;
  gap: var(--cep-sp-2);
  padding: 4px 12px 4px 10px;
  border: 1px solid color-mix(in srgb, var(--tono) 45%, transparent);
  border-radius: var(--cep-r-pill);
  background: color-mix(in srgb, var(--tono) 9%, transparent);
  color: var(--cep-ink);
  font-size: var(--cep-fs-sm);
  font-weight: 600;
}
.habitual__punto {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--tono);
}
.habitual__frase {
  font-size: var(--cep-fs-sm);
}
.habitual__texto {
  margin: var(--cep-sp-2) 0 0;
  font-size: var(--cep-fs-sm);
  line-height: var(--cep-lh-snug);
}

/* La regla: el rango habitual en el color de la tienda y el precio de hoy
   como una marca con su cifra encima. */
.barra {
  position: relative;
  height: 6px;
  margin: calc(var(--cep-sp-6) + 6px) 0 var(--cep-sp-2);
}
.barra__pista {
  position: absolute;
  inset: 0;
  border-radius: 3px;
  background: var(--cep-line);
}
.barra__rango {
  position: absolute;
  top: 0;
  bottom: 0;
  border-radius: 3px;
  background: color-mix(in srgb, var(--color) 55%, var(--cep-line));
}
.barra__hoy {
  position: absolute;
  top: -5px;
  width: 16px;
  height: 16px;
  margin-left: -8px;
  border-radius: 50%;
  background: var(--cep-surface);
  border: 3px solid var(--tono);
  box-shadow: 0 1px 2px rgb(0 0 0 / 0.15);
}
.barra__hoy b {
  position: absolute;
  bottom: calc(100% + 4px);
  left: 50%;
  transform: translateX(-50%);
  white-space: nowrap;
  font-size: var(--cep-fs-xs);
  font-weight: 600;
  color: var(--cep-ink);
}
.habitual__escala {
  display: flex;
  justify-content: space-between;
  gap: var(--cep-sp-3);
  margin: 0;
  font-size: var(--cep-fs-xs);
}

.habitual__progreso {
  display: inline-flex;
  gap: 3px;
}
.habitual__progreso i {
  width: 10px;
  height: 5px;
  border-radius: 3px;
  background: var(--cep-line);
}
.habitual__progreso i.lleno {
  background: var(--cep-line-fuerte);
}

.habitual__otras {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cep-sp-15) var(--cep-sp-4);
  margin: 0;
  font-size: var(--cep-fs-xs);
}
.habitual__otras i {
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-right: 6px;
  border-radius: 50%;
}
</style>
