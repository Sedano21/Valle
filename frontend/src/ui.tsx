import {
  AlertTriangle, Check, Info, X, type LucideIcon,
} from 'lucide-react'
import {
  Component, createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode,
} from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, useDatos, type Fila } from './api'
import { legible, momento } from './formato'

/** Convierte un título en la marca que usan los recorridos guiados para encontrarlo. */
export const marca = (t: string) => t.normalize('NFD').replace(/-/g, ' ').replace(/[^\w ]/g, '').trim().toLowerCase().replace(/ +/g, '-')

// ---------- piezas ----------
type BtnProps = {
  children: ReactNode
  onClick?: () => unknown
  icono?: LucideIcon
  tipo?: 'p' | 'g' | 'r'
  chico?: boolean
  desactivado?: boolean
  g?: string
  submit?: boolean
}
export function Btn({ children, onClick, icono: I, tipo, chico, desactivado, g, submit }: BtnProps) {
  const [ocupado, setOcupado] = useState(false)
  const { toast } = useUi()
  const pulsar = async (e: { stopPropagation: () => void }) => {
    e.stopPropagation()
    if (!onClick) return
    const r = onClick()
    if (!(r instanceof Promise)) return
    setOcupado(true)
    try {
      await r
    } catch (x) {
      toast((x as Error).message, true)
    } finally {
      setOcupado(false)
    }
  }
  return (
    <button type={submit ? 'submit' : 'button'} className={`btn ${tipo ?? ''} ${chico ? 'sm' : ''}`} disabled={desactivado || ocupado} onClick={pulsar} data-g={g}>
      {I && <I className="i" />}
      {children}
    </button>
  )
}

export function Pagina({ titulo, texto, acciones, children }: { titulo: string; texto?: ReactNode; acciones?: ReactNode; children: ReactNode }) {
  useEffect(() => {
    document.title = `${titulo} · Valle Grande`
  }, [titulo])
  return (
    <>
      <div className="ph1">
        <div>
          <h1>{titulo}</h1>
          {texto && <p>{texto}</p>}
        </div>
        {acciones && <div className="acts">{acciones}</div>}
      </div>
      <div className="sep">{children}</div>
    </>
  )
}

export function Card({ titulo, sub, accion, children, cuerpo = true }: { titulo?: string; sub?: ReactNode; accion?: ReactNode; children: ReactNode; cuerpo?: boolean }) {
  return (
    <section className="card" data-g={titulo && marca(titulo)}>
      {titulo && (
        <div className="ch">
          <h3>{titulo}</h3>
          {sub && <span className="s">{sub}</span>}
          {accion && <div className="r">{accion}</div>}
        </div>
      )}
      {cuerpo ? <div className="cb">{children}</div> : children}
    </section>
  )
}

export function Kpi({ l, v, d, onClick }: { l: string; v: ReactNode; d?: ReactNode; onClick?: () => void }) {
  const dentro = (
    <>
      <span className="l">{l}</span>
      <span className="v">{v}</span>
      {d && <span className="d">{d}</span>}
    </>
  )
  return onClick ? <button className="card kpi" onClick={onClick}>{dentro}</button> : <div className="card kpi">{dentro}</div>
}

const COLOR: Record<string, string> = {}
const poner = (c: string, estados: string) => estados.split(' ').forEach((e) => (COLOR[e] = c))
poner('ok', 'DISPONIBLE CONFORME ACEPTADA APROBADO APROBADA COBRADO PAGADA VALIDADA LISTO TERMINADA ENTREGADO REGULARIZADA COMPLETADA APLICADO CERRADO ENVIADO RECIBIDA')
poner('wa', 'CUARENTENA FUMIGACION POR_CONFIRMAR PENDIENTE PROPUESTA POR_SUBIR POR_CARGAR PARCIAL ABIERTO DECIDIDO OBSERVADO OBSERVADA ENVIADA SOLICITADA')
poner('er', 'BLOQUEADO DEVUELTO RECHAZADA RECHAZADO ANULADA ANULADO ERROR')
poner('b', 'PROGRAMADO PROGRAMADA EN_PRODUCCION EN_PROCESO EMITIDA CARGADO VALIDADO CON_TRANSPORTE CON_GUIA DESPACHADO FACTURADO SUBIDO')
const TEXTO: Record<string, string> = {
  INTERNO: 'Documento interno', FUMIGACION: 'En fumigación', CUARENTENA: 'En cuarentena', EN_PRODUCCION: 'En producción', CON_GUIA: 'Con guía',
  DECIDIDO: 'Falta nota de crédito', DESPACHADO: 'Despachado',
}
export function Estado({ e }: { e?: string | null }) {
  if (!e) return null
  return <Tag c={COLOR[e] ?? 'n'}>{TEXTO[e] ?? legible(e)}</Tag>
}
export const Tag = ({ c = 'n', children }: { c?: string; children: ReactNode }) => (
  <span className={`tag t-${c}`}>
    <i />
    {children}
  </span>
)

