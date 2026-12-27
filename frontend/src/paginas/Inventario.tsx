import { ArrowLeftRight, ClipboardCheck } from 'lucide-react'
import { useState } from 'react'
import { api, useDatos, type Fila } from '../api'
import { cant, fecha, momento, num, soles } from '../formato'
import { useSesion } from '../sesion'
import { Barra, Btn, Card, Dato, Espera, Estado, Filtro, Pagina, Tabla, Tabs, Tag, useAbrir, useTab, useUi } from '../ui'

export default function Inventario() {
  const { puede, solo } = useSesion()
  const { form, detalle } = useUi()
  const lima = solo('VENTAS_LIMA')
  const pestanas = ['Existencias', ...(lima ? [] : ['Kárdex']), ...(puede('inventario.contar') ? ['Conteos'] : [])]
  const [tab, setTab] = useTab(pestanas)
  const [almacen, setAlmacen] = useState('')
  const [texto, setTexto] = useState('')
  const q = useDatos<Fila[]>('/existencias')
  const almacenes = useDatos<Fila[]>('/almacenes')
  const abrir = (id: number) => detalle('Lote', <Lote id={id} />, true)
  useAbrir(abrir)
  const todos = q.d ?? []
  const filas = todos.filter((e) => (!almacen || e.almacen_codigo === almacen) && `${e.lote} ${e.producto} ${e.proveedor ?? ''}`.toLowerCase().includes(texto.toLowerCase()))
  const visibles = (almacenes.d ?? []).filter((a) => !lima || ['TRANSITO_LIMA', 'PLANTA_PT'].includes(a.codigo))
  const elegibles = (f?: Fila): [string, string][] => (f ? [f] : todos).map((e) => [`${e.lote_id}-${e.almacen_id}`, `${e.producto} · ${e.lote} · ${e.almacen} (${num(e.cantidad)})`])
  const clave = (f?: Fila) => (f ? `${f.lote_id}-${f.almacen_id}` : undefined)
  const mover = (f?: Fila) =>
    form({
      titulo: 'Trasladar stock', desc: 'Si interviene el almacén externo, Producción recibe el aviso.', inicial: { origen: clave(f) },
      campos: [
        { n: 'origen', l: 'Lote y almacén de origen', t: 'sel', ops: elegibles(f), todo: true },
        { n: 'hacia_id', l: 'Destino', t: 'sel', ops: visibles.map((a) => [a.id, a.nombre]) },
        { n: 'cantidad', l: 'Cantidad', t: 'num' },
      ],
      accion: 'Trasladar', ok: 'Traslado registrado',
      enviar: ({ origen, ...v }) => {
        const [lote_id, desde_id] = origen.split('-').map(Number)
        return api.post('/traslados', { ...v, lote_id, desde_id })
      },
    })
  const contar = (f?: Fila) =>
    form({
      titulo: 'Registrar conteo', desc: 'Si no coincide, Producción decide si se ajusta.', inicial: { origen: clave(f) },
      campos: [
        { n: 'origen', l: 'Lote contado', t: 'sel', ops: elegibles(f), todo: true },
        { n: 'contado', l: 'Cantidad contada', t: 'num' },
        { n: 'motivo', l: 'Nota', op: true },
      ],
      ok: 'Conteo registrado',
      enviar: ({ origen, ...v }) => {
        const [lote_id, almacen_id] = origen.split('-').map(Number)
        return api.post('/conteos', { ...v, lote_id, almacen_id })
      },
    })
  return (
    <Pagina
      titulo="Inventario"
      texto="Stock por lote en vivo. Siempre sale primero lo que entró primero."
      acciones={
        <>
          {puede('inventario.contar') && <Btn icono={ClipboardCheck} onClick={() => contar()}>Contar</Btn>}
          {puede('inventario.mover') && <Btn tipo="p" icono={ArrowLeftRight} g="trasladar" onClick={() => mover()}>Trasladar</Btn>}
        </>
      }
    >
      <div className="grid g4 kpis" data-g="almacenes">
        {visibles.map((a) => {
          const kg = todos.filter((e) => e.almacen_id === a.id).reduce((s, e) => s + e.kg, 0)
          const uso = a.capacidad_kg ? (kg / a.capacidad_kg) * 100 : 0
          return (
            <button key={a.id} className="card kpi" aria-pressed={almacen === a.codigo} style={almacen === a.codigo ? { outline: '2px solid var(--taupe)' } : undefined} onClick={() => setAlmacen(almacen === a.codigo ? '' : a.codigo)}>
              <span className="l">{a.nombre}</span>
              <span className="v">{num(Math.round(kg))} kg</span>
              {!!a.capacidad_kg && <><Barra p={uso} c={uso > 90 ? 'var(--er)' : 'var(--sage)'} /><span className="d">{Math.round(uso)} % de su capacidad</span></>}
            </button>
          )
        })}
      </div>
      <Tabs ops={pestanas} v={tab} onV={setTab} />
      {tab === 'Existencias' && (
        <Card titulo="Existencias" sub={q.d && `${filas.length} lotes`} cuerpo={false} accion={<input className="inp" style={{ height: 36 }} placeholder="Filtrar" aria-label="Filtrar" value={texto} onChange={(e) => setTexto(e.target.value)} />}>
          <Espera q={q} />
          {q.d && (
            <Tabla
              filas={filas.map((e) => ({ ...e, id: clave(e) }))}
              onFila={lima ? undefined : (e) => abrir(e.lote_id)}
              cols={[
                { t: 'Producto', v: (e) => <>{e.producto}<span className="sub mono">{e.lote}</span></> },
                { t: 'Almacén', v: (e) => e.almacen },
                { t: 'Cantidad', v: (e) => cant(e.cantidad, e.unidad), n: true },
                { t: 'Ingreso', v: (e) => fecha(e.fecha) },
                { t: 'Vence', v: (e) => fecha(e.vence) },
                { t: 'Estado', v: (e) => <Estado e={e.estado} /> },
              ]}
            />
          )}
        </Card>
      )}
      {tab === 'Kárdex' && <Kardex almacenes={visibles} />}
      {tab === 'Conteos' && <Conteos />}
    </Pagina>
  )
}

