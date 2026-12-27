import { ChevronLeft, ChevronRight, FileText, Plus, Send } from 'lucide-react'
import { useState } from 'react'
import { api, useDatos, verPdf, type Fila } from '../api'
import { cant, dia, fecha, hoy, legible, momento, nombreDia, num, pct, sumarDias } from '../formato'
import { useSesion } from '../sesion'
import { Barra, Btn, Card, Dato, Espera, Estado, Nota, opciones, Pagina, Tabla, Tabs, useAbrir, useTab, useUi, Vacio } from '../ui'

const LINEAS: Record<string, [string, string]> = {
  SELECCION: ['Selección', '#A89A90'], HARINAS: ['Harinas', '#D9A35B'], HOJUELAS: ['Hojuelas', '#7E8E66'], ENVASADO: ['Envasado', '#5C7F8A'],
}
const SALIDAS: [string, string][] = [['PRODUCTO', 'Producto'], ['EXTRA', 'Extra'], ['GRANDE', 'Grande'], ['RECUPERABLE', 'Recuperable'], ['MERMA', 'Merma (kg)']]

export default function Produccion() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const pestanas = ['Plan semanal', 'Balance de masa', 'Rendimientos', 'Faltantes']
  const [tab, setTab] = useTab(pestanas)
  const productos = useDatos<Fila[]>('/productos?categoria=PT,MP')
  const pedidos = useDatos<Fila[]>('/pedidos?abiertos=true&modalidad=PLANTA')
  const abrir = (id: number) => detalle('Orden de producción', <Orden id={id} />, true)
  useAbrir(abrir)
  const nueva = (f?: string) =>
    form({
      titulo: 'Programar orden', desc: 'Los pasos y los tiempos de enfriado se cargan según la línea.', inicial: { fecha: f ?? hoy(), linea: 'HARINAS' },
      campos: [
        { n: 'linea', l: 'Línea', t: 'sel', ops: Object.entries(LINEAS).map(([k, [t]]) => [k, t]) },
        { n: 'fecha', l: 'Día', t: 'fecha' },
        { n: 'producto_id', l: 'Producto', t: 'sel', ops: opciones(productos.d), todo: true },
        { n: 'pedido_id', l: 'Para el pedido', t: 'sel', op: true, todo: true, ops: (pedidos.d ?? []).filter((p) => p.estado !== 'LISTO').map((p) => [p.id, `${p.codigo} · ${p.cliente} · ${p.items.map((i: Fila) => `${num(i.cantidad)} ${i.producto}`).join(', ')}`]) },
        { n: 'cantidad', l: 'Cantidad a producir', t: 'num' },
        { n: 'horas', l: 'Horas de línea', t: 'num' },
        { n: 'notas', l: 'Indicaciones', t: 'area', op: true },
      ],
      accion: 'Programar', ok: 'Orden programada', enviar: (v) => api.post('/ordenes-produccion', v),
    })
  return (
    <Pagina titulo="Producción" texto="El plan de la semana, con las horas libres de cada línea." acciones={puede('produccion.planificar') && <Btn tipo="p" icono={Plus} g="nueva-op" onClick={() => nueva()}>Programar orden</Btn>}>
      <Tabs ops={pestanas} v={tab} onV={setTab} />
      {tab === 'Plan semanal' && <Plan abrir={abrir} nueva={puede('produccion.planificar') ? nueva : undefined} />}
      {tab === 'Balance de masa' && <Balances abrir={abrir} />}
      {tab === 'Rendimientos' && <Rendimientos productos={productos.d} />}
      {tab === 'Faltantes' && <Faltantes />}
    </Pagina>
  )
}

