<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import BandejaCorreos from '@/modules/admin/components/BandejaCorreos.vue'
import MapaFlujo from '@/modules/admin/components/MapaFlujo.vue'
import ResumenDlq from '@/modules/admin/components/ResumenDlq.vue'
import SimularAviso from '@/modules/admin/components/SimularAviso.vue'
import * as api from '@/modules/admin/services/mensajeria.service'

// Flujo 2: el «exchange». El mapa es la respuesta a «¿dónde está el exchange?»:
// los dos tópicos SNS reparten copias a las colas y cada flecha lleva su regla
// (la filter policy de la suscripción), leída en vivo de AWS.
//
// «Probar» publica un cambio inventado y el recorrido se ilumina EN el mapa:
// verde por donde pasó, una ✗ en la regla que lo frenó, y cuando el correo
// aparece en la bandeja, llega hasta Gmail.
const props = defineProps({
  colas: { type: Array, default: () => [] },
  topicos: { type: Array, default: () => [] },
  ocupado: { type: Boolean, default: false },
  actualizado: { type: Date, default: null },
})
defineEmits(['redrive'])

const cola = (nombre) => props.colas.find((c) => c.nombre === nombre)
const topico = (nombre) => props.topicos.find((t) => t.nombre === nombre)
const n = (x) => (x ?? 0).toLocaleString('es-CL')
const dlqAvisos = computed(() => cola('cep-notificaciones-dlq'))
const dlqAudit = computed(() => cola('cep-auditoria-precios-dlq'))

// La regla de una suscripción, corta para que quepa sobre su flecha.
const TIPO_CORTO = { 'precio.bajo': 'baja', 'oferta.agotada': 'agotado', 'oferta.repuesta': 'repuesto', 'cuenta.creada': 'cuenta nueva' }
function reglaCorta(filtro) {
  if (!filtro) return 'sin filtro: todo'
  const ramas = Array.isArray(filtro.$or) ? filtro.$or : [filtro]
  return ramas
    .map((r) => {
      const tipos = (r.type ?? []).map((t) => TIPO_CORTO[t] ?? t).join(' · ')
      const umbral = (r.discountPct ?? []).find((c) => c?.numeric)?.numeric
      return umbral ? `${tipos} ${umbral[0].replace('>=', '≥')}${umbral[1]}%` : tipos
    })
    .join(' · ')
}
const reglaDe = (top, cola) =>
  topico(top)?.suscripciones?.find((s) => s.cola === cola)

// ── La prueba: qué se iluminó ──────────────────────────────────────────────
const prueba = ref(null) // { caso, estado: 'viajando' | 'llego' | 'filtrado' | 'sin-correo', segundos, para }
const correoDePrueba = ref(null)
let reloj = null
const detener = () => {
  clearInterval(reloj)
  reloj = null
}
onBeforeUnmount(detener)

function alPublicar({ eventId, caso }) {
  detener()
  prueba.value = { caso, estado: caso.llega ? 'viajando' : 'filtrado', segundos: 0, para: null }
  if (!caso.llega) return
  reloj = setInterval(async () => {
    const p = prueba.value
    p.segundos += 2
    try {
      const correo = (await api.listarCorreos()).find((c) => c.eventId === eventId)
      if (correo) {
        p.estado = 'llego'
        p.para = correo.para
        detener()
        correoDePrueba.value = { id: correo.id, eventId }
        return
      }
    } catch {
      // Se reintenta en 2 s.
    }
    if (p.segundos >= 45) {
      p.estado = 'sin-correo'
      detener()
    }
  }, 2000)
}

const nodos = computed(() => {
  const p = prueba.value
  const llega = p && p.caso.llega
  const notif = cola('cep-notificaciones')
  const audit = cola('cep-auditoria-precios')
  return [
    { id: 'product', col: 1, fila: 1, filas: 2, tipo: 'servicio', titulo: 'Catálogo', tecnico: 'product-service', estado: p ? 'pasa' : undefined },
    { id: 'gateway', col: 1, fila: 3, tipo: 'servicio', titulo: 'API Gateway', tecnico: 'al crear una cuenta' },
    { id: 'cambios', col: 3, fila: 1, filas: 2, tipo: 'topico', titulo: 'Cambios de oferta', tecnico: 'cep-cambios-oferta', estado: p ? 'pasa' : undefined },
    { id: 'cuentas', col: 3, fila: 3, tipo: 'topico', titulo: 'Cuentas nuevas', tecnico: 'cep-cuentas' },
    {
      id: 'audit', col: 5, fila: 1, tipo: 'cola', titulo: 'Auditoría', tecnico: 'cep-auditoria-precios',
      cifra: n((audit?.mensajesVisibles ?? 0) + (audit?.mensajesEnVuelo ?? 0)), etiqueta: 'en cola', estado: p ? 'pasa' : undefined,
      insignia: dlqAudit.value ? { texto: `DLQ ${n(dlqAudit.value.mensajesVisibles)}`, alerta: dlqAudit.value.mensajesVisibles > 0 } : undefined,
    },
    {
      id: 'notif', col: 5, fila: 2, filas: 2, tipo: 'cola', titulo: 'Avisos por enviar', tecnico: 'cep-notificaciones',
      cifra: n((notif?.mensajesVisibles ?? 0) + (notif?.mensajesEnVuelo ?? 0)), etiqueta: 'en cola',
      insignia: dlqAvisos.value ? { texto: `DLQ ${n(dlqAvisos.value.mensajesVisibles)}`, alerta: dlqAvisos.value.mensajesVisibles > 0 } : undefined,
      estado: llega ? 'pasa' : p ? 'apagada' : undefined,
    },
    { id: 'historial', col: 7, fila: 1, tipo: 'servicio', titulo: 'Historial de cambios', tecnico: 'product-service', estado: p ? 'pasa' : undefined },
    {
      id: 'notification', col: 7, fila: 2, filas: 2, tipo: 'servicio', titulo: 'Arma el correo', tecnico: 'notification-service',
      estado: p?.estado === 'llego' ? 'pasa' : p?.estado === 'viajando' ? 'activa' : p ? 'apagada' : undefined,
    },
    {
      id: 'gmail', col: 9, fila: 2, filas: 2, tipo: 'externo', titulo: 'Gmail', tecnico: 'SMTP',
      cifra: p?.estado === 'llego' ? '✓' : undefined, etiqueta: p?.estado === 'llego' ? `enviado a ${p.para}` : '',
      estado: p?.estado === 'llego' ? 'pasa' : p ? 'apagada' : undefined,
    },
  ]
})