export const Nota = ({ c = 'b', children }: { c?: 'b' | 'wa' | 'er' | 'ok'; children: ReactNode }) => {
  const I = c === 'er' || c === 'wa' ? AlertTriangle : c === 'ok' ? Check : Info
  return (
    <div className={`note ${c}`}>
      <I className="i" />
      <div>{children}</div>
    </div>
  )
}
export const Dato = ({ l, children }: { l: string; children: ReactNode }) => (
  <div className="kv">
    <span>{l}</span>
    <b>{children ?? '—'}</b>
  </div>
)
export const Vacio = ({ children }: { children: ReactNode }) => <div className="empty">{children}</div>
export const Barra = ({ p, c = 'var(--sage)' }: { p: number; c?: string }) => (
  <div className="bar">
    <i style={{ width: `${Math.max(0, Math.min(100, p))}%`, background: c }} />
  </div>
)

/** Muestra carga y error de una consulta; si hay datos viejos en pantalla, los conserva. */
export function Espera({ q }: { q: { d: unknown; error: string | null; recargar: () => void } }) {
  if (q.error)
    return (
      <Nota c="er">
        {q.error}{' '}
        <button className="enlace" onClick={q.recargar}>
          Reintentar
        </button>
      </Nota>
    )
  return q.d ? null : <Vacio>Cargando…</Vacio>
}

/** Si una pantalla falla, el resto del sistema sigue usable. */
export class Resguardo extends Component<{ children: ReactNode }, { falla: boolean }> {
  state = { falla: false }
  static getDerivedStateFromError = () => ({ falla: true })
  render() {
    if (!this.state.falla) return this.props.children
    return <Nota c="er">Esta pantalla tuvo un problema. <button className="enlace" onClick={() => location.reload()}>Volver a cargar</button></Nota>
  }
}

export function Tabs({ ops, v, onV }: { ops: string[]; v: string; onV: (x: string) => void }) {
  return (
    <div className="tabs" role="tablist">
      {ops.map((o) => (
        <button key={o} role="tab" aria-selected={o === v} className={o === v ? 'on' : ''} onClick={() => onV(o)} data-g={`tab-${marca(o)}`}>
          {o}
        </button>
      ))}
    </div>
  )
}
/** Pestaña guardada en la dirección, para poder enlazarla desde alertas y recorridos. */
export function useTab(ops: string[]): [string, (x: string) => void] {
  const [p, setP] = useSearchParams()
  const v = ops.find((o) => marca(o) === p.get('tab')) ?? ops[0]
  return [v, (x) => setP({ tab: marca(x) }, { replace: true })]
}

