import { AlertTriangle, Bell, Check, Info } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import type { Fila } from './api'
import { Vacio } from './ui'

const ASPECTO = {
  critico: { c: 'er', i: AlertTriangle }, aviso: { c: 'wa', i: Bell }, info: { c: 'b', i: Info }, ok: { c: 'ok', i: Check },
} as const

export function ListaAlertas({ alertas, alIr }: { alertas: Fila[]; alIr?: () => void }) {
  const ir = useNavigate()
  if (!alertas.length) return <Vacio>Todo al día. No hay nada pendiente.</Vacio>
  return (
    <div className="alist" style={{ padding: 0 }}>
      {alertas.map((a, i) => {
        const { c, i: I } = ASPECTO[a.nivel as keyof typeof ASPECTO]
        return (
          <button key={i} className="al" onClick={() => { alIr?.(); ir(`/${a.ruta}`) }}>
            <span className="ic" style={{ background: `var(--${c === 'b' ? 'blue' : c}2)`, color: `var(--${c === 'b' ? 'blue' : c}T)` }}><I className="i" /></span>
            <div>
              <b>{a.titulo}</b>
              <span>{a.detalle}</span>
            </div>
          </button>
        )
      })}
    </div>
  )
}
