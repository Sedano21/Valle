import { PackagePlus } from 'lucide-react'
import { api, useDatos, type Fila } from '../api'
import { cant, fecha, momento, num, soles } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Dato, Espera, Estado, Nota, opciones, Pagina, Tabla, Tag, useAbrir, useUi } from '../ui'

const ANALISIS: [string, string][] = [['humedad', 'Humedad'], ['danado', 'Grano dañado'], ['impurezas', 'Impurezas'], ['infestado', 'Infestado']]

export default function Recepcion() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const q = useDatos('/recepciones')
  const ocs = useDatos<Fila[]>('/ordenes-compra?abiertas=true')
  const almacenes = useDatos<Fila[]>('/almacenes')
  const abrir = (id: number) => detalle('Ingreso', <Detalle id={id} />)
  useAbrir(abrir)
  const pendientes = (ocs.d ?? []).flatMap((o) => o.items.filter((i: Fila) => i.recibido < i.cantidad).map((i: Fila) => ({ ...i, oc: o })))
  const donde = opciones((almacenes.d ?? []).filter((a) => a.codigo !== 'TRANSITO_LIMA'))
  const recibir = (i?: Fila) =>
    form({
      titulo: 'Recibir mercadería', desc: 'La fecha y la hora se registran solas. La materia prima queda en cuarentena hasta el muestreo.',
      inicial: { oc_item_id: i?.id, cantidad: i ? i.cantidad - i.recibido : '', precio: i?.precio, almacen_id: almacenes.d?.find((a) => a.codigo === 'PLANTA_MP')?.id },
      campos: [
        { n: 'oc_item_id', l: 'Qué llegó', t: 'sel', todo: true, ops: pendientes.map((x) => [x.id, `${x.producto} · ${x.oc.proveedor} · faltan ${num(x.cantidad - x.recibido)}`]) },
        { n: 'almacen_id', l: 'Dónde se guarda', t: 'sel', ops: donde, todo: true },
        { n: 'cantidad', l: 'Cantidad pesada', t: 'num' },
        { n: 'sacos', l: 'Sacos', t: 'num', op: true },
        { n: 'precio', l: 'Precio sin IGV', t: 'num', op: true },
        { n: 'observacion', l: 'Observación', t: 'area', op: true },
      ],
      accion: 'Registrar ingreso', ok: 'Ingreso registrado', enviar: (v) => api.post('/recepciones', v),
    })
  const ingresos = q.d?.ingresos ?? []
  return (
    <Pagina titulo="Recepción" texto="Nada entra sin orden de compra y nada se usa sin muestreo." acciones={puede('recepcion.crear') && <Btn tipo="p" icono={PackagePlus} g="recibir" onClick={() => recibir()}>Recibir mercadería</Btn>}>
      <Card titulo="Por llegar" sub={ocs.d && `${pendientes.length}`} cuerpo={false}>
        <Espera q={ocs} />
        {ocs.d && (
          <Tabla
            filas={pendientes}
            vacio="No hay órdenes pendientes de llegada."
            cols={[
              { t: 'Producto', v: (i) => <>{i.producto}<span className="sub">{i.oc.codigo} · {i.oc.proveedor}</span></> },
              { t: 'Falta', v: (i) => cant(i.cantidad - i.recibido, i.unidad), n: true },
              { t: 'Entrega', v: (i) => fecha(i.oc.fecha_entrega) },
              { t: '', v: (i) => puede('recepcion.crear') && <Btn chico onClick={() => recibir(i)}>Recibir</Btn> },
            ]}
          />
        )}
      </Card>
      <Card titulo="Ingresos" cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={ingresos}
            onFila={(x) => abrir(x.id)}
            cols={[
              { t: 'Producto', v: (x) => <>{x.producto}<span className="sub">{x.codigo} · {x.proveedor}</span></> },
              { t: 'Cantidad', v: (x) => cant(x.cantidad, x.unidad), n: true },
              { t: 'Llegó', v: (x) => <>{momento(x.momento)} {x.fuera_horario && <Tag c="wa">Fuera de horario</Tag>}</> },
              { t: 'Lote', v: (x) => (x.estado === 'CUARENTENA' ? '—' : <span className="mono">{x.lote}</span>) },
              { t: 'Estado', v: (x) => <Estado e={x.estado === 'CONFORME' && x.lote_estado === 'FUMIGACION' ? 'FUMIGACION' : x.estado} /> },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}

function Detalle({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos('/recepciones')
  const x = q.d?.ingresos.find((i: Fila) => i.id === id)
  if (!x) return <Espera q={q} />
  const lim = q.d!.limites
  const campos = ANALISIS.map(([n, l]) => ({ n, l: `${l} %`, t: 'num' as const, ayuda: `Máximo ${lim[n]} %` }))
  const tomar = (v: Fila) => Object.fromEntries(ANALISIS.map(([n]) => [n, v[n]]))
  const liberar = () =>
    form({
      titulo: 'Muestrear y liberar', desc: x.dias_fumigacion ? `Al liberar se crea el lote y empieza la fumigación de ${x.dias_fumigacion} días.` : 'Al liberar se crea el lote y queda disponible.',
      inicial: { infestado: 0 }, campos: [...campos, { n: 'pastillas', l: 'Pastillas de fumigante', t: 'num', op: true, si: () => x.dias_fumigacion > 0 }],
      extra: (v) => {
        const fuera = ANALISIS.filter(([n]) => v[n] !== undefined && v[n] !== '' && Number(v[n]) > lim[n])
        return fuera.length > 0 && <Nota c="er">Fuera de rango: {fuera.map(([, l]) => l.toLowerCase()).join(', ')}. Corresponde rechazar el ingreso.</Nota>
      },
      accion: 'Liberar', ok: 'Lote liberado', enviar: (v) => api.post(`/recepciones/${id}/liberar`, { muestreo: tomar(v), pastillas: v.pastillas }),
    })
  const rechazar = () =>
    form({
      titulo: 'Rechazar ingreso', desc: 'La mercadería sale del stock y la orden vuelve a quedar pendiente.',
      campos: [
        { n: 'devolucion', l: 'Cómo vuelve', t: 'sel', todo: true, ops: [['PROVEEDOR_RECOGE', 'El proveedor recoge'], ['PROVEEDOR_PAGA_FLETE', 'El proveedor paga el flete']] },
        { n: 'motivo', l: 'Motivo', t: 'area' },
      ],
      accion: 'Rechazar', ok: 'Ingreso rechazado', enviar: (v) => api.post(`/recepciones/${id}/rechazar`, v),
    })
  return (
    <>
      <div className="fila"><h2 style={{ margin: 0 }}>{x.codigo}</h2><Estado e={x.estado} /></div>
      <div>
        <Dato l="Producto">{x.producto}</Dato>
        <Dato l="Proveedor">{x.proveedor}</Dato>
        <Dato l="Orden de compra">{x.oc}</Dato>
        <Dato l="Cantidad">{cant(x.cantidad, x.unidad)}{x.sacos ? ` en ${x.sacos} sacos` : ''}</Dato>
        <Dato l="Precio">{soles(x.precio)}</Dato>
        <Dato l="Almacén">{x.almacen}</Dato>
        <Dato l="Recibió">{x.usuario} · {momento(x.momento)}</Dato>
        {x.muestreo && ANALISIS.map(([n, l]) => <Dato key={n} l={l}>{x.muestreo[n]} %</Dato>)}
        {x.muestreado_por && <Dato l="Muestreó">{x.muestreado_por}</Dato>}
        {x.observacion && <Dato l="Observación">{x.observacion}</Dato>}
      </div>
      {x.precio > x.precio_oc && <Nota c="wa">El precio es mayor al de la orden ({soles(x.precio_oc)}).</Nota>}
      {x.estado === 'CUARENTENA' && (
        puede('recepcion.liberar') ? (
          <div className="pasos">
            <Btn tipo="p" onClick={liberar}>Muestrear y liberar</Btn>
            <Btn tipo="r" onClick={rechazar}>Rechazar</Btn>
          </div>
        ) : <Nota>Producción o Supervisión hace el muestreo para liberarlo.</Nota>
      )}
    </>
  )
}