function Plan({ abrir, nueva }: { abrir: (id: number) => void; nueva?: (f: string) => void }) {
  const { yo } = useSesion()
  // El domingo no se trabaja: conviene mostrar ya la semana que empieza.
  const inicio = nombreDia(yo.hoy) === 'domingo' ? sumarDias(yo.hoy, 1) : (yo.hoy as string)
  const [desde, setDesde] = useState(inicio)
  const q = useDatos(`/plan?desde=${desde}`)
  return (
    <>
      <div className="fila">
        <button className="ib" aria-label="Semana anterior" onClick={() => setDesde(sumarDias(desde, -7))}><ChevronLeft className="i" /></button>
        <b>{q.d ? `Semana del ${dia(q.d.lunes)}` : '…'}</b>
        <button className="ib" aria-label="Semana siguiente" onClick={() => setDesde(sumarDias(desde, 7))}><ChevronRight className="i" /></button>
        {desde !== inicio && <Btn chico onClick={() => setDesde(inicio)}>Volver a hoy</Btn>}
      </div>
      <Espera q={q} />
      {q.d && (
        <>
          {q.d.atrasadas.length > 0 && (
            <Nota c="wa">
              Órdenes de semanas anteriores sin cerrar:{' '}
              {q.d.atrasadas.map((o: Fila) => <button key={o.id} className="enlace" style={{ marginRight: 8 }} onClick={() => abrir(o.id)}>{o.codigo}</button>)}
            </Nota>
          )}
          <div className="board" data-g="plan-de-la-semana">
            {q.d.dias.map((d: Fila) => (
              <div className="col" key={d.fecha} style={d.fecha === yo.hoy ? { outline: '2px solid var(--taupe)' } : undefined}>
                <h4>{nombreDia(d.fecha)}<span>{dia(d.fecha)}</span></h4>
                {d.ordenes.map((o: Fila) => (
                  <button key={o.id} className="op" style={{ '--c': LINEAS[o.linea][1] } as React.CSSProperties} onClick={() => abrir(o.id)}>
                    <span>{LINEAS[o.linea][0]} · {num(o.horas)} h</span>
                    <b>{o.producto}</b>
                    <span>{cant(o.cantidad, o.unidad)}{o.cliente && ` · ${o.cliente}`}</span>
                    <Barra p={o.avance} c="var(--ok)" />
                  </button>
                ))}
                <div className="free">
                  Horas libres
                  {Object.entries(d.libres as Record<string, number>).map(([l, h]) => <div key={l}>{LINEAS[l][0]}: <b className={h ? '' : 'dn'}>{num(h)}</b></div>)}
                  {nueva && d.fecha >= yo.hoy && <button className="enlace" onClick={() => nueva(d.fecha)}>Programar</button>}
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </>
  )
}

function Orden({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form, confirmar, toast } = useUi()
  const q = useDatos(`/ordenes-produccion/${id}`)
  const ex = useDatos<Fila[]>('/existencias')
  const recuperables = useDatos<Fila[]>('/productos?categoria=RECUPERABLE')
  const o = q.d
  if (!o) return <Espera q={q} />
  const abierta = ['PROGRAMADA', 'EN_PROCESO'].includes(o.estado)
  const sigue = o.pasos.find((p: Fila) => !p.hecho_en)
  const espera = sigue?.listo_desde && new Date(sigue.listo_desde) > new Date() ? sigue.listo_desde : null
  const cerrar = () => {
    const lotes = (ex.d ?? []).filter((e) => e.estado === 'DISPONIBLE' && e.almacen_codigo !== 'TRANSITO_LIMA')
    const kg = (v: Fila) => {
      const entra = v.consumos.reduce((s: number, c: Fila) => {
        const e = lotes.find((x) => `${x.lote_id}-${x.almacen_id}` === c.lote)
        return s + (e && !['ENVASE', 'INSUMO'].includes(e.categoria) ? (Number(c.cantidad || 0) * e.kg) / e.cantidad : 0)
      }, 0)
      const sale = v.salidas.reduce((s: number, x: Fila) => {
        const porUnidad = x.tipo === 'MERMA' ? 1 : x.tipo === 'RECUPERABLE' ? (recuperables.d?.find((p) => String(p.id) === String(x.producto_id))?.kg_por_unidad ?? 1) : o.kg / o.cantidad
        return s + Number(x.cantidad || 0) * porUnidad
      }, 0)
      return [entra, sale]
    }
    form({
      titulo: `Cerrar ${o.codigo}`, desc: 'Registra lo que entró y lo que salió de verdad. El sistema calcula los porcentajes.', ancho: true,
      inicial: { salidas: [{ tipo: 'PRODUCTO', cantidad: o.cantidad }] },
      campos: [
        {
          n: 'consumos', l: 'Lo que entró', t: 'lineas', campos: [
            { n: 'lote', l: 'Lote', t: 'sel', ops: lotes.map((e) => [`${e.lote_id}-${e.almacen_id}`, `${e.producto} · ${e.lote} · ${e.almacen} (${cant(e.cantidad, e.unidad)})`]) },
            { n: 'cantidad', l: 'Cantidad usada', t: 'num' },
          ],
        },
        {
          n: 'salidas', l: 'Lo que salió', t: 'lineas', nuevo: { tipo: 'RECUPERABLE' }, campos: [
            { n: 'tipo', l: 'Tipo', t: 'sel', ops: SALIDAS },
            { n: 'producto_id', l: 'Recuperable', t: 'sel', ops: opciones(recuperables.d), si: (f) => f.tipo === 'RECUPERABLE' },
            { n: 'cantidad', l: 'Cantidad', t: 'num' },
          ],
        },
      ],
      extra: (v) => {
        const [entra, sale] = kg(v)
        return <Nota c={sale > entra ? 'er' : 'b'}>Entran {num(entra)} kg y salen {num(sale)} kg. {sale > entra ? 'No puede salir más de lo que entró.' : `Pérdida de proceso: ${num(entra - sale)} kg.`}</Nota>
      },
      accion: 'Cerrar orden', ok: 'Orden cerrada',
      enviar: (v) => api.post(`/ordenes-produccion/${id}/cerrar`, {
        consumos: v.consumos.map((c: Fila) => { const [lote_id, almacen_id] = c.lote.split('-').map(Number); return { lote_id, almacen_id, cantidad: c.cantidad } }),
        salidas: v.salidas,
      }),
    })
  }
  return (
    <>
      <div className="fila"><h2 style={{ margin: 0 }}>{o.codigo}</h2><Estado e={o.estado} /></div>
      <div>
        <Dato l="Producto">{o.producto}</Dato>
        <Dato l="Línea">{LINEAS[o.linea][0]} · {num(o.horas)} h</Dato>
        <Dato l="Día">{fecha(o.fecha)}</Dato>
        <Dato l="Cantidad">{cant(o.cantidad, o.unidad)}</Dato>
        <Dato l="Pedido">{o.pedido ? `${o.pedido} · ${o.cliente}` : 'Para stock'}</Dato>
        {o.notas && <Dato l="Indicaciones">{o.notas}</Dato>}
      </div>
      <h3>Pasos</h3>
      <div>
        {o.pasos.map((p: Fila) => (
          <div className={`chk ${p.hecho_en ? 'on' : ''}`} key={p.id}>
            <span className="bx">{p.hecho_en && '✓'}</span>
            {p.nombre}
            <span className="fin chico">{p.hecho_en ? momento(p.hecho_en) : ''}</span>
          </div>
        ))}
      </div>
      {espera && abierta && <Nota c="wa">Falta enfriado: el siguiente paso se registra desde el {momento(espera)}.</Nota>}
      {o.ficha && <Nota>Ficha vigente: {o.ficha.malla}, {o.ficha.velocidad}, tostado {o.ficha.tostado}, enfriado {o.ficha.enfriado}.</Nota>}
      {o.estado === 'TERMINADA' && (
        <>
          <h3>Balance: {pct(o.aprovechable_pct)} aprovechable</h3>
          <Tabla filas={o.consumos} cols={[{ t: 'Entró', v: (c) => <>{c.producto}<span className="sub mono">{c.lote}{c.proveedor && ` · ${c.proveedor}`}</span></> }, { t: 'Cantidad', v: (c) => cant(c.cantidad, c.unidad), n: true }, { t: 'Kg', v: (c) => num(c.kg), n: true }]} />
          <Tabla filas={o.salidas} cols={[{ t: 'Salió', v: (s) => <>{legible(s.tipo)}<span className="sub">{s.producto} {s.lote}</span></> }, { t: 'Kg', v: (s) => num(s.kg), n: true }, { t: 'Parte', v: (s) => pct((s.kg / o.kg_ingreso) * 100), n: true }]} />
        </>
      )}
      <div className="pasos">
        {abierta && puede('produccion.registrar') && (sigue
          ? <Btn tipo="p" desactivado={!!espera} onClick={async () => { await api.post(`/ordenes-produccion/${id}/avanzar`); toast(`${sigue.nombre}: registrado`) }}>Registrar {sigue.nombre.split(' (')[0].toLowerCase()}</Btn>
          : <Btn tipo="p" onClick={cerrar}>Cerrar con balance</Btn>)}
        <Btn icono={FileText} onClick={() => verPdf(`/ordenes-produccion/${id}/pdf`)}>Imprimir</Btn>
        {o.estado === 'PROGRAMADA' && puede('produccion.planificar') && (
          <>
            <Btn onClick={() => form({ titulo: 'Reprogramar', inicial: o, campos: [{ n: 'fecha', l: 'Día', t: 'fecha' }, { n: 'horas', l: 'Horas', t: 'num' }, { n: 'notas', l: 'Indicaciones', t: 'area', op: true }], ok: 'Orden reprogramada', enviar: (v) => api.patch(`/ordenes-produccion/${id}`, v) })}>Reprogramar</Btn>
            <Btn tipo="r" onClick={async () => { if (await confirmar(`Anular ${o.codigo}`, 'Se liberan sus horas de línea.', 'Anular')) { await api.post(`/ordenes-produccion/${id}/anular`); toast('Orden anulada') } }}>Anular</Btn>
          </>
        )}
      </div>
    </>
  )
}

function Balances({ abrir }: { abrir: (id: number) => void }) {
  const q = useDatos('/produccion/balances')
  if (!q.d) return <Espera q={q} />
  return (
    <div className="grid g21">
      <Card titulo="Balance por orden" cuerpo={false}>
        <Tabla
          filas={q.d.ordenes}
          onFila={(o) => abrir(o.id)}
          vacio="Aparecerá aquí cuando se cierre una orden."
          cols={[
            { t: 'Orden', v: (o) => <>{o.producto}<span className="sub">{o.codigo} · {fecha(o.fecha)}</span></> },
            { t: 'Entró', v: (o) => `${num(o.kg_ingreso)} kg`, n: true },
            { t: 'Merma y pérdida', v: (o) => `${num(o.salidas.filter((s: Fila) => ['MERMA', 'PERDIDA'].includes(s.tipo)).reduce((t: number, s: Fila) => t + s.kg, 0))} kg`, n: true },
            { t: 'Aprovechable', v: (o) => <b>{pct(o.aprovechable_pct)}</b>, n: true },
          ]}
        />
      </Card>
      <Card titulo="Rendimiento por proveedor">
        {q.d.proveedores.map((p: Fila) => (
          <div className="mbar" key={p.proveedor}>
            <span>{p.proveedor}<span className="chico"> · {p.ordenes} {p.ordenes === 1 ? 'orden' : 'órdenes'}</span></span>
            <b>{pct(p.aprovechable_pct)}</b>
            <Barra p={p.aprovechable_pct} />
          </div>
        ))}
        {!q.d.proveedores.length && <Vacio>Sin datos todavía.</Vacio>}
      </Card>
    </div>
  )
}

function Rendimientos({ productos }: { productos: Fila[] | null }) {
  const { puede } = useSesion()
  const { form, confirmar } = useUi()
  const q = useDatos('/rendimientos')
  const personas = useDatos<Fila[]>('/operarias')
  const ex = useDatos<Fila[]>('/existencias')
  const lotes = [...new Map((ex.d ?? []).map((e) => [e.lote_id, e])).values()]
  const nuevo = () =>
    form({
      titulo: 'Registrar trabajo', inicial: { fecha: hoy(), actividad: 'Selección', inicio: '08:00' },
      campos: [
        { n: 'empleado_id', l: 'Persona', t: 'sel', ops: opciones(personas.d) },
        { n: 'fecha', l: 'Día', t: 'fecha' },
        { n: 'inicio', l: 'Desde', t: 'hora' },
        { n: 'fin', l: 'Hasta', t: 'hora' },
        { n: 'actividad', l: 'Actividad' },
        { n: 'kg', l: 'Kilos', t: 'num' },
        { n: 'producto_id', l: 'Producto', t: 'sel', ops: opciones(productos), todo: true },
        { n: 'lote_id', l: 'Lote', t: 'sel', op: true, todo: true, ops: lotes.map((e) => [e.lote_id, `${e.lote} · ${e.producto}`]) },
      ],
      extra: (v) => {
        const m = (h: string) => Number(h.slice(0, 2)) * 60 + Number(h.slice(3))
        const horas = v.inicio && v.fin ? (m(v.fin) - m(v.inicio)) / 60 : 0
        return horas > 0 && v.kg && <Nota c="ok">{num(Number(v.kg) / horas)} kg por hora</Nota>
      },
      ok: 'Trabajo registrado', enviar: (v) => api.post('/rendimientos', v),
    })
  if (!q.d) return <Espera q={q} />
  const maximo = q.d.personas[0]?.kg_hora ?? 1
  const barras = (filas: Fila[]) => filas.slice(0, 8).map((p) => (
    <div className="mbar" key={p.nombre}><span>{p.nombre}</span><b>{num(p.kg_hora)} kg/h</b><Barra p={(p.kg_hora / maximo) * 100} /></div>
  ))
  return (
    <>
      <div className="grid g2">
        <Card titulo="Kg por hora" sub={`Últimos 30 días${q.d.promedio ? ` · promedio ${num(q.d.promedio)}` : ''}`}>{q.d.personas.length ? barras(q.d.personas) : <Vacio>Sin registros.</Vacio>}</Card>
        <Card titulo="Promedio por lote">{q.d.lotes.length ? barras(q.d.lotes) : <Vacio>Sin registros con lote.</Vacio>}</Card>
      </div>
      <Card titulo="Registros" cuerpo={false} accion={puede('produccion.registrar') && <Btn chico tipo="p" g="registrar-rendimiento" onClick={nuevo}>Registrar trabajo</Btn>}>
        <Tabla
          filas={q.d.registros}
          cols={[
            { t: 'Persona', v: (r) => <>{r.empleado}<span className="sub">{r.actividad} · {r.producto}</span></> },
            { t: 'Día', v: (r) => `${dia(r.fecha)}, ${r.inicio} a ${r.fin}` },
            { t: 'Lote', v: (r) => <span className="mono">{r.lote ?? '—'}</span> },
            { t: 'Kilos', v: (r) => num(r.kg), n: true },
            { t: 'Kg/h', v: (r) => <b>{num(r.kg_hora)}</b>, n: true },
            { t: '', v: (r) => puede('produccion.registrar') && r.fecha >= sumarDias(hoy(), -7) && <Btn chico onClick={async () => { if (await confirmar('Borrar registro', `${r.empleado}, ${num(r.kg)} kg.`, 'Borrar')) await api.borrar(`/rendimientos/${r.id}`) }}>Borrar</Btn> },
          ]}
        />
      </Card>
    </>
  )
}

function Faltantes() {
  const { puede } = useSesion()
  const { toast } = useUi()
  const q = useDatos<Fila[]>('/produccion/faltantes')
  if (!q.d) return <Espera q={q} />
  const faltan = q.d.filter((x) => x.falta > 0)
  return (
    <Card
      titulo="Lo que piden las órdenes abiertas"
      cuerpo={false}
      accion={faltan.length > 0 && puede('compras.requerir') && (
        <Btn chico tipo="p" icono={Send} onClick={async () => { await api.post('/requerimientos', faltan.map((x) => ({ producto_id: x.producto_id, cantidad: Math.ceil(x.falta), motivo: 'Órdenes de producción abiertas' }))); toast('Requerimiento enviado a Gerencia') }}>Pedir lo que falta</Btn>
      )}
    >
      <Tabla
        filas={q.d.map((x) => ({ ...x, id: x.producto_id }))}
        vacio="Las órdenes abiertas no tienen receta de costeo o no necesitan materiales."
        cols={[
          { t: 'Material', v: (x) => x.producto },
          { t: 'Se necesita', v: (x) => cant(x.necesita, x.unidad), n: true },
          { t: 'Hay', v: (x) => num(x.hay), n: true },
          { t: 'En camino', v: (x) => num(x.por_recibir), n: true },
          { t: 'Falta', v: (x) => <b className={x.falta ? 'dn' : 'up'}>{num(x.falta)}</b>, n: true },
        ]}
      />
    </Card>
  )
}
