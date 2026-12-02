<script setup>
import { onMounted, ref } from 'vue'
import * as api from '@/modules/admin/services/mensajeria.service'

// «Probar el flujo 2» en un clic: publica en el tópico un cambio inventado de
// una prenda real, igual que lo haría product-service, y desde ahí recorre todo
// de verdad (regla, cola, notification-service, correo). No cambia el precio
// del catálogo. Tres casos fijos, elegidos para la demo: uno que pasa la regla,
// uno que la regla filtra y otro tipo de aviso.
const PRODUCTO = 1

const CASOS = [
  { id: 'baja30', titulo: 'Bajó 30%', espera: 'Pasa la regla: llega el correo', tipo: 'precio.bajo', descuento: 30, llega: true },
  { id: 'baja5', titulo: 'Bajó 5%', espera: 'La regla lo filtra (pide 10% o más): no hay correo', tipo: 'precio.bajo', descuento: 5, llega: false },
  { id: 'agotada', titulo: 'Se agotó', espera: 'Pasa la regla: llega el correo de agotado', tipo: 'oferta.agotada', descuento: null, llega: true },
]

const emit = defineEmits(['publicado'])
const producto = ref(null)
const enviando = ref(null)
const error = ref('')

onMounted(async () => {
  try {
    producto.value = await api.verProducto(PRODUCTO)
  } catch {
    error.value = `No se encontró el producto ${PRODUCTO} en el catálogo.`
  }
})

const precio = () => {
  const o = producto.value?.offers?.find((x) => x.active) ?? producto.value?.offers?.[0]
  return o ? `${o.store} · $${o.price.toLocaleString('es-CL')}` : ''
}

async function probar(caso) {
  enviando.value = caso.id
  error.value = ''
  try {
    // Sin alguien que siga la prenda no hay a quién mandarle el correo: el
    // admin la sigue (si ya la seguía, no cambia nada).
    await api.seguirProducto(PRODUCTO)
    const r = await api.simularAviso({ productId: PRODUCTO, tipo: caso.tipo, descuento: caso.descuento })
    emit('publicado', { eventId: r.eventId, caso })
  } catch (e) {
    error.value = api.leerError(e).mensaje
  } finally {
    enviando.value = null
  }
}
</script>

<template>
  <div class="probar">
    <div class="casos">
      <button v-for="c in CASOS" :key="c.id" type="button" class="caso" :class="c.llega ? 'llega' : 'filtra'"
        :disabled="!!enviando || !producto" :title="c.espera" @click="probar(c)">
        <span class="marca" aria-hidden="true">{{ c.llega ? '→' : '⊘' }}</span>
        <strong>{{ enviando === c.id ? 'Publicando…' : c.titulo }}</strong>
        <small>{{ c.llega ? 'pasa la regla' : 'la regla lo frena' }}</small>
      </button>
    </div>
    <p v-if="producto" class="muted producto">
      Con {{ producto.name }} <span class="nowrap">({{ precio() }})</span>. El precio real no se toca.
    </p>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
  </div>
</template>

<style scoped>
.probar { display: grid; gap: var(--cep-sp-2); }
.casos { display: flex; flex-wrap: wrap; gap: var(--cep-sp-2); }
.caso {
  display: inline-flex; align-items: baseline; gap: var(--cep-sp-2); cursor: pointer; font: inherit; color: var(--cep-ink);
  padding: var(--cep-sp-2) var(--cep-sp-4); border-radius: var(--cep-r-pill); border: 1.5px solid; background: var(--cep-surface);
  transition: background 0.15s;
}
.caso small { font-size: var(--cep-fs-xs); color: var(--cep-muted); }
.caso .marca { font-weight: 700; }
.caso.llega { border-color: var(--cep-exito); }
.caso.llega .marca { color: var(--cep-exito); }
.caso.filtra { border-color: var(--cep-alerta); border-style: dashed; }
.caso.filtra .marca { color: var(--cep-alerta); }
.caso:hover:not(:disabled) { background: var(--cep-sunken); }
.caso:disabled { opacity: 0.55; cursor: default; }
.caso:focus-visible { outline: 2px solid var(--cep-accent); outline-offset: 2px; }
.producto { margin: 0; font-size: var(--cep-fs-xs); }
.nowrap { white-space: nowrap; }
.error { color: var(--cep-alerta); font-size: var(--cep-fs-sm); margin: 0; }
</style>
