<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BaseButton from '@/shared/components/BaseButton.vue'
import BandejaCorreos from '@/modules/admin/components/BandejaCorreos.vue'
import PanelKinesis from '@/modules/admin/components/PanelKinesis.vue'
import ProbarFlujo2 from '@/modules/admin/components/ProbarFlujo2.vue'
import ReglasTopico from '@/modules/admin/components/ReglasTopico.vue'
import SeguirBarrido from '@/modules/admin/components/SeguirBarrido.vue'
import TablaColas from '@/modules/admin/components/TablaColas.vue'
import { FLUJOS, esDeUnFlujo, sinPrefijo } from '@/modules/admin/data/flujos'
import * as api from '@/modules/admin/services/mensajeria.service'

// Panel de la mensajeria (EP3, T12): colas, topicos y reglas de distribucion,
// los mensajes apartados en una DLQ y su redrive. Toda la logica y la
// validacion viven en el gateway (T11); aca se muestra lo que responde.
//
// Desde el 02-12 es una pagina con tres pestañas, una por flujo: arriba tres
// tarjetas con el estado de cada uno, y al elegir una se ve solo ese flujo con
// todo lo suyo (el 1 con «Seguir un barrido», el 2 con la prueba y los correos,
// el 3 con Kinesis en vivo). Antes era una sola pagina larguisima. La pestaña
// queda en la URL (#ingesta, #avisos, #kinesis) para recargar o enlazarla.
//
// El panel solo mira: colas, topicos y reglas son de Terraform
// (infra/mensajeria/topologia.json). El redrive se queda: mueve mensajes, no
// toca la infraestructura.

const PESTANAS = [
  { id: 'ingesta', flujo: 'flujo1', nombre: 'Ingesta', que: 'SQS · las ofertas del scraper al catálogo' },
  { id: 'avisos', flujo: 'flujo2', nombre: 'Avisos', que: 'SNS + SQS · el exchange y los correos' },
  { id: 'kinesis', flujo: 'flujo3', nombre: 'Kinesis', que: 'Stream · el historial y el precio habitual' },
]
const flujoDe = (p) => FLUJOS.find((f) => f.id === p.flujo)

const route = useRoute()
const router = useRouter()
const desdeHash = () => PESTANAS.find((p) => `#${p.id}` === route.hash)?.id ?? 'ingesta'
const activa = ref(desdeHash())
watch(() => route.hash, () => (activa.value = desdeHash()))
function elegir(id) {
  activa.value = id
  router.replace({ hash: `#${id}` })
}
const pestana = computed(() => PESTANAS.find((p) => p.id === activa.value))
const flujo = computed(() => flujoDe(pestana.value))

// ── Datos de la mensajeria (se refrescan cada 10 s) ───────────────────────
const colas = ref([])
const topicos = ref([])
const topologia = ref(null)
const kinesis = ref(null)
const cargando = ref(false)
const error = ref('')
const aviso = ref('')
const actualizado = ref(null)

async function cargar() {
  cargando.value = true
  try {
    const [c, t, topo] = await Promise.all([api.listarColas(), api.listarTopicos(), api.compararTopologia()])
    colas.value = c
    topicos.value = t
    topologia.value = topo
    error.value = ''
    actualizado.value = new Date()
  } catch (e) {
    error.value = api.leerError(e).mensaje
  } finally {
    cargando.value = false
  }
}

// Solo los contadores, para la tarjeta de Kinesis. El detalle lo trae PanelKinesis.
async function cargarKinesis() {
  try {
    kinesis.value = await api.verKinesis(1)
  } catch {
    kinesis.value = null
  }
}

let reloj = null
let relojKinesis = null
const visible = () => document.visibilityState === 'visible'
onMounted(() => {
  cargar()
  cargarKinesis()
  reloj = setInterval(() => visible() && cargar(), 10000)
  relojKinesis = setInterval(() => visible() && cargarKinesis(), 30000)
})
onBeforeUnmount(() => {
  clearInterval(reloj)
  clearInterval(relojKinesis)
})

