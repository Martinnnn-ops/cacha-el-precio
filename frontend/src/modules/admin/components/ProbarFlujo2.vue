<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import SimularAviso from '@/modules/admin/components/SimularAviso.vue'
import * as api from '@/modules/admin/services/mensajeria.service'

// La prueba del flujo 2, justo debajo de sus reglas: se publica un cambio y se
// ve, paso a paso, si la regla lo deja pasar y si sale el correo. Antes vivía en
// la bandeja de correos, al final de la página, lejos del tópico que explica.
//
// Después de publicar se mira la bandeja cada 2 s hasta que aparece el correo de
// ese evento (o pasan 45 s). Así se ve el flujo asíncrono avanzar solo.
const emit = defineEmits(['correo'])

const prueba = ref(null) // { eventId, caso, estado: 'esperando' | 'listo' | 'filtrado' | 'sin-correo', segundos, correoId }
let reloj = null

function detener() {
  clearInterval(reloj)
  reloj = null
}
onBeforeUnmount(detener)

function alPublicar({ eventId, caso }) {
  detener()
  prueba.value = { eventId, caso, estado: caso.llega ? 'esperando' : 'filtrado', segundos: 0, correoId: null }
  if (!caso.llega) return
  reloj = setInterval(async () => {
    const p = prueba.value
    p.segundos += 2
    let correo = null
    try {
      correo = (await api.listarCorreos()).find((c) => c.eventId === p.eventId)
    } catch {
      // Un refresco fallido no corta la espera: se intenta en 2 s.
    }
    if (correo) {
      p.estado = 'listo'
      p.correoId = correo.id
      detener()
      emit('correo', { id: correo.id, eventId: p.eventId })
    } else if (p.segundos >= 45) {
      p.estado = 'sin-correo'
      detener()
    }
  }, 2000)
}

// Cada paso de la barra: 'ok', 'activo', 'no' o 'pendiente'.
const pasos = computed(() => {
  const p = prueba.value
  if (!p) return []
  const filtrado = p.estado === 'filtrado'
  const llego = p.estado === 'listo'
  const sinCorreo = p.estado === 'sin-correo'
  return [
    { titulo: 'Publicado', detalle: 'en el tópico cep-cambios-oferta', estado: 'ok' },
    {
      titulo: filtrado ? 'La regla lo filtra' : 'Pasa la regla',
      detalle: filtrado ? 'pide 10% o más; solo lo guarda la auditoría' : 'SNS lo copia a cep-notificaciones',
      estado: filtrado ? 'no' : 'ok',
    },
    {
      titulo: 'notification-service',
      detalle: filtrado ? 'no recibe nada' : llego ? 'buscó quién la sigue' : sinCorreo ? 'no respondió' : `procesando… ${p.segundos} s`,
      estado: filtrado ? 'pendiente' : llego ? 'ok' : sinCorreo ? 'no' : 'activo',
    },
    {
      titulo: filtrado ? 'Sin correo' : llego ? 'Correo enviado' : sinCorreo ? 'No llegó' : 'Correo',
      detalle: filtrado ? 'correcto: no era importante' : llego ? 'abierto en la bandeja' : sinCorreo ? 'revisa la DLQ de avisos' : '',
      estado: filtrado ? 'pendiente' : llego ? 'ok' : sinCorreo ? 'no' : 'pendiente',
    },
  ]
})

const irABandeja = () => document.getElementById('correos')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
</script>

<template>
  <div class="probar-flujo">
    <SimularAviso @publicado="alPublicar" />

    <ol v-if="prueba" class="pasos" aria-live="polite" :aria-label="`Recorrido de: ${prueba.caso.titulo}`">
      <li v-for="(paso, i) in pasos" :key="i" :class="paso.estado">
        <span class="marca" aria-hidden="true">{{ { ok: '✓', no: '✗', activo: '…', pendiente: '·' }[paso.estado] }}</span>
        <strong>{{ paso.titulo }}</strong>
        <small>{{ paso.detalle }}</small>
      </li>
    </ol>
    <button v-if="prueba?.estado === 'listo'" type="button" class="ver" @click="irABandeja">Ver el correo ↓</button>
  </div>
</template>

<style scoped>
.probar-flujo { display: grid; gap: var(--cep-sp-3); margin-top: var(--cep-sp-4); }
.pasos { list-style: none; padding: 0; margin: 0; display: grid; gap: var(--cep-sp-2); grid-template-columns: minmax(0, 1fr); }
@media (min-width: 720px) { .pasos { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
.pasos li { display: grid; gap: 2px; padding: var(--cep-sp-2) var(--cep-sp-3); border-radius: var(--cep-r-md); border: 1px solid var(--cep-line); font-size: var(--cep-fs-sm); }
.pasos small { color: var(--cep-muted); }
.pasos .marca { font-weight: 700; font-size: var(--cep-fs-md); }
.pasos .ok { border-color: var(--cep-exito); background: color-mix(in srgb, var(--cep-exito) 8%, transparent); }
.pasos .ok .marca { color: var(--cep-exito); }
.pasos .activo { border-color: var(--cep-accent); }
.pasos .activo .marca { color: var(--cep-accent); }
.pasos .no { border-color: var(--cep-line-fuerte); border-style: dashed; }
.pasos .pendiente { opacity: 0.55; }
.ver {
  justify-self: start; font: inherit; font-size: var(--cep-fs-sm); font-weight: 600; color: var(--cep-accent);
  background: none; border: 0; padding: 0; cursor: pointer;
}
.ver:focus-visible { outline: 2px solid var(--cep-accent); outline-offset: 2px; }
</style>
