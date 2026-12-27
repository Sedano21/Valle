import { Plus } from 'lucide-react'
import { api, useDatos, type Fila } from '../api'
import { dia, legible, momento, num, pct, soles } from '../formato'
import { useSesion } from '../sesion'
import { Adjuntos, Btn, Card, Dato, Espera, Estado, lista, opciones, Pagina, Tabla, Tabs, useAbrir, useTab, useUi } from '../ui'

const DECISIONES: [string, string][] = [
  ['REPROCESO', 'Reproceso: vuelve como recuperable'], ['MERMA_ANIMAL', 'Merma para consumo animal'], ['LAVADO', 'Enviar a lavado'], ['REPOSICION', 'Reponer al cliente'], ['NO_PROCEDE', 'No procede'],
]

export default function Reclamos() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const [tab, setTab] = useTab(['Reclamos', 'Lavado de merma'])
  const q = useDatos<Fila[]>('/reclamos')
  const clientes = useDatos<Fila[]>(puede('clientes.ver') ? '/clientes' : null)
  const pedidos = useDatos<Fila[]>(puede('clientes.ver') ? null : '/pedidos')
  const abrir = (id: number) => detalle('Reclamo', <Detalle id={id} />)
  useAbrir(abrir)
  // Producción no ve el maestro de clientes: elige entre los que tienen pedidos.
  const ops = clientes.d ? opciones(clientes.d) : [...new Map((pedidos.d ?? []).map((p): [number, string] => [p.cliente_id, p.cliente]))]
  const nuevo = () =>
    form({
      titulo: 'Registrar reclamo', desc: 'Producción, Gerencia y Administración lo ven al mismo tiempo.', inicial: { motivo: 'ROTO' },
      campos: [
        { n: 'cliente_id', l: 'Cliente', t: 'sel', ops, todo: true },
        { n: 'motivo', l: 'Motivo', t: 'sel', ops: lista('ROTO HUMEDAD ETIQUETA CALIDAD FALTANTE OTRO') },
        { n: 'cantidad', l: 'Cantidad afectada', t: 'num' },
        { n: 'lote_codigo', l: 'Código de lote', op: true, ayuda: 'Está impreso en el envase' },
        { n: 'descuento', l: 'Descuento pedido, sin IGV', t: 'num', op: true },
        { n: 'detalle', l: 'Qué pasó', t: 'area' },
      ],
      accion: 'Registrar', ok: 'Reclamo registrado', enviar: (v) => api.post('/reclamos', { ...v, descuento: v.descuento ?? 0 }),
    })
  return (
    <Pagina titulo="Reclamos y merma" texto="Cada devolución queda con su lote, su decisión y su descuento." acciones={puede('reclamos.crear') && <Btn tipo="p" icono={Plus} g="nuevo-reclamo" onClick={nuevo}>Registrar reclamo</Btn>}>
      <Tabs ops={['Reclamos', 'Lavado de merma']} v={tab} onV={setTab} />
      {tab === 'Reclamos' ? (
        <Card titulo="Historial de reclamos" cuerpo={false}>
          <Espera q={q} />
          {q.d && (
            <Tabla
              filas={q.d}
              onFila={(x) => abrir(x.id)}
              vacio="No hay reclamos."
              cols={[
                { t: 'Cliente', v: (x) => <>{x.cliente}<span className="sub">{x.codigo} · {momento(x.creado_en)}</span></> },
                { t: 'Motivo', v: (x) => <>{legible(x.motivo)}<span className="sub">{x.producto}</span></> },
                { t: 'Cantidad', v: (x) => num(x.cantidad), n: true },
                { t: 'Descuento', v: (x) => soles(x.descuento), n: true },
                { t: 'Estado', v: (x) => <Estado e={x.estado} /> },
              ]}
            />
          )}
        </Card>
      ) : <Lavados />}
    </Pagina>
  )
}

