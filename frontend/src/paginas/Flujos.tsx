import { Play } from 'lucide-react'
import { useState } from 'react'
import { CARRILES, FLUJOS, type Carril, type Flujo } from '../flujos'
import { empezar } from '../recorrido'
import { useSesion } from '../sesion'
import { Btn, Card, Filtro, Pagina, Tag } from '../ui'

const CLASE = { decision: 'dec', auto: 'auto', fin: 'end' }
const NOMBRE = { decision: 'Decisión', auto: 'Automático', fin: 'Resultado' }

export default function Flujos() {
  const { yo } = useSesion()
  const mios = (f: Flujo) => f.pasos.some((p) => CARRILES[p.c].rol === yo.rol)
  const [ver, setVer] = useState('mios')
  const [abierto, setAbierto] = useState<string | null>(null)
  const f = FLUJOS.find((x) => x.codigo === abierto)
  if (f)
    return (
      <Pagina titulo={f.titulo} texto={`Flujo ${f.codigo} · ${f.area} · ${f.req.join(', ')}`} acciones={<><Btn onClick={() => setAbierto(null)}>Todos los flujos</Btn><Btn tipo="p" icono={Play} onClick={() => empezar(f.codigo)}>Recorrer en el sistema</Btn></>}>
        <Card titulo="Quién hace qué" sub="Toca un paso para ir a su pantalla"><Diagrama f={f} /></Card>
        <Card titulo="Qué se logra"><ul style={{ margin: 0, paddingLeft: 18 }}>{f.logra.map((x) => <li key={x}>{x}</li>)}</ul></Card>
      </Pagina>
    )
  const lista = FLUJOS.filter((x) => (ver === 'mios' ? mios(x) : ver === 'todos' || x.area === ver))
  return (
    <Pagina titulo="Flujos de trabajo" texto="Los 22 procesos de la empresa, paso a paso y en su pantalla real.">
      <Filtro v={ver} onV={setVer} ops={[['mios', 'Donde participo'], ['todos', 'Todos'], ['Gerencia', 'Gerencia'], ['Planta', 'Planta'], ['Administración', 'Administración']]} />
      <div className="grid g3">
        {lista.map((x) => (
          <button key={x.codigo} className="card fcard" onClick={() => setAbierto(x.codigo)}>
            <span className="code">{x.codigo}</span>
            <h4>{x.titulo}</h4>
            <span className="gain">{x.logra[0]}</span>
            <span className="foot"><Tag>{x.pasos.length} pasos</Tag>{mios(x) && <Tag c="ok">Participas</Tag>}</span>
          </button>
        ))}
      </div>
    </Pagina>
  )
}

function Diagrama({ f }: { f: Flujo }) {
  const carriles = [...new Set(f.pasos.map((p) => p.c))] as Carril[]
  const columnas = Math.max(...f.pasos.map((p) => p.col)) + 1
  return (
    <div className="lanes" tabIndex={0} role="group" aria-label="Diagrama del flujo">
      {carriles.map((c) => (
        <div className="lane" key={c} style={{ minWidth: 160 + columnas * 162 }}>
          <div className="lh">{CARRILES[c].t}</div>
          <div className="lt">
            {Array.from({ length: columnas }, (_, col) => {
              const i = f.pasos.findIndex((p) => p.c === c && p.col === col)
              if (i < 0) return <span key={col} className="node sp" aria-hidden />
              const p = f.pasos[i]
              return (
                <button key={col} className={`node ${p.tipo ? CLASE[p.tipo] : ''}`} onClick={() => empezar(f.codigo, i)}>
                  <span className="k"><span className="num">{i + 1}</span>{p.tipo && NOMBRE[p.tipo]}</span>
                  {p.t}
                </button>
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}
