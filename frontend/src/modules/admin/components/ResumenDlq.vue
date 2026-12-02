<script setup>
import { computed, ref } from 'vue'
import BaseButton from '@/shared/components/BaseButton.vue'
import * as api from '@/modules/admin/services/mensajeria.service'

// Una DLQ con mensajes, resumida: cuántos hay y POR QUÉ, agrupado por motivo
// («31 × política: …»), en vez de una lista cruda. El redrive solo se ofrece
// si alguno falló por algo pasajero: un error «definitivo» (dato inválido,
// política) vuelve a la DLQ apenas se reintenta.
const props = defineProps({
  cola: { type: Object, required: true },
  ocupado: { type: Boolean, default: false },
  // Enlace a Grafana con la DLQ en el tiempo (CloudWatch): ¿desde cuándo crece?
  grafana: { type: String, default: '' },
})
const emit = defineEmits(['redrive'])

const mensajes = ref(null)
const error = ref('')
const abierto = ref(false)

async function ver() {
  abierto.value = !abierto.value
  if (!abierto.value || mensajes.value) return
  try {
    mensajes.value = await api.verMensajes(props.cola.nombre)
  } catch (e) {
    error.value = api.leerError(e).mensaje
  }
}

const motivos = computed(() => {
  const cuenta = new Map()
  for (const m of mensajes.value ?? []) {
    const motivo = m.diagnostico['error-reason'] ?? 'sin diagnóstico'
    const tipo = m.diagnostico['error-type'] ?? ''
    const k = `${tipo}|${motivo}`
    cuenta.set(k, { tipo, motivo, n: (cuenta.get(k)?.n ?? 0) + 1 })
  }
  return [...cuenta.values()].sort((a, b) => b.n - a.n)
})
const hayPasajeros = computed(() => motivos.value.some((m) => m.tipo !== 'definitivo'))
</script>

<template>
  <section class="dlq">
    <div class="dlq__fila">
      <span class="dlq__cifra">{{ cola.mensajesVisibles }}</span>
      <div class="dlq__texto">
        <strong>mensajes apartados en <code>{{ cola.nombre }}</code></strong>
        <span class="muted">No se pudieron procesar y quedaron guardados con su diagnóstico.</span>
      </div>
      <a v-if="grafana" :href="grafana" target="_blank" rel="noopener" class="enlace mono">En Grafana ↗</a>
      <BaseButton variante="secundario" tamano="chico" :aria-expanded="abierto" @click="ver">
        {{ abierto ? 'Ocultar' : 'Ver por qué' }}
      </BaseButton>
    </div>

    <div v-if="abierto" class="dlq__detalle">
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <p v-else-if="!mensajes" class="muted">Leyendo una muestra…</p>
      <template v-else>
        <ul class="motivos">
          <li v-for="m in motivos" :key="m.tipo + m.motivo">
            <b>{{ m.n }} ×</b>
            <span>{{ m.motivo }}</span>
            <span class="tipo mono" :class="m.tipo">{{ m.tipo === 'definitivo' ? 'definitivo' : 'pasajero' }}</span>
          </li>
        </ul>
        <p class="muted nota">
          Muestra de hasta 10 mensajes (SQS no entrega más por lectura).
          <template v-if="!hayPasajeros">Todos son definitivos: reintentarlos los devolvería aquí.</template>
        </p>
        <BaseButton v-if="hayPasajeros" tamano="chico" :disabled="ocupado" @click="emit('redrive', cola.nombre)">
          Reintentar (redrive)
        </BaseButton>
      </template>
    </div>
  </section>
</template>

<style scoped>
.dlq { margin-top: var(--cep-sp-4); padding: var(--cep-sp-3) var(--cep-sp-4); border: 1px solid color-mix(in srgb, var(--cep-alerta) 35%, var(--cep-line)); border-radius: var(--cep-r-lg); background: color-mix(in srgb, var(--cep-alerta) 4%, var(--cep-surface)); }
.dlq__fila { display: flex; align-items: center; gap: var(--cep-sp-4); flex-wrap: wrap; }
.dlq__cifra { font-family: var(--cep-font-display); font-size: var(--cep-fs-2xl); color: var(--cep-alerta); font-variant-numeric: tabular-nums; }
.dlq__texto { display: grid; flex: 1; min-width: 14rem; font-size: var(--cep-fs-sm); }
.dlq__detalle { margin-top: var(--cep-sp-3); padding-top: var(--cep-sp-3); border-top: 1px dashed var(--cep-line); }
.motivos { list-style: none; padding: 0; margin: 0; display: grid; gap: var(--cep-sp-1); }
.motivos li { display: flex; gap: var(--cep-sp-2); align-items: baseline; font-size: var(--cep-fs-sm); }
.motivos li span:nth-child(2) { flex: 1; }
.tipo { font-size: var(--cep-fs-xs); padding: 0 var(--cep-sp-2); border-radius: var(--cep-r-pill); border: 1px solid; color: var(--cep-muted); }
.tipo:not(.definitivo) { color: var(--cep-accent); }
.nota { font-size: var(--cep-fs-xs); }
.error { color: var(--cep-alerta); }
.enlace { font-size: var(--cep-fs-sm); color: var(--cep-ink); text-underline-offset: 3px; white-space: nowrap; }
code { font-family: var(--cep-font-mono); font-size: var(--cep-fs-sm); }
</style>
