import { FileText, Plus, ShoppingBag } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, useDatos, type Fila } from '../api'
import { cant, dia, fecha, hoy, num, soles, sumarDias } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Dato, Espera, Estado, Filtro, lista, Nota, opciones, Pagina, Pasos, Tabla, Tag, useAbrir, useUi } from '../ui'

const ETAPAS = ['POR_CONFIRMAR', 'PROGRAMADO', 'EN_PRODUCCION', 'LISTO', 'DESPACHADO', 'FACTURADO', 'COBRADO']
const MODALIDAD: Record<string, string> = { PLANTA: 'De planta', VENTA_DIRECTA: 'Venta directa', NOTA_PEDIDO: 'Nota de pedido' }

/** Stock libre y precio pactado de cada línea, mientras se escribe el pedido. */
function Disponible({ v }: { v: Fila }) {
  const [info, setInfo] = useState<Record<string, Fila>>({})
  const clave = v.items.map((i: Fila) => i.producto_id).join(',') + v.cliente_id
  useEffect(() => {
    let vigente = true
    v.items.forEach((i: Fila) => {
      if (!i.producto_id) return
      api.get(`/disponibilidad?producto_id=${i.producto_id}${v.cliente_id ? `&cliente_id=${v.cliente_id}` : ''}`)
        .then((d) => vigente && setInfo((x) => ({ ...x, [i.producto_id]: d })), () => {})
    })
    return () => { vigente = false }
  }, [clave])
  return (
    <>
      {v.items.map((i: Fila, n: number) => {
        const d = info[i.producto_id]
        if (!d) return null
        const falta = Number(i.cantidad || 0) - d.disponible
        return (
          <Nota key={n} c={falta > 0 ? 'wa' : 'ok'}>
            Línea {n + 1}: {cant(d.disponible, d.unidad)} libres. {falta > 0 && `Faltan ${num(falta)}: Producción recibirá el aviso. `}
            {d.precio !== null && `Precio pactado ${soles(d.precio)} sin IGV.`}
          </Nota>
        )
      })}
    </>
  )
}

