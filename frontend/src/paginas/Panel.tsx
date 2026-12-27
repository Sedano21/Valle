import { Route as Ruta } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { ListaAlertas } from '../alertas'
import { useDatos, type Fila } from '../api'
import { dia, num, soles } from '../formato'
import { ENTRADAS } from '../menu'
import { useSesion } from '../sesion'
import { Btn, Card, Espera, Estado, Kpi, Tabla } from '../ui'

const ATAJOS: Record<string, string[]> = {
  GERENCIA: ['pedidos', 'compras', 'pagos', 'tablero'],
  PRODUCCION: ['produccion', 'recepcion', 'calidad', 'despachos'],
  SUPERVISION: ['recepcion', 'produccion', 'inventario', 'fichas'],
  ADMINISTRACION: ['despachos', 'facturacion', 'cobranzas', 'pagos'],
  VENTAS_LIMA: ['pedidos', 'cotizador', 'clientes', 'facturacion'],
}

export default function Panel() {
  const { yo, puede } = useSesion()
  const ir = useNavigate()
  const avisos = useDatos('/avisos')
  const pedidos = useDatos<Fila[]>(puede('pedidos.ver') ? '/pedidos?abiertos=true' : null)
  const cobrar = useDatos(puede('cobranzas.ver') ? '/cuentas-cobrar' : null)
  const cuentas = useDatos<Fila[]>(puede('cobranzas.ver') ? '/cuentas' : null)
  const plan = useDatos(puede('produccion.ver') ? '/plan' : null)
  const existencias = useDatos<Fila[]>(puede('inventario.ver') ? '/existencias' : null)
  const hora = Number(new Date().toLocaleString('en-US', { timeZone: 'America/Lima', hour: 'numeric', hour12: false }))
  const saludo = hora < 12 ? 'Buenos días' : hora < 19 ? 'Buenas tardes' : 'Buenas noches'
  const criticas = avisos.d?.alertas.filter((a: Fila) => a.nivel === 'critico').length ?? 0
  const deHoy = plan.d?.dias.find((x: Fila) => x.fecha === yo.hoy)?.ordenes.length ?? 0
  const kg = (codigo: string) => existencias.d?.filter((e) => e.almacen_codigo === codigo).reduce((s, e) => s + e.kg, 0) ?? 0
  const vencido = cobrar.d ? cobrar.d.total - cobrar.d.tramos.por_vencer : 0
  return (
    <>
      <div className="hero">
        <svg className="art" viewBox="0 0 400 300" fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <circle cx="92" cy="58" r="16" />
          <path d="M92 26v-8M92 98v-8M60 58h-8M132 58h-8M40 230 120 130l40 46 60-86 80 120M330 120v100M316 150l14-16 14 16" />
          <path d="M20 250c20-10 40 10 60 0s40 10 60 0 40 10 60 0 40 10 60 0 40 10 60 0 40 10 60 0" />
        </svg>
        <div>
          <h1>{saludo}, {yo.nombre.split(' ')[0]}</h1>
          <p>
            {avisos.d
              ? criticas ? `Hay ${criticas} ${criticas === 1 ? 'tema urgente' : 'temas urgentes'} para hoy.` : 'No hay temas urgentes por ahora.'
              : 'Revisando el día…'}
          </p>
        </div>
        <div className="acts">
          {ATAJOS[yo.rol].map((r) => {
            const e = ENTRADAS.find((x) => x.ruta === r)!
            return <Btn key={r} icono={e.i} onClick={() => ir(`/${r}`)}>{e.t}</Btn>
          })}
          <Btn icono={Ruta} onClick={() => ir('/flujos')}>Ver flujos</Btn>
        </div>
      </div>
      <div className="sep">
        <div className="grid g4 kpis">
          {pedidos.d && <Kpi l="Pedidos abiertos" v={pedidos.d.length} d={`${pedidos.d.filter((p) => p.estado === 'POR_CONFIRMAR').length} por confirmar`} onClick={() => ir('/pedidos')} />}
          {cobrar.d && <Kpi l="Por cobrar" v={soles(cobrar.d.total)} d={`${soles(vencido)} vencido`} onClick={() => ir('/cobranzas')} />}
          {cuentas.d && <Kpi l="Caja en soles" v={soles(cuentas.d.filter((c) => c.moneda === 'PEN' && !c.es_detraccion).reduce((s, c) => s + c.saldo, 0))} d="Sin la cuenta de detracciones" onClick={() => ir('/cobranzas?tab=bancos')} />}
          {plan.d && <Kpi l="Órdenes de hoy" v={deHoy} d={plan.d.atrasadas.length ? `${plan.d.atrasadas.length} atrasadas` : 'Sin atrasos'} onClick={() => ir('/produccion')} />}
          {existencias.d && !cobrar.d && <Kpi l="Producto terminado" v={`${num(Math.round(kg('PLANTA_PT')))} kg`} d="En planta" onClick={() => ir('/inventario')} />}
          {existencias.d && !cobrar.d && yo.rol !== 'VENTAS_LIMA' && <Kpi l="Materia prima" v={`${num(Math.round(kg('PLANTA_MP') + kg('EXTERNO')))} kg`} d="Planta y almacén externo" onClick={() => ir('/inventario')} />}
        </div>
        <div className="grid g2">
          <Card titulo="Requiere atención" sub="Se actualiza solo">
            {avisos.d ? <ListaAlertas alertas={avisos.d.alertas} /> : <Espera q={avisos} />}
          </Card>
          {pedidos.d && (
            <Card titulo="Próximas entregas" cuerpo={false}>
              <Tabla
                filas={[...pedidos.d].sort((a, b) => a.fecha_entrega.localeCompare(b.fecha_entrega)).slice(0, 8)}
                onFila={(p) => ir(`/pedidos?id=${p.id}`)}
                cols={[
                  { t: 'Pedido', v: (p) => <>{p.cliente}<span className="sub">{p.codigo}</span></> },
                  { t: 'Entrega', v: (p) => dia(p.fecha_confirmada ?? p.fecha_entrega) },
                  { t: 'Estado', v: (p) => <Estado e={p.estado} /> },
                ]}
              />
            </Card>
          )}
        </div>
      </div>
    </>
  )
}
