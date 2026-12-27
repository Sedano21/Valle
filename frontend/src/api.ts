import { useCallback, useEffect, useRef, useState } from 'react'

// Las filas llegan del servidor ya validadas; cada pantalla usa los campos que muestra.
export type Fila = Record<string, any>

export class ErrorApi extends Error {
  constructor(
    mensaje: string,
    readonly estado: number,
  ) {
    super(mensaje)
  }
}

const versiones = new EventTarget()
/** Tras cada cambio, todas las consultas visibles se vuelven a pedir. */
export const avisarCambio = () => versiones.dispatchEvent(new Event('cambio'))

async function pedir(metodo: string, ruta: string, cuerpo?: unknown) {
  const esForm = cuerpo instanceof FormData
  let r: Response
  try {
    r = await fetch(`/api${ruta}`, {
      method: metodo,
      headers: { 'X-Requested-With': 'valle', ...(cuerpo !== undefined && !esForm ? { 'Content-Type': 'application/json' } : {}) },
      body: esForm ? cuerpo : cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    })
  } catch {
    throw new ErrorApi('Sin conexión. Revisa el internet e inténtalo otra vez', 0)
  }
  const datos = await r.json().catch(() => null)
  if (!r.ok) {
    if (r.status === 401 && ruta !== '/sesion') versiones.dispatchEvent(new Event('sesion'))
    throw new ErrorApi(typeof datos?.detail === 'string' ? datos.detail : 'El servidor no pudo completar la acción', r.status)
  }
  return datos
}

async function cambiar(metodo: string, ruta: string, cuerpo?: unknown) {
  const r = await pedir(metodo, ruta, cuerpo)
  avisarCambio()
  return r
}

export const api = {
  get: (ruta: string) => pedir('GET', ruta),
  /** Cálculos que usan POST pero no guardan nada. */
  calcular: (ruta: string, cuerpo: unknown) => pedir('POST', ruta, cuerpo),
  post: (ruta: string, cuerpo?: unknown) => cambiar('POST', ruta, cuerpo),
  put: (ruta: string, cuerpo: unknown) => cambiar('PUT', ruta, cuerpo),
  patch: (ruta: string, cuerpo: unknown) => cambiar('PATCH', ruta, cuerpo),
  borrar: (ruta: string) => cambiar('DELETE', ruta),
  subir: (ruta: string, archivo: File, campos: Record<string, string | number> = {}) => {
    const f = new FormData()
    Object.entries(campos).forEach(([k, v]) => f.set(k, String(v)))
    f.set('archivo', archivo)
    return cambiar('POST', ruta, f)
  },
}

export function alPerderSesion(fn: () => void) {
  versiones.addEventListener('sesion', fn)
  return () => versiones.removeEventListener('sesion', fn)
}

/** Lee una ruta y la mantiene al día. Con `null` no consulta nada. */
export function useDatos<T = Fila>(ruta: string | null): { d: T | null; error: string | null; recargar: () => void } {
  const [estado, setEstado] = useState<{ ruta: string | null; d: T | null; error: string | null }>({ ruta: null, d: null, error: null })
  const turno = useRef(0)
  const recargar = useCallback(() => {
    if (!ruta) return
    const mio = ++turno.current
    api.get(ruta).then(
      (d) => mio === turno.current && setEstado({ ruta, d, error: null }),
      (e: Error) => mio === turno.current && setEstado((x) => ({ ruta, d: x.ruta === ruta ? x.d : null, error: e.message })),
    )
  }, [ruta])
  useEffect(() => {
    recargar()
    versiones.addEventListener('cambio', recargar)
    const alVolver = () => document.visibilityState === 'visible' && recargar()
    document.addEventListener('visibilitychange', alVolver)
    return () => {
      turno.current++
      versiones.removeEventListener('cambio', recargar)
      document.removeEventListener('visibilitychange', alVolver)
    }
  }, [recargar])
  const vigente = estado.ruta === ruta
  return { d: vigente ? estado.d : null, error: vigente ? estado.error : null, recargar }
}

export const verPdf = (ruta: string) => window.open(`/api${ruta}`, '_blank', 'noopener')