export default function Pedidos() {
  const { puede, solo } = useSesion()
  const { form, detalle } = useUi()
  const [ver, setVer] = useState('abiertos')
  const q = useDatos<Fila[]>('/pedidos')
  const productos = useDatos<Fila[]>('/productos')
  const clientes = useDatos<Fila[]>('/clientes')
  const proveedores = useDatos<Fila[]>(puede('compras.ver') ? '/proveedores' : null)
  const abrir = (id: number) => detalle('Pedido', <Detalle id={id} />)
  useAbrir(abrir)

  const nuevo = (modalidad: string) => {
    const planta = modalidad === 'PLANTA'
    const prods = (productos.d ?? []).filter((p) => (modalidad === 'VENTA_DIRECTA' ? true : p.categoria === 'PT'))
    form({
      titulo: { PLANTA: 'Nuevo pedido', VENTA_DIRECTA: 'Venta directa', NOTA_PEDIDO: 'Nota de pedido' }[modalidad]!,
      desc: {
        PLANTA: 'Producción y Administración reciben el aviso al guardar.',
        VENTA_DIRECTA: 'El proveedor entrega al cliente sin pasar por planta. Queda la cuenta por cobrar y por pagar.',
        NOTA_PEDIDO: 'Documento interno sin comprobante. Descuenta stock y queda por cobrar.',
      }[modalidad],
      inicial: { fecha_entrega: planta ? sumarDias(hoy(), 1) : hoy(), prioridad: 2, canal: 'DIRECTO' },
      campos: [
        { n: 'cliente_id', l: 'Cliente', t: 'sel', ops: opciones(clientes.d), todo: true },
        { n: 'proveedor_id', l: 'Proveedor que entrega', t: 'sel', ops: opciones(proveedores.d), todo: true, si: () => modalidad === 'VENTA_DIRECTA' },
        { n: 'fecha_entrega', l: 'Fecha de entrega', t: 'fecha' },
        { n: 'canal', l: 'Llegó por', t: 'sel', ops: lista('DIRECTO WHATSAPP LLAMADA CORREO'), si: () => !solo('VENTAS_LIMA') },
        { n: 'oc_cliente', l: 'OC del cliente', op: true, si: () => modalidad !== 'NOTA_PEDIDO' },
        { n: 'prioridad', l: 'Prioridad', t: 'sel', ops: [[2, 'Normal'], [1, 'Urgente']], si: () => planta },
        {
          n: 'items', l: 'Productos', t: 'lineas', campos: [
            { n: 'producto_id', l: 'Producto', t: 'sel', ops: opciones(prods), todo: true },
            { n: 'cantidad', l: 'Cantidad', t: 'num' },
            { n: 'precio', l: 'Precio sin IGV', t: 'num', op: true },
            ...(planta ? [{ n: 'marca', l: 'Marca', op: true }] : []),
            ...(modalidad === 'VENTA_DIRECTA' ? [{ n: 'costo_proveedor', l: 'Costo del proveedor', t: 'num' as const }] : []),
          ],
        },
        { n: 'notas', l: 'Notas', t: 'area', op: true },
      ],
      extra: (v) => modalidad !== 'VENTA_DIRECTA' && <Disponible v={v} />,
      accion: 'Registrar',
      ok: 'Pedido registrado',
      enviar: (v) => api.post('/pedidos', { ...v, modalidad }),
    })
  }

  const filas = (q.d ?? []).filter((p) =>
    ver === 'todos' ? true : ver === 'abiertos' ? !['COBRADO', 'ANULADO', 'FACTURADO'].includes(p.estado) : p.modalidad === ver)
  return (
    <Pagina
      titulo="Pedidos"
      texto="Un solo registro para todo lo que se vende, con stock a la vista."
      acciones={
        <>
          {puede('pedidos.directa') && <Btn icono={ShoppingBag} g="venta-directa" onClick={() => nuevo('VENTA_DIRECTA')}>Venta directa</Btn>}
          {puede('pedidos.directa') && <Btn icono={FileText} onClick={() => nuevo('NOTA_PEDIDO')}>Nota de pedido</Btn>}
          {puede('pedidos.crear') && <Btn icono={Plus} tipo="p" g="nuevo-pedido" onClick={() => nuevo('PLANTA')}>Nuevo pedido</Btn>}
        </>
      }
    >
      <Filtro v={ver} onV={setVer} ops={[['abiertos', 'Abiertos'], ['PLANTA', 'De planta'], ['VENTA_DIRECTA', 'Ventas directas'], ['NOTA_PEDIDO', 'Notas de pedido'], ['todos', 'Todos']]} />
      <Card titulo="Lista de pedidos" sub={q.d && `${filas.length}`} cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={filas}
            onFila={(p) => abrir(p.id)}
            cols={[
              { t: 'Cliente', v: (p) => <>{p.cliente}<span className="sub">{p.codigo}{p.prioridad === 1 && ' · urgente'}</span></> },
              { t: 'Productos', v: (p) => p.items.map((i: Fila) => `${num(i.cantidad)} ${i.producto}`).join(', ') },
              { t: 'Entrega', v: (p) => dia(p.fecha_confirmada ?? p.fecha_entrega) },
              { t: 'Total sin IGV', v: (p) => soles(p.total), n: true },
              { t: 'Estado', v: (p) => <Estado e={p.estado} /> },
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
  const q = useDatos(`/pedidos/${id}`)
  const p = q.d
  if (!p) return <Espera q={q} />
  const planta = p.modalidad === 'PLANTA'
  const confirmar = () =>
    form({
      titulo: 'Confirmar fecha', desc: `El cliente pidió el ${fecha(p.fecha_entrega)}.`,
      campos: [{ n: 'fecha', l: 'Fecha que Producción confirma', t: 'fecha', todo: true }],
      inicial: { fecha: p.fecha_confirmada ?? p.fecha_entrega }, ok: 'Fecha confirmada', accion: 'Confirmar',
      enviar: (v) => api.post(`/pedidos/${id}/confirmar`, v),
    })
  const editar = () =>
    form({
      titulo: 'Editar pedido', inicial: p,
      campos: [
        { n: 'oc_cliente', l: 'OC del cliente', op: true },
        ...(puede('pedidos.anular') ? [{ n: 'prioridad', l: 'Prioridad', t: 'sel' as const, ops: [[2, 'Normal'], [1, 'Urgente']] as [number, string][] }] : []),
        { n: 'notas', l: 'Notas', t: 'area', op: true },
      ],
      ok: 'Pedido actualizado', enviar: (v) => api.patch(`/pedidos/${id}`, v),
    })
  const anular = () =>
    form({
      titulo: `Anular ${p.codigo}`, campos: [{ n: 'motivo', l: 'Motivo', t: 'area' }], accion: 'Anular', ok: 'Pedido anulado',
      enviar: (v) => api.post(`/pedidos/${id}/anular`, v),
    })
  return (
    <>
      <div className="fila">
        <h2 style={{ margin: 0 }}>{p.codigo}</h2>
        <Estado e={p.estado} />
        <Tag>{MODALIDAD[p.modalidad]}</Tag>
      </div>
      {planta && p.estado !== 'ANULADO' && <Pasos pasos={['Confirmar', 'Programar', 'Producir', 'Listo', 'Despachar', 'Facturar', 'Cobrar']} actual={p.estado === 'COBRADO' ? 7 : ETAPAS.indexOf(p.estado)} />}
      <div>
        <Dato l="Cliente">{p.cliente}</Dato>
        <Dato l="Registró">{p.usuario}</Dato>
        <Dato l="Entrega pedida">{fecha(p.fecha_entrega)}</Dato>
        {planta && <Dato l="Fecha confirmada">{fecha(p.fecha_confirmada)}</Dato>}
        <Dato l="OC del cliente">{p.oc_cliente ?? '—'}</Dato>
        {p.notas && <Dato l="Notas">{p.notas}</Dato>}
      </div>
      <Tabla
        filas={p.items}
        cols={[
          { t: 'Producto', v: (i) => <>{i.producto}<span className="sub">{i.marca}</span></> },
          { t: 'Cantidad', v: (i) => cant(i.cantidad, i.unidad), n: true },
          { t: 'Precio', v: (i) => soles(i.precio), n: true },
          ...(planta ? [{ t: 'Libre en stock', v: (i: Fila) => num(i.disponible), n: true }] : []),
        ]}
      />
      {p.ordenes.length > 0 && <Dato l="Órdenes de producción">{p.ordenes.map((o: Fila) => o.codigo).join(', ')}</Dato>}
      {p.despachos.length > 0 && <Dato l="Despacho">{p.despachos.map((o: Fila) => o.codigo).join(', ')}</Dato>}
      <div className="pasos">
        {planta && puede('pedidos.confirmar') && ['POR_CONFIRMAR', 'PROGRAMADO'].includes(p.estado) && <Btn tipo="p" onClick={confirmar}>Confirmar fecha</Btn>}
        {(puede('pedidos.crear') || puede('facturacion.emitir')) && p.estado !== 'ANULADO' && <Btn onClick={editar}>Editar</Btn>}
        {puede('pedidos.anular') && p.estado !== 'ANULADO' && <Btn tipo="r" onClick={anular}>Anular</Btn>}
      </div>
    </>
  )
}