const colasDe = (f) => f.colas.map((n) => colas.value.find((c) => sinPrefijo(c.nombre) === n)).filter(Boolean)
const topicosDe = (f) => f.topicos.map((n) => topicos.value.find((t) => sinPrefijo(t.nombre) === n)).filter(Boolean)
const colasSueltas = computed(() => colas.value.filter((c) => !esDeUnFlujo(c.nombre)))
const topicosSueltos = computed(() => topicos.value.filter((t) => !esDeUnFlujo(t.nombre)))
const hora = computed(() => actualizado.value?.toLocaleTimeString('es-CL') ?? '')
const n = (x) => (x ?? 0).toLocaleString('es-CL')

// El estado de cada tarjeta: sus números y si alguna DLQ tiene mensajes.
function estadoDe(p) {
  const f = flujoDe(p)
  const suyas = colasDe(f)
  const enDlq = suyas.filter((c) => c.esDlqDe.length).reduce((s, c) => s + c.mensajesVisibles, 0)
  const enCola = suyas.filter((c) => !c.esDlqDe.length).reduce((s, c) => s + c.mensajesVisibles + c.mensajesEnVuelo, 0)
  let cifras
  if (p.id === 'ingesta') cifras = [[n(enCola), 'en cola'], [n(enDlq), 'en DLQ']]
  else if (p.id === 'avisos') cifras = [[n(topicosDe(f).length), 'tópicos'], [n(enCola), 'por enviar'], [n(enDlq), 'en DLQ']]
  else {
    const k = kinesis.value?.contadores
    cifras = [[k ? n(k.procesados24h) : '·', 'lecturas en 24 h'], [n(enDlq), 'en DLQ']]
  }
  return { cifras, alerta: enDlq > 0 }
}

// ── Mensajes apartados (DLQ) y redrive ────────────────────────────────────
const revisando = ref(null)
const mensajes = ref([])
const errorMensajes = ref('')
const ocupado = ref(false)
// El visor se abre bajo la tabla de la pestaña donde se pidió.
const revisandoAca = computed(() => revisando.value && flujo.value.colas.includes(sinPrefijo(revisando.value)))
const revisandoSuelta = computed(() => revisando.value && !esDeUnFlujo(revisando.value))

async function verMensajes(cola) {
  revisando.value = cola
  mensajes.value = []
  errorMensajes.value = ''
  try {
    mensajes.value = await api.verMensajes(cola)
  } catch (e) {
    errorMensajes.value = api.leerError(e).mensaje
  }
}

async function reprocesar(dlq) {
  ocupado.value = true
  aviso.value = ''
  try {
    const r = await api.reprocesar(dlq)
    aviso.value =
      r.mensajesMovidos === null
        ? `Redrive en curso: los mensajes de ${dlq} vuelven a ${r.destino}.`
        : `${r.mensajesMovidos} mensaje(s) de ${dlq} devuelto(s) a ${r.destino}.`
    await cargar()
    if (revisando.value === dlq) await verMensajes(dlq)
  } catch (e) {
    aviso.value = api.leerError(e).mensaje
  } finally {
    ocupado.value = false
  }
}

// El motivo de cada mensaje apartado, agrupado: «23 × política: …».
const motivos = computed(() => {
  const cuenta = new Map()
  for (const m of mensajes.value) {
    const k = m.diagnostico['error-reason'] ?? 'sin diagnóstico'
    cuenta.set(k, (cuenta.get(k) ?? 0) + 1)
  }
  return [...cuenta.entries()].sort((a, b) => b[1] - a[1])
})

// El correo que acaba de generar «Probar el flujo 2»: la bandeja lo abre.
const correoDePrueba = ref(null)
</script>