function Kardex({ almacenes }: { almacenes: Fila[] }) {
  const [alm, setAlm] = useState('')
  const q = useDatos<Fila[]>(`/kardex${alm ? `?almacen_id=${alm}` : ''}`)
  return (
    <>
      <Filtro v={alm} onV={setAlm} ops={[['', 'Todos'], ...almacenes.map((a): [string, string] => [String(a.id), a.nombre])]} />
      <Card titulo="Kárdex" sub="Últimos 200 movimientos" cuerpo={false}>
        <Espera q={q} />
        {q.d && <Movimientos filas={q.d} />}
      </Card>
    </>
  )
}

const Movimientos = ({ filas }: { filas: Fila[] }) => (
  <Tabla
    filas={filas}
    cols={[
      { t: 'Producto', v: (k) => <>{k.producto}<span className="sub mono">{k.lote}</span></> },
      { t: 'Movimiento', v: (k) => <>{k.tipo[0] + k.tipo.slice(1).toLowerCase()}<span className="sub">{k.referencia}</span></> },
      { t: 'Almacén', v: (k) => k.almacen },
      { t: 'Cantidad', v: (k) => <b className={k.cantidad < 0 ? 'dn' : 'up'}>{k.cantidad > 0 && '+'}{num(k.cantidad)}</b>, n: true },
      { t: 'Saldo', v: (k) => num(k.saldo), n: true },
      { t: 'Quién', v: (k) => <>{k.usuario}<span className="sub">{momento(k.momento)}</span></> },
    ]}
  />
)

function Conteos() {
  const { puede } = useSesion()
  const q = useDatos<Fila[]>('/conteos')
  if (!q.d) return <Espera q={q} />
  return (
    <Card titulo="Conteos" cuerpo={false}>
      <Tabla
        filas={q.d}
        cols={[
          { t: 'Producto', v: (c) => <>{c.producto}<span className="sub mono">{c.lote} · {c.almacen}</span></> },
          { t: 'Sistema', v: (c) => num(c.sistema), n: true },
          { t: 'Contado', v: (c) => num(c.contado), n: true },
          { t: 'Diferencia', v: (c) => <b className={c.diferencia < 0 ? 'dn' : c.diferencia > 0 ? 'up' : ''}>{num(c.diferencia)}</b>, n: true },
          { t: 'Contó', v: (c) => <>{c.usuario}<span className="sub">{momento(c.momento)}</span></> },
          {
            t: 'Decisión', v: (c) => c.estado === 'PENDIENTE' && puede('inventario.ajustar') ? (
              <span className="fila">
                <Btn chico tipo="g" onClick={() => api.post(`/conteos/${c.id}/decidir`, { aplicar: true })}>Ajustar</Btn>
                <Btn chico onClick={() => api.post(`/conteos/${c.id}/decidir`, { aplicar: false })}>Descartar</Btn>
              </span>
            ) : <Estado e={c.estado} />,
          },
        ]}
      />
    </Card>
  )
}

function Lote({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form } = useUi()
  const ex = useDatos<Fila[]>('/existencias')
  const k = useDatos<Fila[]>(`/kardex?lote_id=${id}`)
  const donde = ex.d?.filter((e) => e.lote_id === id) ?? []
  const lt = donde[0]
  if (!ex.d || !k.d) return <Espera q={ex.d ? k : ex} />
  const bloquear = (si: boolean) =>
    form({
      titulo: si ? 'Bloquear lote' : 'Desbloquear lote', campos: [{ n: 'motivo', l: 'Motivo', t: 'area' }], ok: si ? 'Lote bloqueado' : 'Lote disponible',
      enviar: (v) => api.post(`/lotes/${id}/bloqueo`, { ...v, bloquear: si }),
    })
  return (
    <>
      <div className="fila">
        <h2 style={{ margin: 0 }} className="mono">{lt?.lote ?? k.d[0]?.lote}</h2>
        {lt ? <Estado e={lt.estado} /> : <Tag>Sin stock</Tag>}
      </div>
      <div>
        <Dato l="Producto">{lt?.producto ?? k.d[0]?.producto}</Dato>
        {donde.map((e) => <Dato key={e.almacen_id} l={e.almacen}>{cant(e.cantidad, e.unidad)}</Dato>)}
        {lt?.proveedor && <Dato l="Proveedor">{lt.proveedor}</Dato>}
        {lt?.costo != null && <Dato l="Costo por unidad">{soles(lt.costo)}</Dato>}
        {lt?.vence && <Dato l="Vence">{fecha(lt.vence)}</Dato>}
      </div>
      {lt && puede('inventario.ajustar') && ['DISPONIBLE', 'BLOQUEADO'].includes(lt.estado) && (
        <div><Btn onClick={() => bloquear(lt.estado === 'DISPONIBLE')}>{lt.estado === 'DISPONIBLE' ? 'Bloquear' : 'Desbloquear'}</Btn></div>
      )}
      <h3>Movimientos</h3>
      <Movimientos filas={k.d} />
    </>
  )
}