const aristas = computed(() => {
  const p = prueba.value
  const llega = p && p.caso.llega
  const viajando = p?.estado === 'viajando'
  const llego = p?.estado === 'llego'
  return [
    { de: 'product', a: 'cambios', etiqueta: '1 vez', estado: p ? 'pasa' : undefined },
    { de: 'gateway', a: 'cuentas' },
    { de: 'cambios', a: 'audit', posicion: 0.55, etiqueta: reglaCorta(reglaDe('cep-cambios-oferta', 'cep-auditoria-precios')?.filtro), estado: p ? 'pasa' : undefined },
    {
      de: 'cambios', a: 'notif', posicion: 0.5, etiqueta: reglaCorta(reglaDe('cep-cambios-oferta', 'cep-notificaciones')?.filtro),
      estado: llega ? 'pasa' : p ? 'bloqueada' : undefined,
    },
    { de: 'cuentas', a: 'notif', posicion: 0.55, etiqueta: reglaCorta(reglaDe('cep-cuentas', 'cep-notificaciones')?.filtro) },
    { de: 'audit', a: 'historial', estado: p ? 'pasa' : undefined },
    { de: 'notif', a: 'notification', estado: llego ? 'pasa' : viajando ? 'activa' : undefined },
    { de: 'notification', a: 'gmail', estado: llego ? 'pasa' : undefined },
  ]
})

const resultado = computed(() => {
  const p = prueba.value
  if (!p) return null
  if (p.estado === 'filtrado') return { clase: 'no', texto: `«${p.caso.titulo}»: la regla lo frenó (pide 10% o más). Solo quedó en la auditoría; no sale correo.` }
  if (p.estado === 'viajando') return { clase: 'va', texto: `«${p.caso.titulo}»: pasó la regla. notification-service está armando el correo… ${p.segundos} s` }
  if (p.estado === 'llego') return { clase: 'si', texto: `«${p.caso.titulo}»: correo enviado a ${p.para} en ${p.segundos} s. Está abierto abajo.` }
  return { clase: 'no', texto: 'No apareció el correo en 45 s. Revisa la DLQ de avisos.' }
})
</script>

<template>
  <div class="vista">
    <div class="probar">
      <div>
        <h3>Probar el exchange</h3>
        <p class="muted">Publica un cambio inventado y míralo recorrer el mapa. Si pasa la regla, el correo sale de
          verdad y aparece abajo.</p>
      </div>
      <SimularAviso @publicado="alPublicar" />
    </div>

    <MapaFlujo :nodos="nodos" :aristas="aristas" plantilla="minmax(0,1fr) 5.5rem minmax(0,1fr) 9.5rem minmax(0,1fr) 2.5rem minmax(0,1fr) 2.5rem minmax(0,1fr)" />
    <p v-if="resultado" class="resultado" :class="resultado.clase" role="status">{{ resultado.texto }}</p>

    <ResumenDlq v-if="dlqAvisos?.mensajesVisibles" :cola="dlqAvisos" :ocupado="ocupado" @redrive="$emit('redrive', $event)" />
    <ResumenDlq v-if="dlqAudit?.mensajesVisibles" :cola="dlqAudit" :ocupado="ocupado" @redrive="$emit('redrive', $event)" />

    <BandejaCorreos id="correos" class="correos" :actualizado="actualizado" :destacado="correoDePrueba" />
  </div>
</template>

<style scoped>
.probar { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: var(--cep-sp-3) var(--cep-sp-6); margin-bottom: var(--cep-sp-4); }
.probar h3 { margin: 0; }
.probar p { margin: var(--cep-sp-1) 0 0; font-size: var(--cep-fs-sm); }
.resultado { margin: var(--cep-sp-3) 0 0; padding: var(--cep-sp-2) var(--cep-sp-3); border-radius: var(--cep-r-md); font-size: var(--cep-fs-sm); border: 1px solid; }
.resultado.si { color: var(--cep-exito); background: color-mix(in srgb, var(--cep-exito) 6%, transparent); }
.resultado.va { color: var(--cep-accent); }
.resultado.no { color: var(--cep-alerta); background: color-mix(in srgb, var(--cep-alerta) 5%, transparent); }
.correos { margin-top: var(--cep-sp-8); }
</style>
