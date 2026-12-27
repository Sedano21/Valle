const n2 = new Intl.NumberFormat('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const n0 = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 })
const ZONA = 'America/Lima'

export const soles = (v?: number | null) => (v === null || v === undefined ? '—' : `S/ ${n2.format(v)}`)
export const num = (v?: number | null) => (v === null || v === undefined ? '—' : n0.format(v))
export const pct = (v?: number | null) => (v === null || v === undefined ? '—' : `${n0.format(v)} %`)

/** Las fechas llegan como AAAA-MM-DD; se escriben sin pasar por zonas horarias. */
export const fecha = (v?: string | null) => (v ? `${v.slice(8, 10)}/${v.slice(5, 7)}/${v.slice(0, 4)}` : '—')
export const dia = (v?: string | null) => (v ? `${v.slice(8, 10)}/${v.slice(5, 7)}` : '—')
export const momento = (v?: string | null) =>
  v ? new Date(v).toLocaleString('es-PE', { timeZone: ZONA, day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }) : '—'

/** Hoy en Lima, sin importar la zona del teléfono. */
export const hoy = () => new Date().toLocaleDateString('en-CA', { timeZone: ZONA })
export const sumarDias = (f: string, n: number) => {
  const d = new Date(`${f}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}
export const nombreDia = (f: string) => new Date(`${f}T12:00:00Z`).toLocaleDateString('es-PE', { weekday: 'long', timeZone: 'UTC' })
export const nombreMes = (p: string) => new Date(`${p}-15T12:00:00Z`).toLocaleDateString('es-PE', { month: 'short', year: '2-digit', timeZone: 'UTC' })
export const enDias = (n: number) => (n < 0 ? `venció hace ${-n} d` : n === 0 ? 'vence hoy' : `en ${n} d`)
const TILDES: Record<string, string> = { PERDIDA: 'PÉRDIDA', SUPERVISION: 'SUPERVISIÓN', REPOSICION: 'REPOSICIÓN', DEVOLUCION: 'DEVOLUCIÓN', INSTITUCION: 'INSTITUCIÓN' }
export const legible = (t?: string | null) => {
  if (!t) return '—'
  const s = (TILDES[t] ?? t).replaceAll('_', ' ').toLowerCase()
  return s[0].toUpperCase() + s.slice(1)
}
export const iniciales = (n: string) => n.split(' ').slice(0, 2).map((x) => x[0]).join('')
/** Momento del servidor en la forma que espera un campo de fecha y hora, en hora de Lima. */
export const paraCita = (v?: string | null) => (v ? new Date(v).toLocaleString('sv-SE', { timeZone: ZONA }).slice(0, 16).replace(' ', 'T') : '')
/** Mes en curso como AAAA-MM, o desplazado n meses. */
export const mes = (n = 0) => {
  const [a, m] = hoy().split('-').map(Number)
  return new Date(Date.UTC(a, m - 1 + n, 1)).toISOString().slice(0, 7)
}
/** Cantidad con su unidad: 1 saco, 2 sacos, 40 kg. */
export const cant = (v: number, unidad: string) => {
  const u = unidad.toLowerCase()
  return `${num(v)} ${v === 1 || ['kg', 'und'].includes(u) ? u : `${u}s`}`
}