function Detalle({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/reclamos')
  const recuperables = useDatos<Fila[]>('/productos?categoria=RECUPERABLE')
  const x = q.d?.find((r) => r.id === id)
  if (!x) return <Espera q={q} />
  const decidir = () =>
    form({
      titulo: `Decidir ${x.codigo}`, inicial: { descuento: x.descuento },
      campos: [
        { n: 'decision', l: 'Qué se hace', t: 'sel', todo: true, ops: DECISIONES.filter(([k]) => k !== 'LAVADO' || x.lote) },
        { n: 'recuperable_id', l: 'Recuperable al que ingresa', t: 'sel', ops: opciones(recuperables.d), si: (v) => v.decision === 'REPROCESO', todo: true },
        { n: 'descuento', l: 'Descuento al cliente, sin IGV', t: 'num', si: (v) => v.decision !== 'NO_PROCEDE', ayuda: 'Administración lo aplica con una nota de crédito' },
      ],
      accion: 'Guardar decisión', ok: 'Decisión registrada', enviar: (v) => api.post(`/reclamos/${id}/decidir`, { ...v, descuento: v.descuento ?? 0 }),
    })
  return (
    <>
      <div className="fila"><h2 style={{ margin: 0 }}>{x.codigo}</h2><Estado e={x.estado} /></div>
      <div>
        <Dato l="Cliente">{x.cliente}</Dato>
        <Dato l="Motivo">{legible(x.motivo)}</Dato>
        <Dato l="Producto">{x.producto ?? '—'}</Dato>
        <Dato l="Lote">{x.lote ?? '—'}</Dato>
        <Dato l="Cantidad">{num(x.cantidad)}</Dato>
        <Dato l="Descuento sin IGV">{soles(x.descuento)}</Dato>
        {x.decision && <Dato l="Decisión">{DECISIONES.find(([k]) => k === x.decision)?.[1]}</Dato>}
      </div>
      <p style={{ margin: 0 }}>{x.detalle}</p>
      <h3>Fotos y documentos</h3>
      <Adjuntos entidad="reclamo" id={id} tipo="EVIDENCIA" editar={puede('reclamos.crear')} />
      {x.estado === 'ABIERTO' && puede('reclamos.decidir') && <div><Btn tipo="p" onClick={decidir}>Decidir</Btn></div>}
    </>
  )
}

function Lavados() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/lavados')
  const productos = useDatos<Fila[]>('/productos?categoria=MP,RECUPERABLE')
  const edita = puede('mantenimiento.editar')
  const enviar = () =>
    form({
      titulo: 'Enviar a lavado', desc: 'Sale del kárdex y se sigue hasta que vuelve.',
      campos: [
        { n: 'producto_id', l: 'Producto', t: 'sel', ops: opciones(productos.d), todo: true },
        { n: 'kg', l: 'Kilos', t: 'num' },
        { n: 'motivo', l: 'Motivo' },
      ],
      accion: 'Enviar', ok: 'Salida registrada', enviar: (v) => api.post('/lavados', v),
    })
  return (
    <Card titulo="Envíos a lavado" cuerpo={false} accion={edita && <Btn chico tipo="p" onClick={enviar}>Enviar a lavado</Btn>}>
      <Espera q={q} />
      {q.d && (
        <Tabla
          filas={q.d}
          cols={[
            { t: 'Producto', v: (x) => <>{x.producto}<span className="sub">{x.motivo}</span></> },
            { t: 'Salió', v: (x) => <>{num(x.kg)} kg<span className="sub">{dia(x.salida)}</span></>, n: true },
            { t: 'Volvió', v: (x) => (x.retorno ? <>{num(x.kg_retorno)} kg<span className="sub">{dia(x.retorno)}</span></> : `Se espera el ${dia(x.retorno_estimado)}`), n: true },
            { t: 'Recuperado', v: (x) => pct(x.recuperado_pct), n: true },
            { t: '', v: (x) => edita && !x.retorno && <Btn chico onClick={() => form({ titulo: 'Registrar retorno', desc: `Salieron ${num(x.kg)} kg.`, campos: [{ n: 'kg', l: 'Kilos que volvieron', t: 'num', todo: true }], ok: 'Retorno registrado', enviar: (v) => api.post(`/lavados/${x.id}/retorno`, v) })}>Registrar retorno</Btn> },
          ]}
        />
      )}
    </Card>
  )
}