<template>
  <section class="panel">
    <header class="cabeza">
      <div>
        <p class="eyebrow">Administración</p>
        <h1 class="display">Mensajería</h1>
        <p class="muted bajada">
          Los servicios no se llaman directo: se dejan mensajes. Tres flujos, cada uno con la herramienta de AWS que
          le corresponde.
        </p>
      </div>
      <div class="barra">
        <BaseButton tamano="chico" :disabled="cargando" @click="cargar()">Refrescar</BaseButton>
        <span v-if="hora" class="muted" role="status">Actualizado {{ hora }} · cada 10 s</span>
        <span v-if="topologia" class="estado" :class="topologia.sincronizada ? 'ok' : 'alerta'"
          title="Compara lo que existe en AWS con lo declarado en infra/mensajeria/topologia.json">
          {{ topologia.sincronizada ? 'AWS = topologia.json' : 'AWS distinto de topologia.json' }}
        </span>
      </div>
    </header>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="aviso" role="status" class="aviso">{{ aviso }}</p>

    <!-- ═════════ Las tres pestañas, con el estado de cada flujo ═════════ -->
    <nav class="pestanas" role="tablist" aria-label="Flujos de mensajería">
      <button v-for="(p, i) in PESTANAS" :id="`tab-${p.id}`" :key="p.id" type="button" role="tab" class="pestana"
        :class="{ activa: activa === p.id }" :aria-selected="activa === p.id" :aria-controls="`panel-${p.id}`"
        @click="elegir(p.id)">
        <span class="pestana__cabeza">
          <span class="pestana__num">{{ i + 1 }}</span>
          <strong>{{ p.nombre }}</strong>
          <span class="punto" :class="estadoDe(p).alerta ? 'alerta' : 'ok'"
            :title="estadoDe(p).alerta ? 'Hay mensajes apartados en su DLQ' : 'Sin fallas'" />
        </span>
        <span class="pestana__que">{{ p.que }}</span>
        <span class="pestana__cifras">
          <span v-for="[valor, etiqueta] in estadoDe(p).cifras" :key="etiqueta"
            :class="{ rojo: etiqueta === 'en DLQ' && valor !== '0' }">
            <b>{{ valor }}</b> {{ etiqueta }}
          </span>
        </span>
      </button>
    </nav>

    <!-- ═════════ La pestaña elegida ═════════ -->
    <section :id="`panel-${pestana.id}`" :key="pestana.id" role="tabpanel" :aria-labelledby="`tab-${pestana.id}`"
      class="contenido">
      <h2 class="titulo">{{ flujo.titulo }}</h2>
      <p class="resumen">{{ flujo.resumen }}</p>
      <details class="plegable">
        <summary>Paso a paso</summary>
        <ol>
          <li v-for="paso in flujo.pasos" :key="paso">{{ paso }}</li>
        </ol>
      </details>
      <details v-if="flujo.porQue" class="plegable">
        <summary>¿Por qué Kinesis y no otra cola?</summary>
        <ul>
          <li v-for="[titulo, texto] in flujo.porQue" :key="titulo"><strong>{{ titulo }}.</strong> {{ texto }}</li>
        </ul>
      </details>

      <!-- Avisos: el exchange va primero, es lo que se explica. -->
      <template v-if="pestana.id === 'avisos'">
        <h3 class="sub">El exchange: reglas de distribución</h3>
        <p class="exchange">
          <strong>¿Dónde está el «exchange»?</strong> SQS no tiene exchange: es solo una cola. En AWS ese papel lo
          cumple el <strong>tópico SNS</strong>. Igual que un exchange de RabbitMQ, recibe cada mensaje una sola vez y
          lo copia a las colas suscritas; la <em>filter policy</em> de cada suscripción hace de <em>binding</em>
          (decide qué copia llega a qué cola). Es un reparto <em>fanout</em> con filtro, que en RabbitMQ sería un
          exchange <em>headers</em>: se filtra por los atributos del mensaje (<code>type</code>,
          <code>discountPct</code>), no por el cuerpo.
        </p>
        <ReglasTopico v-for="t in topicosDe(flujo)" :key="t.nombre" :topico="t" />

        <h3 class="sub">Probar el flujo 2</h3>
        <p class="muted">
          Publica un cambio inventado en el tópico, como lo haría product-service, y mira si la regla lo deja pasar.
          Si pasa, el correo llega de verdad a tu Gmail y se abre en la bandeja de abajo.
        </p>
        <ProbarFlujo2 @correo="correoDePrueba = $event" />
      </template>

      <PanelKinesis v-if="pestana.id === 'kinesis'" />

      <h3 class="sub">Colas</h3>
      <TablaColas :colas="colasDe(flujo)" :ocupado="ocupado" :revisando="revisando"
        @ver="verMensajes" @redrive="reprocesar" />

      <div v-if="revisandoAca" class="visor">
        <div class="visor__cabeza">
          <h3>Mensajes en <code>{{ revisando }}</code></h3>
          <BaseButton variante="texto" tamano="chico" @click="revisando = null">Cerrar</BaseButton>
        </div>
        <p class="muted">Se leen sin borrarlos. SQS entrega una muestra de hasta 10 por lectura.</p>
        <p v-if="errorMensajes" role="alert" class="error">{{ errorMensajes }}</p>
        <p v-else-if="!mensajes.length" class="muted">No hay mensajes.</p>
        <template v-else>
          <ul class="motivos">
            <li v-for="[motivo, cuantos] in motivos" :key="motivo"><b>{{ cuantos }} ×</b> {{ motivo }}</li>
          </ul>
          <ul class="mensajes">
            <li v-for="m in mensajes" :key="m.messageId">
              <dl v-if="Object.keys(m.diagnostico).length">
                <template v-for="clave in ['error-type', 'error-reason', 'failed-by', 'failed-at']" :key="clave">
                  <dt>{{ clave }}</dt>
                  <dd>{{ m.diagnostico[clave] ?? '—' }}</dd>
                </template>
              </dl>
              <details>
                <summary>Ver el mensaje · recibido {{ m.vecesRecibido }} vez/veces</summary>
                <pre>{{ m.cuerpo }}</pre>
              </details>
            </li>
          </ul>
        </template>
      </div>

      <SeguirBarrido v-if="pestana.id === 'ingesta'" class="extra" />
      <BandejaCorreos v-if="pestana.id === 'avisos'" id="correos" class="extra" :actualizado="actualizado"
        :destacado="correoDePrueba" />
    </section>

    <!-- Lo que exista fuera de los flujos: hoy nada, todo es de Terraform. -->
    <section v-if="colasSueltas.length || topicosSueltos.length" class="sueltas">
      <h2>Fuera de los flujos</h2>
      <p class="muted">Recursos que no son de ningún flujo: probablemente creados a mano.</p>
      <TablaColas v-if="colasSueltas.length" :colas="colasSueltas" :ocupado="ocupado" :revisando="revisando"
        @ver="verMensajes" @redrive="reprocesar" />
      <ReglasTopico v-for="t in topicosSueltos" :key="t.nombre" :topico="t" />
      <p v-if="revisandoSuelta" class="muted">Mensajes en <code>{{ revisando }}</code>: {{ mensajes.length }}.</p>
    </section>
    <p class="pie muted">
      Este panel solo mira: colas, tópicos y reglas los maneja Terraform. Para cambiar algo se edita
      <code>infra/mensajeria/topologia.json</code> y se corre <code>./tools/tf.sh subir &lt;tu-nombre&gt;</code>.
    </p>
  </section>
