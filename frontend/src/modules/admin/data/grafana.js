// Enlaces al tablero de Grafana (infra/monitoreo/grafana/tableros/cacha-el-precio.json)
// con el panel y la búsqueda ya puestos: el panel de admin dice QUÉ pasó, y
// Grafana muestra el detalle (los logs de Loki, las métricas de CloudWatch).
//
// Grafana no está expuesto a internet: escucha en la EC2 y se entra por túnel
// SSH (docs/OPERAR-EN-AWS.md › Monitoreo), así que por defecto se abre en
// localhost:3000. VITE_GRAFANA_URL lo cambia si el túnel usa otro puerto.
const BASE = (import.meta.env.VITE_GRAFANA_URL || 'http://localhost:3000').replace(/\/$/, '')
const TABLERO = 'cacha-el-precio'

// Los paneles del tablero que se enlazan desde el panel de admin.
export const PANELES = {
  logsDeUnBarrido: 26, // Loki: «Seguir un correlationId»
  kinesisEntran: 21, // CloudWatch: precios que entran al stream
  kinesisAtraso: 22, // CloudWatch: atraso del lector (IteratorAge)
  sqsEsperando: 23, // CloudWatch: mensajes esperando
  dlq: 24, // CloudWatch: mensajes en las DLQ
}

const tiempo = (t) => (t instanceof Date ? t.getTime() : t)

/**
 * URL de un panel del tablero.
 * @param {{ panel: number, desde?: Date|string, hasta?: Date|string, correlationId?: string }} op
 */
export function enlaceGrafana({ panel, desde = 'now-24h', hasta = 'now', correlationId } = {}) {
  const q = new URLSearchParams({ orgId: '1', from: String(tiempo(desde)), to: String(tiempo(hasta)) })
  if (correlationId) q.set('var-correlationId', correlationId)
  if (panel) q.set('viewPanel', `panel-${panel}`)
  return `${BASE}/d/${TABLERO}/?${q}`
}