export type Col = { t: string; v: (f: Fila) => ReactNode; n?: boolean }
export function Tabla({ cols, filas, onFila, vacio = 'No hay registros todavía.', tope: inicial = 40 }: { cols: Col[]; filas: Fila[]; onFila?: (f: Fila) => void; vacio?: ReactNode; tope?: number }) {
  const [tope, setTope] = useState(inicial)
  if (!filas.length) return <Vacio>{vacio}</Vacio>
  return (
    <div className="tw">
      <table>
        <thead>
          <tr>{cols.map((c, i) => <th key={i} className={c.n ? 'n' : ''}>{c.t}</th>)}</tr>
        </thead>
        <tbody>
          {filas.slice(0, tope).map((f, i) => (
            <tr
              key={f.id ?? i}
              className={onFila ? 'cl' : ''}
              tabIndex={onFila ? 0 : undefined}
              onClick={onFila && (() => onFila(f))}
              onKeyDown={onFila && ((e) => e.key === 'Enter' && e.target === e.currentTarget && onFila(f))}
            >
              {cols.map((c, j) => <td key={j} data-t={c.t} className={c.n ? 'n' : ''}>{c.v(f)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {filas.length > tope && (
        <div style={{ textAlign: 'center', padding: 10 }}>
          <Btn chico onClick={() => setTope(tope + 60)}>Ver más ({filas.length - tope})</Btn>
        </div>
      )}
    </div>
  )
}

export function Filtro({ ops, v, onV }: { ops: [string, string][]; v: string; onV: (x: string) => void }) {
  return (
    <div className="chips" style={{ margin: 0 }}>
      {ops.map(([k, t]) => (
        <button key={k} className={`chip ${v === k ? 'on' : ''}`} aria-pressed={v === k} onClick={() => onV(k)}>
          {t}
        </button>
      ))}
    </div>
  )
}

export function Pasos({ pasos, actual }: { pasos: string[]; actual: number }) {
  const ref = useRef<HTMLDivElement>(null)
  // En el teléfono la fila no entra completa: se corre hasta el paso actual.
  useEffect(() => {
    const cur = ref.current?.querySelector<HTMLElement>('.cur')
    if (cur) ref.current!.scrollLeft = cur.offsetLeft - ref.current!.offsetLeft - 60
  }, [actual])
  return (
    <div className="steps" ref={ref}>
      {pasos.map((p, i) => (
        <div key={p} className={`st ${i < actual ? 'done' : i === actual ? 'cur' : ''}`}>
          <span className="dt">{i < actual ? <Check size={15} /> : i + 1}</span>
          <b>{p}</b>
        </div>
      ))}
    </div>
  )
}

// ---------- diálogos y avisos ----------
type FormOpts = {
  titulo: string
  desc?: ReactNode
  campos: Campo[]
  inicial?: Fila
  accion?: string
  ok?: string
  ancho?: boolean
  enviar: (v: Fila) => Promise<unknown>
  extra?: (v: Fila) => ReactNode
  alCambiar?: (v: Fila, campo: string, poner: (x: Fila) => void) => void
}
type Ui = {
  toast: (t: string, mal?: boolean) => void
  detalle: (titulo: ReactNode, cuerpo: ReactNode, ancho?: boolean) => void
  form: (o: FormOpts) => void
  confirmar: (titulo: string, texto: string, accion?: string) => Promise<boolean>
  cerrar: () => void
  copiar: (t: string) => Promise<void>
}
const Contexto = createContext<Ui>(null!)
export const useUi = () => useContext(Contexto)

export function ProveedorUi({ children }: { children: ReactNode }) {
  const [pila, setPila] = useState<{ id: number; nodo: ReactNode; clase: string; alCerrar?: () => void }[]>([])
  const [avisos, setAvisos] = useState<{ id: number; t: string; mal?: boolean }[]>([])
  const n = useRef(0)
  const zona = useRef<HTMLDivElement>(null)

  const toast = useCallback((t: string, mal?: boolean) => {
    const id = ++n.current
    setAvisos((a) => [...a.slice(-2), { id, t, mal }])
    setTimeout(() => setAvisos((a) => a.filter((x) => x.id !== id)), mal ? 7000 : 4000)
  }, [])
  // Se vuelve a mostrar para quedar por encima del diálogo abierto.
  useEffect(() => {
    const z = zona.current
    if (!z) return
    if (z.matches(':popover-open')) z.hidePopover()
    if (avisos.length) z.showPopover()
  }, [avisos, pila.length])

  const ui = useMemo<Ui>(() => {
    const abrir = (nodo: ReactNode, clase: string, alCerrar?: () => void) => setPila((p) => [...p, { id: ++n.current, nodo, clase, alCerrar }])
    const cerrar = () => setPila((p) => p.slice(0, -1))
    return {
      toast,
      cerrar,
      detalle: (titulo, cuerpo, ancho) =>
        abrir(
          <div className="dlg">
            <Cabeza titulo={titulo} cerrar={cerrar} />
            <div className="db"><Resguardo>{cuerpo}</Resguardo></div>
          </div>,
          `cajon ${ancho ? 'ancho' : ''}`,
        ),
      form: (o) => abrir(<Formulario o={o} cerrar={cerrar} />, `cajon ${o.ancho ? 'ancho' : ''}`),
      confirmar: (titulo, texto, accion = 'Confirmar') =>
        new Promise((listo) => {
          abrir(
            <div className="dlg">
              <Cabeza titulo={titulo} cerrar={cerrar} />
              <div className="db">{texto}</div>
              <div className="df">
                <span className="fin" />
                <Btn onClick={cerrar}>Volver</Btn>
                <Btn tipo="p" onClick={() => { listo(true); cerrar() }}>{accion}</Btn>
              </div>
            </div>,
            'modal',
            () => listo(false),
          )
        }),
      copiar: async (t) => {
        await navigator.clipboard.writeText(t)
        toast('Copiado')
      },
    }
  }, [toast])

  return (
    <Contexto.Provider value={ui}>
      {children}
      {pila.map((d) => <Dialogo key={d.id} clase={d.clase} cerrar={ui.cerrar} alCerrar={d.alCerrar}>{d.nodo}</Dialogo>)}
      <div className="toasts" popover="manual" ref={zona} role="status">
        {avisos.map((a) => (
          <div key={a.id} className={`toast ${a.mal ? 'mal' : ''}`}>
            <span className="tc">{a.mal ? <X size={16} /> : <Check size={16} />}</span>
            {a.t}
          </div>
        ))}
      </div>
    </Contexto.Provider>
  )
}

const Cabeza = ({ titulo, desc, cerrar }: { titulo: ReactNode; desc?: ReactNode; cerrar: () => void }) => (
  <div className="dh">
    <div>
      <h2>{titulo}</h2>
      {desc && <p>{desc}</p>}
    </div>
    <button type="button" className="ib" onClick={cerrar} aria-label="Cerrar">
      <X className="i" />
    </button>
  </div>
)

function Dialogo({ children, clase, cerrar, alCerrar }: { children: ReactNode; clase: string; cerrar: () => void; alCerrar?: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current!
    if (!d.open) d.showModal()
  }, [])
  const fin = useRef(alCerrar)
  useEffect(() => {
    const f = fin.current
    return () => {
      // Espera un instante: en desarrollo React monta dos veces y no debe contar como cierre.
      if (f) setTimeout(() => !ref.current && f())
    }
  }, [])
  return (
    <dialog ref={ref} className={clase} onCancel={(e) => { e.preventDefault(); cerrar() }}>
      {children}
    </dialog>
  )
}

// ---------- formularios ----------
export type Opcion = [string | number, string]
export type Campo = {
  n: string
  l: string
  t?: 'texto' | 'num' | 'fecha' | 'hora' | 'cita' | 'sel' | 'area' | 'check' | 'clave' | 'lineas' | 'archivo'
  ops?: Opcion[]
  op?: boolean // opcional
  ayuda?: string
  todo?: boolean // ocupa todo el ancho
  si?: (v: Fila) => boolean
  campos?: Campo[] // solo en líneas
  nuevo?: Fila
  acepta?: string
  min?: number
}

/** Deja solo lo que el servidor espera: números como número y vacíos como nulo. */
function limpiar(campos: Campo[], v: Fila): Fila {
  const s: Fila = {}
  for (const c of campos) {
    if (c.si && !c.si(v)) continue
    const x = v[c.n]
    if (c.t === 'lineas') s[c.n] = (x ?? []).map((f: Fila) => limpiar(c.campos!, f))
    else if (c.t === 'check') s[c.n] = !!x
    else if (x === '' || x === undefined || x === null) s[c.n] = null
    else if (c.t === 'num') s[c.n] = Number(x)
    else if (c.t === 'sel') s[c.n] = c.ops?.find((o) => String(o[0]) === String(x))?.[0] ?? x
    else if (c.t === 'cita') s[c.n] = `${x}:00-05:00`
    else s[c.n] = typeof x === 'string' ? x.trim() : x
  }
  return s
}

function Entrada({ c, v, poner, prefijo }: { c: Campo; v: Fila; poner: (n: string, x: unknown) => void; prefijo: string }) {
  const id = `${prefijo}${c.n}`
  const x = v[c.n] ?? ''
  const base = { id, className: 'inp', required: !c.op, 'aria-describedby': c.ayuda ? `${id}-a` : undefined }
  if (c.t === 'check')
    return (
      <label className={`marca ${c.todo ? 'todo' : ''}`}>
        <input type="checkbox" checked={!!v[c.n]} onChange={(e) => poner(c.n, e.target.checked)} />
        {c.l}
      </label>
    )
  return (
    <div className={`fld ${c.todo || c.t === 'area' || c.t === 'archivo' ? 'todo' : ''}`}>
      <label htmlFor={id}>
        {c.l} {c.op && <span style={{ fontWeight: 400 }}>(opcional)</span>}
      </label>
      {c.t === 'sel' ? (
        <select {...base} value={x} onChange={(e) => poner(c.n, e.target.value)}>
          <option value="">{c.op ? 'Ninguno' : 'Elige…'}</option>
          {c.ops!.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
        </select>
      ) : c.t === 'area' ? (
        <textarea {...base} rows={3} value={x} onChange={(e) => poner(c.n, e.target.value)} />
      ) : c.t === 'archivo' ? (
        <input {...base} type="file" accept={c.acepta} style={{ paddingTop: 9 }} onChange={(e) => poner(c.n, e.target.files?.[0] ?? null)} />
      ) : (
        <input
          {...base}
          type={{ num: 'number', fecha: 'date', hora: 'time', cita: 'datetime-local', clave: 'password' }[c.t as string] ?? 'text'}
          step={c.t === 'num' ? 'any' : undefined}
          min={c.t === 'num' ? (c.min ?? 0) : undefined}
          inputMode={c.t === 'num' ? 'decimal' : undefined}
          autoComplete={c.t === 'clave' ? 'new-password' : 'off'}
          value={x}
          onChange={(e) => poner(c.n, e.target.value)}
        />
      )}
      {c.ayuda && <small id={`${id}-a`}>{c.ayuda}</small>}
    </div>
  )
}

function Formulario({ o, cerrar }: { o: FormOpts; cerrar: () => void }) {
  const [v, setV] = useState<Fila>(() => {
    const ini: Fila = { ...o.inicial }
    o.campos.forEach((c) => c.t === 'lineas' && !ini[c.n] && (ini[c.n] = [{ ...c.nuevo }]))
    return ini
  })
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const { toast } = useUi()
  const poner = (n: string, x: unknown) => {
    const nuevo = { ...v, [n]: x }
    setV(nuevo)
    o.alCambiar?.(nuevo, n, (y) => setV((z) => ({ ...z, ...y })))
  }
  const enviar = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setOcupado(true)
    try {
      await o.enviar(limpiar(o.campos, v))
      if (o.ok) toast(o.ok)
      cerrar()
    } catch (x) {
      setError((x as Error).message)
    } finally {
      setOcupado(false)
    }
  }
  return (
    <form className="dlg" onSubmit={enviar}>
      <Cabeza titulo={o.titulo} desc={o.desc} cerrar={cerrar} />
      <div className="db">
        <div className="campos">
          {o.campos.map((c) =>
            c.si && !c.si(v) ? null : c.t === 'lineas' ? (
              <Lineas key={c.n} c={c} filas={v[c.n]} poner={(x) => poner(c.n, x)} />
            ) : (
              <Entrada key={c.n} c={c} v={v} poner={poner} prefijo="f-" />
            ),
          )}
        </div>
        {o.extra?.(v)}
        {error && <Nota c="er">{error}</Nota>}
      </div>
      <div className="df">
        <span className="fin" />
        <Btn onClick={cerrar}>Cancelar</Btn>
        <Btn submit tipo="p" desactivado={ocupado}>{ocupado ? 'Guardando…' : (o.accion ?? 'Guardar')}</Btn>
      </div>
    </form>
  )
}

function Lineas({ c, filas, poner }: { c: Campo; filas: Fila[]; poner: (x: Fila[]) => void }) {
  return (
    <div className="todo fld">
      <label>{c.l}</label>
      {filas.map((f, i) => (
        <div key={i} className="linea">
          {filas.length > 1 && (
            <button type="button" className="quitar" onClick={() => poner(filas.filter((_, j) => j !== i))}>
              Quitar
            </button>
          )}
          {c.campos!.map((s) =>
            s.si && !s.si(f) ? null : (
              <Entrada key={s.n} c={s} v={f} prefijo={`f-${c.n}-${i}-`} poner={(n, x) => poner(filas.map((y, j) => (j === i ? { ...y, [n]: x } : y)))} />
            ),
          )}
        </div>
      ))}
      <div>
        <Btn chico onClick={() => poner([...filas, { ...c.nuevo }])}>Agregar otra línea</Btn>
      </div>
    </div>
  )
}

export const opciones = (l: Fila[] | null, t: (f: Fila) => string = (f) => f.nombre): Opcion[] => (l ?? []).map((f) => [f.id, t(f)])
export const lista = (s: string): Opcion[] => s.split(' ').map((x) => [x, legible(x)])

// ---------- varios ----------
/** Abre un registro cuando la dirección trae ?id=…, por ejemplo desde el buscador. */
export function useAbrir(fn: (id: number) => void) {
  const [p, setP] = useSearchParams()
  const id = p.get('id')
  useEffect(() => {
    if (!id) return
    fn(Number(id))
    setP((x) => { x.delete('id'); return x }, { replace: true })
  }, [id])
}

export function Adjuntos({ entidad, id, tipo = 'ADJUNTO', editar }: { entidad: string; id: number; tipo?: string; editar: boolean }) {
  const q = useDatos<Fila[]>(`/archivos?entidad=${entidad}&entidad_id=${id}`)
  return (
    <div>
      {q.d?.map((a) => (
        <div className="kv" key={a.id}>
          <a className="enlace" href={`/api/archivos/${a.id}`} target="_blank" rel="noreferrer">{a.nombre}</a>
          <b>{momento(a.creado_en)}</b>
        </div>
      ))}
      {q.d?.length === 0 && <p className="chico">Sin archivos.</p>}
      {editar && <Subir texto="Adjuntar archivo" ruta="/archivos" campos={{ entidad, entidad_id: id, tipo }} />}
    </div>
  )
}

export function Subir({ texto, ruta, campos, acepta, alListo, g, tipo }: {
  texto: string
  ruta: string
  campos?: Record<string, string | number>
  acepta?: string
  alListo?: (r: Fila) => void
  g?: string
  tipo?: 'p'
}) {
  const { toast } = useUi()
  const ref = useRef<HTMLInputElement>(null)
  const [ocupado, setOcupado] = useState(false)
  const subir = async (f?: File) => {
    if (!f) return
    setOcupado(true)
    try {
      const r = await api.subir(ruta, f, campos)
      alListo ? alListo(r) : toast('Archivo guardado')
    } catch (e) {
      toast((e as Error).message, true)
    } finally {
      setOcupado(false)
      if (ref.current) ref.current.value = ''
    }
  }
  return (
    <>
      <Btn chico={!tipo} tipo={tipo} g={g} desactivado={ocupado} onClick={() => ref.current?.click()}>{ocupado ? 'Subiendo…' : texto}</Btn>
      <input ref={ref} type="file" hidden accept={acepta} aria-label={texto} onChange={(e) => subir(e.target.files?.[0])} />
    </>
  )
}

export function ResultadoImportacion({ r }: { r: Fila }) {
  return (
    <>
      <Nota c={r.errores.length ? 'wa' : 'ok'}>
        {r.creados} nuevos, {r.repetidos} ya existían y {r.errores.length} con error.
      </Nota>
      {!!r.desconocidos?.length && <Nota c="wa">Documentos que no están en Personal: {r.desconocidos.join(', ')}</Nota>}
      {!!r.errores.length && <Tabla cols={[{ t: 'Fila', v: (e) => `Fila ${e.fila}` }, { t: 'Motivo', v: (e) => e.error }]} filas={r.errores} />}
    </>
  )
}