</template>

<style scoped>
.cabeza { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: var(--cep-sp-4); }
.cabeza h1 { margin: 0; }
.bajada { margin: var(--cep-sp-2) 0 0; max-width: 60ch; }
.barra { display: flex; flex-wrap: wrap; gap: var(--cep-sp-3); align-items: center; }
.estado { font-size: var(--cep-fs-sm); padding: var(--cep-sp-05) var(--cep-sp-2); border-radius: var(--cep-r-pill); border: 1px solid; }
.estado.ok { color: var(--cep-exito); }
.estado.alerta { color: var(--cep-alerta); }
.error { color: var(--cep-alerta); }
.aviso { color: var(--cep-accent); }

/* ——— las tres tarjetas-pestaña ——— */
.pestanas { display: grid; gap: var(--cep-sp-3); grid-template-columns: minmax(0, 1fr); margin-top: var(--cep-sp-6); }
@media (min-width: 720px) { .pestanas { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
.pestana {
  display: grid; gap: var(--cep-sp-2); align-content: start; text-align: left; font: inherit; color: var(--cep-ink);
  padding: var(--cep-sp-4); border: 1px solid var(--cep-line); border-radius: var(--cep-r-lg);
  background: var(--cep-surface); cursor: pointer; position: relative;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.pestana:hover { border-color: var(--cep-line-fuerte); }
.pestana:focus-visible { outline: 2px solid var(--cep-accent); outline-offset: 2px; }
.pestana.activa { border-color: var(--cep-ink); box-shadow: inset 0 -3px 0 var(--cep-ink); }
.pestana__cabeza { display: flex; align-items: center; gap: var(--cep-sp-2); font-size: var(--cep-fs-lg); }
.pestana__num {
  display: inline-grid; place-items: center; width: 1.6rem; height: 1.6rem; border-radius: 50%;
  background: var(--cep-sunken); font-size: var(--cep-fs-sm); font-weight: 600;
}
.pestana.activa .pestana__num { background: var(--cep-ink); color: var(--cep-surface); }
.punto { width: 0.55rem; height: 0.55rem; border-radius: 50%; margin-left: auto; }
.punto.ok { background: var(--cep-exito); }
.punto.alerta { background: var(--cep-alerta); }
.pestana__que { font-size: var(--cep-fs-sm); color: var(--cep-muted); }
.pestana__cifras { display: flex; flex-wrap: wrap; gap: var(--cep-sp-1) var(--cep-sp-4); font-size: var(--cep-fs-sm); color: var(--cep-muted); }
.pestana__cifras b { color: var(--cep-ink); font-size: var(--cep-fs-md); font-variant-numeric: tabular-nums; }
.pestana__cifras .rojo, .pestana__cifras .rojo b { color: var(--cep-alerta); }

/* ——— el contenido de la pestaña ——— */
.contenido { margin-top: var(--cep-sp-6); padding-top: var(--cep-sp-6); border-top: 1px solid var(--cep-line); }
.titulo { margin: 0; }
.resumen { max-width: 75ch; }
.sub { margin-top: var(--cep-sp-8); }
.plegable { margin-top: var(--cep-sp-2); max-width: 85ch; }
.plegable summary { cursor: pointer; font-weight: 600; }
.plegable ol, .plegable ul { display: grid; gap: var(--cep-sp-1); padding-left: var(--cep-sp-6); }
.exchange { margin: var(--cep-sp-2) 0 var(--cep-sp-3); padding: var(--cep-sp-3); border-left: 3px solid var(--cep-accent); background: var(--cep-sunken); border-radius: var(--cep-r-sm); max-width: 85ch; }
.extra { margin-top: var(--cep-sp-10); padding-top: var(--cep-sp-6); border-top: 1px dashed var(--cep-line); }
code, pre { font-family: var(--cep-font-mono); font-size: var(--cep-fs-sm); }
pre { overflow-x: auto; padding: var(--cep-sp-3); background: var(--cep-sunken); border-radius: var(--cep-r-md); }

/* ——— visor de una DLQ ——— */
.visor { margin-top: var(--cep-sp-4); padding: var(--cep-sp-4); border: 1px solid var(--cep-line); border-radius: var(--cep-r-lg); background: var(--cep-surface); }
.visor__cabeza { display: flex; justify-content: space-between; align-items: center; gap: var(--cep-sp-2); }
.visor__cabeza h3 { margin: 0; }
.motivos { list-style: none; padding: 0; margin: var(--cep-sp-3) 0; display: grid; gap: var(--cep-sp-1); }
.motivos li { font-size: var(--cep-fs-sm); padding: var(--cep-sp-1) var(--cep-sp-2); background: var(--cep-sunken); border-radius: var(--cep-r-sm); }
.mensajes { list-style: none; padding: 0; display: grid; gap: var(--cep-sp-2); max-height: 28rem; overflow-y: auto; }
.mensajes li { padding: var(--cep-sp-3); border: 1px solid var(--cep-line); border-radius: var(--cep-r-md); }
.mensajes summary { cursor: pointer; font-size: var(--cep-fs-sm); color: var(--cep-muted); margin-top: var(--cep-sp-2); }
dl { display: grid; grid-template-columns: minmax(0, max-content) minmax(0, 1fr); gap: var(--cep-sp-1) var(--cep-sp-3); margin: 0; }
dt { font-family: var(--cep-font-mono); font-size: var(--cep-fs-sm); color: var(--cep-muted); }
dd { margin: 0; overflow-wrap: anywhere; }

.sueltas { margin-top: var(--cep-sp-10); padding-top: var(--cep-sp-4); border-top: 1px solid var(--cep-line); }
.pie { margin-top: var(--cep-sp-10); font-size: var(--cep-fs-sm); }
</style>
