import { ArrowLeft, ArrowRight, X } from 'lucide-react'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { useNavigate } from 'react-router-dom'
import { CARRILES, FLUJOS, type Flujo } from './flujos'
import { ENTRADAS } from './menu'
import { useSesion } from './sesion'
import { Btn } from './ui'

type Estado = { flujo: Flujo; paso: number } | null
let estado: Estado = null
const oyentes = new Set<() => void>()
const poner = (e: Estado) => {
  estado = e
  oyentes.forEach((f) => f())
}
const suscribir = (f: () => void) => {
  oyentes.add(f)
  return () => oyentes.delete(f)
}
export const useRecorrido = () => ({ actual: useSyncExternalStore(suscribir, () => estado) })
export const empezar = (codigo: string, paso = 0) => poner({ flujo: FLUJOS.find((f) => f.codigo === codigo)!, paso })

/** Busca el elemento del paso, lo trae a la vista y sigue su posición mientras la pantalla carga o se mueve. */
function useFoco(g: string | undefined, activo: boolean, clave: string) {
  const [caja, setCaja] = useState<DOMRect | null>(null)
  useEffect(() => {
    setCaja(null)
    if (!g || !activo) return
    let visto: Element | null = null
    const medir = () => {
      const e = document.querySelector(`[data-g="${g}"]`)
      if (!e) return setCaja(null)
      if (e !== visto) {
        visto = e
        e.scrollIntoView({ block: e.getBoundingClientRect().height > innerHeight * 0.6 ? 'start' : 'center' })
      }
      const r = e.getBoundingClientRect()
      setCaja((c) => (c && c.x === r.x && c.y === r.y && c.width === r.width && c.height === r.height ? c : r))
    }
    const t = setInterval(medir, 150)
    addEventListener('scroll', medir, true)
    return () => {
      clearInterval(t)
      removeEventListener('scroll', medir, true)
    }
  }, [clave])
  return caja
}

export function Recorrido({ actual }: { actual: Estado }) {
  const ir = useNavigate()
  const { yo, puede } = useSesion()
  const p = actual?.flujo.pasos[actual.paso]
  const ruta = p?.ruta.split('?')[0]
  const permiso = ENTRADAS.find((e) => e.ruta === ruta)?.permiso
  const visible = !!p && (!permiso || puede(permiso))
  const clave = actual ? `${actual.flujo.codigo}-${actual.paso}` : ''
  const caja = useFoco(p?.g, visible, clave)
  useEffect(() => {
    if (p && visible) ir(`/${p.ruta}`)
  }, [clave])
  useEffect(() => {
    if (!actual) return
    const tecla = (e: KeyboardEvent) => e.key === 'Escape' && !document.querySelector('dialog[open]') && poner(null)
    addEventListener('keydown', tecla)
    return () => removeEventListener('keydown', tecla)
  }, [actual])
  if (!actual || !p) return null
  const { flujo, paso } = actual
  const quien = CARRILES[p.c]
  const mover = (n: number) => poner({ flujo, paso: n })
  const ultimo = paso === flujo.pasos.length - 1
  return (
    <>
      {caja && <div className="foco" style={{ left: caja.x - 6, top: caja.y - 6, width: caja.width + 12, height: caja.height + 12 }} />}
      <aside className="guia" role="dialog" aria-label={`Recorrido ${flujo.codigo}`}>
        <div className="fila">
          <span className="chico">{flujo.codigo} · paso {paso + 1} de {flujo.pasos.length}</span>
          <button className="ib fin" aria-label="Salir del recorrido" onClick={() => poner(null)}><X className="i" /></button>
        </div>
        <div className="prog">{flujo.pasos.map((_, i) => <i key={i} className={i <= paso ? 'on' : ''} />)}</div>
        <div aria-live="polite">
          <h4>{p.t}</h4>
          <p>{p.d}</p>
          <p style={{ marginTop: 6 }}>
            {quien.rol === yo.rol ? 'Este paso lo haces tú.' : p.c === 'sistema' ? 'Lo hace el sistema solo.' : `Lo hace: ${quien.t}.`}
            {!visible && ' Tu perfil no ve esa pantalla.'}
          </p>
        </div>
        <div className="fila">
          <Btn chico icono={ArrowLeft} desactivado={!paso} onClick={() => mover(paso - 1)}>Atrás</Btn>
          <span className="fin" />
          {ultimo ? <Btn chico tipo="p" onClick={() => { poner(null); ir('/flujos') }}>Terminar</Btn> : <Btn chico tipo="p" icono={ArrowRight} onClick={() => mover(paso + 1)}>Siguiente</Btn>}
        </div>
      </aside>
    </>
  )
}
