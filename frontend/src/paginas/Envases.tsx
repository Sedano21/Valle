import { api, useDatos, type Fila } from '../api'
import { cant, dia, legible, num } from '../formato'
import { useSesion } from '../sesion'
import { Barra, Btn, Card, Espera, Pagina, Tabla, Tag, useUi } from '../ui'

export default function Envases() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/stock-minimo')
  const pedir = (p: Fila) =>
    form({
      titulo: `Pedir ${p.producto}`, desc: 'Gerencia recibe el requerimiento para emitir la orden.',
      inicial: { cantidad: Math.max(0, (p.objetivo || p.minimo * 2) - p.stock - p.por_recibir) || '' },
      campos: [{ n: 'cantidad', l: `Cantidad (${p.unidad.toLowerCase()})`, t: 'num' }, { n: 'motivo', l: 'Motivo', op: true }],
      accion: 'Enviar', ok: 'Requerimiento enviado', enviar: (v) => api.post('/requerimientos', [{ ...v, producto_id: p.producto_id }]),
    })
  const tabla = (filas: Fila[], envase: boolean) => (
    <Tabla
      filas={filas.map((p) => ({ ...p, id: p.producto_id }))}
      cols={[
        { t: 'Producto', v: (p) => p.producto },
        { t: 'Stock', v: (p) => cant(p.stock, p.unidad), n: true },
        envase
          ? { t: 'Del objetivo', v: (p) => (p.pct === null ? 'Sin objetivo' : <div style={{ minWidth: 110 }}>{Math.round(p.pct)} %<Barra p={p.pct} c={`var(--${p.nivel === 'ok' ? 'ok' : p.nivel === 'aviso' ? 'wa' : 'er'})`} /></div>) }
          : { t: 'Alcanza para', v: (p) => (p.dias === null ? 'Sin consumo reciente' : `${Math.floor(p.dias)} días`) },
        { t: 'En camino', v: (p) => (p.oc && p.por_recibir > 0 ? <>{num(p.por_recibir)}<span className="sub">{p.oc.codigo} · {p.oc.seguimiento ? `${legible(p.oc.seguimiento)}${p.oc.dias_serigrafia ? ` hace ${p.oc.dias_serigrafia} d` : ''}` : `llega ${dia(p.oc.entrega)}`}</span></> : '—') },
        { t: 'Nivel', v: (p) => <Tag c={p.nivel === 'ok' ? 'ok' : p.nivel === 'aviso' ? 'wa' : 'er'}>{p.nivel === 'ok' ? 'Bien' : p.nivel === 'aviso' ? 'Por pedir' : 'Crítico'}</Tag> },
        { t: '', v: (p) => puede('compras.requerir') && <Btn chico onClick={() => pedir(p)}>Pedir</Btn> },
      ]}
    />
  )
  return (
    <Pagina titulo="Stock mínimo" texto="Avisa antes de que falte: la materia prima por días de consumo y los envases por porcentaje.">
      <Espera q={q} />
      {q.d && (
        <>
          <Card titulo="Envases" cuerpo={false}>{tabla(q.d.filter((p) => p.categoria === 'ENVASE'), true)}</Card>
          <Card titulo="Materia prima e insumos" cuerpo={false}>{tabla(q.d.filter((p) => p.categoria !== 'ENVASE'), false)}</Card>
        </>
      )}
    </Pagina>
  )
}
