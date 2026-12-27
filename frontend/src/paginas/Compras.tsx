import { FileText, Plus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, useDatos, verPdf, type Fila } from '../api'
import { cant, dia, fecha, hoy, num, soles, sumarDias } from '../formato'
import { useSesion } from '../sesion'
import { Adjuntos, Btn, Card, Dato, Espera, Estado, Filtro, Nota, opciones, Pagina, Tabla, Tag, useAbrir, useUi } from '../ui'

function Vias({ v }: { v: Fila }) {
  return (
    <span className="fila" style={{ gap: 4 }}>
      {[['OC', v.oc], ['Ingreso', v.ingreso], ['Factura', v.factura]].map(([t, x]) => <Tag key={t as string} c={x ? 'ok' : 'n'}>{t}</Tag>)}
    </span>
  )
}

export default function Compras() {
  const { puede } = useSesion()
  const { form, detalle, toast } = useUi()
  const [ver, setVer] = useState('abiertas')
  const q = useDatos<Fila[]>('/ordenes-compra')
  const reqs = useDatos<Fila[]>('/requerimientos')
  const proveedores = useDatos<Fila[]>('/proveedores')
  const productos = useDatos<Fila[]>('/productos?categoria=MP,ENVASE,INSUMO')
  const abrir = (id: number) => detalle('Orden de compra', <Detalle id={id} />)
  useAbrir(abrir)

  const nueva = (r?: Fila) =>
    form({
      titulo: 'Nueva orden de compra', desc: 'Sin orden de compra, planta no puede recibir la mercadería.',
      inicial: { fecha_entrega: sumarDias(hoy(), 3), tipo_flete: 'PROPIO', ...(r && { items: [{ producto_id: r.producto_id, cantidad: r.cantidad, precio: r.ultimo_costo }] }) },
      campos: [
        { n: 'proveedor_id', l: 'Proveedor', t: 'sel', ops: opciones(proveedores.d), todo: true },
        { n: 'fecha_entrega', l: 'Entrega', t: 'fecha' },
        { n: 'tipo_flete', l: 'Flete', t: 'sel', ops: [['PROPIO', 'Propio'], ['PROVEEDOR', 'A cargo del proveedor']] },
        {
          n: 'items', l: 'Productos', t: 'lineas', campos: [
            { n: 'producto_id', l: 'Producto', t: 'sel', ops: opciones(productos.d), todo: true },
            { n: 'cantidad', l: 'Cantidad', t: 'num' },
            { n: 'precio', l: 'Precio sin IGV', t: 'num' },
          ],
        },
        { n: 'notas', l: 'Notas', t: 'area', op: true },
      ],
      extra: (v) => {
        const total = v.items.reduce((s: number, i: Fila) => s + Number(i.cantidad || 0) * Number(i.precio || 0), 0)
        const alzas = v.items.flatMap((i: Fila) => {
          const p = productos.d?.find((x) => String(x.id) === String(i.producto_id))
          return p?.ultimo_costo && Number(i.precio) > p.ultimo_costo ? [`${p.nombre}: antes ${soles(p.ultimo_costo)}`] : []
        })
        return (
          <>
            <Dato l="Subtotal sin IGV">{soles(total)}</Dato>
            {alzas.length > 0 && <Nota c="wa">Sube el precio. {alzas.join('; ')}. Producción recibirá el aviso para revisar el costeo.</Nota>}
          </>
        )
      },
      accion: 'Emitir', ok: 'Orden emitida',
      enviar: (v) => api.post('/ordenes-compra', { ...v, requerimientos: r ? [r.id] : [] }),
    })
  const filas = (q.d ?? []).filter((o) => ver === 'todas' || (ver === 'abiertas' ? ['EMITIDA', 'PARCIAL'].includes(o.estado) : ['RECIBIDA', 'OBSERVADA'].includes(o.estado) || o.facturas.some((f: Fila) => f.observacion && !f.validada)))
  return (
    <Pagina titulo="Órdenes de compra" texto="La orden, el ingreso y la factura se cruzan antes de pagar." acciones={puede('compras.crear') && <Btn tipo="p" icono={Plus} g="nueva-oc" onClick={() => nueva()}>Nueva orden</Btn>}>
      {!!reqs.d?.length && (
        <Card titulo="Requerimientos de planta" cuerpo={false}>
          <Tabla
            filas={reqs.d}
            cols={[
              { t: 'Producto', v: (r) => <>{r.producto}<span className="sub">{r.codigo} · {r.motivo ?? 'Sin nota'}</span></> },
              { t: 'Cantidad', v: (r) => cant(r.cantidad, r.unidad), n: true },
              {
                t: '', v: (r) => (
                  <span className="fila">
                    {puede('compras.crear') && <Btn chico onClick={() => nueva(r)}>Crear orden</Btn>}
                    {puede('compras.requerir') && <Btn chico onClick={async () => { await api.post(`/requerimientos/${r.id}/anular`); toast('Requerimiento anulado') }}>Anular</Btn>}
                  </span>
                ),
              },
            ]}
          />
        </Card>
      )}
      <Filtro v={ver} onV={setVer} ops={[['abiertas', 'Por llegar'], ['factura', 'Por validar'], ['todas', 'Todas']]} />
      <Card titulo="Órdenes" cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={filas}
            onFila={(o) => abrir(o.id)}
            cols={[
              { t: 'Proveedor', v: (o) => <>{o.proveedor}<span className="sub">{o.codigo}</span></> },
              { t: 'Productos', v: (o) => o.items.map((i: Fila) => i.producto).join(', ') },
              { t: 'Entrega', v: (o) => dia(o.fecha_entrega) },
              { t: 'Total', v: (o) => soles(o.total), n: true },
              { t: '3 vías', v: (o) => <Vias v={o.vias} /> },
              { t: 'Estado', v: (o) => <Estado e={o.estado} /> },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}

function Detalle({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form, confirmar, toast } = useUi()
  const ir = useNavigate()
  const q = useDatos<Fila[]>('/ordenes-compra')
  const o = q.d?.find((x) => x.id === id)
  if (!o) return <Espera q={q} />
  const abierta = ['EMITIDA', 'PARCIAL'].includes(o.estado)
  const envases = o.items.some((i: Fila) => i.categoria === 'ENVASE')
  const factura = () =>
    form({
      titulo: 'Registrar factura del proveedor', desc: 'Se compara con la orden y con lo recibido.',
      inicial: { fecha: hoy(), total: o.total, igv: o.igv },
      campos: [
        { n: 'numero', l: 'Número', ayuda: 'Por ejemplo F001-123' },
        { n: 'fecha', l: 'Fecha', t: 'fecha' },
        { n: 'total', l: 'Total con IGV', t: 'num' },
        { n: 'igv', l: 'IGV', t: 'num' },
        { n: 'producto_facturado', l: 'Producto que dice la factura', op: true, todo: true, ayuda: 'Solo si nombra un producto distinto al que llegó' },
      ],
      ok: 'Factura registrada', enviar: (v) => api.post(`/ordenes-compra/${id}/factura`, v),
    })
  return (
    <>
      <div className="fila"><h2 style={{ margin: 0 }}>{o.codigo}</h2><Estado e={o.estado} /></div>
      <Vias v={o.vias} />
      <div>
        <Dato l="Proveedor">{o.proveedor}</Dato>
        <Dato l="Entrega">{fecha(o.fecha_entrega)}</Dato>
        <Dato l="Flete">{o.tipo_flete === 'PROPIO' ? 'Propio' : 'A cargo del proveedor'}</Dato>
        <Dato l="Total">{soles(o.total)}</Dato>
        {o.notas && <Dato l="Notas">{o.notas}</Dato>}
      </div>
      <Tabla
        filas={o.items}
        cols={[
          { t: 'Producto', v: (i) => <>{i.producto}{i.alza_pct > 0 && <span className="sub dn">Subió {i.alza_pct} %</span>}</> },
          { t: 'Pedido', v: (i) => num(i.cantidad), n: true },
          { t: 'Recibido', v: (i) => num(i.recibido), n: true },
          { t: 'Precio', v: (i) => soles(i.precio), n: true },
        ]}
      />
      {envases && abierta && puede('compras.requerir') && (
        <div className="fld">
          <label htmlFor="seg">Seguimiento de serigrafía {o.seguimiento_desde && `(desde el ${dia(o.seguimiento_desde)})`}</label>
          <select id="seg" className="inp" value={o.seguimiento ?? ''} onChange={(e) => api.patch(`/ordenes-compra/${id}`, { seguimiento: e.target.value || null }).catch((x) => toast(x.message, true))}>
            <option value="">Sin empezar</option>
            <option value="DISEÑO">Diseño</option>
            <option value="EN_SERIGRAFIA">En serigrafía</option>
            <option value="EN_CAMINO">En camino</option>
          </select>
        </div>
      )}
      {o.facturas.map((f: Fila) => (
        <div key={f.id} className="tile">
          <div className="fila"><b>Factura {f.numero}</b><Tag c={f.validada ? 'ok' : 'wa'}>{f.validada ? 'Validada' : 'Observada'}</Tag><b className="fin">{soles(f.total)}</b></div>
          {f.observacion && <span>{f.observacion}</span>}
          <Adjuntos entidad="factura_compra" id={f.id} tipo="ESCANEO" editar={puede('compras.validar')} />
          {!f.validada && puede('compras.validar') && (
            <div>
              <Btn chico onClick={() => form({ titulo: `Aceptar ${f.numero}`, desc: f.observacion, campos: [{ n: 'nota', l: 'Por qué se acepta la diferencia', t: 'area' }], accion: 'Aceptar', ok: 'Factura validada: pasó a cuentas por pagar', enviar: (v) => api.post(`/facturas-compra/${f.id}/aceptar`, v) })}>
                Aceptar diferencia
              </Btn>
            </div>
          )}
        </div>
      ))}
      <div className="pasos">
        <Btn icono={FileText} onClick={() => verPdf(`/ordenes-compra/${id}/pdf`)}>Ver PDF</Btn>
        {abierta && puede('recepcion.crear') && <Btn onClick={() => ir('/recepcion')}>Ir a recepción</Btn>}
        {puede('compras.validar') && !['ANULADA', 'VALIDADA'].includes(o.estado) && <Btn tipo="p" onClick={factura}>Registrar factura</Btn>}
        {puede('compras.crear') && o.estado === 'EMITIDA' && !o.facturas.length && (
          <Btn tipo="r" onClick={async () => { if (await confirmar(`Anular ${o.codigo}`, 'La orden dejará de aparecer en recepción.', 'Anular')) { await api.post(`/ordenes-compra/${id}/anular`); toast('Orden anulada') } }}>Anular</Btn>
        )}
      </div>
    </>
  )
}
