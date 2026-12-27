import { FilePlus, FileText } from 'lucide-react'
import { useState } from 'react'
import { api, useDatos, verPdf, type Fila } from '../api'
import { dia, fecha, hoy, legible, mes, soles } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Dato, Espera, Estado, Filtro, Nota, Pagina, Subir, Tabla, Tabs, Tag, useAbrir, useTab, useUi } from '../ui'

const TIPO: Record<string, string> = { FACTURA: 'Factura', BOLETA: 'Boleta', NC: 'Nota de crédito', ND: 'Nota de débito', NOTA_PEDIDO: 'Nota de pedido' }
const MOTIVO: Record<string, string> = { REBATE: 'Rebate', DEVOLUCION: 'Devolución o rotos', DESCUENTO_ITEM: 'Descuento', AUMENTO: 'Aumento de valor', SALDO_INICIAL: 'Saldo inicial' }

export default function Facturacion() {
  const { puede, yo } = useSesion()
  const { form, detalle, toast } = useUi()
  const emite = puede('facturacion.emitir')
  const pestanas = ['Comprobantes', ...(emite ? ['Portal del cliente', 'Rebates'] : [])]
  const [tab, setTab] = useTab(pestanas)
  const [tipo, setTipo] = useState('')
  const q = useDatos<Fila[]>('/comprobantes')
  const pedidos = useDatos<Fila[]>(emite ? '/pedidos?modalidad=VENTA_DIRECTA' : null)
  const reclamos = useDatos<Fila[]>(puede('reclamos.ver') ? '/reclamos' : null)
  const abrir = (id: number) => detalle('Comprobante', <Detalle id={id} />, true)
  useAbrir(abrir)
  const directas = (pedidos.d ?? []).filter((p) => p.estado === 'ENTREGADO')
  const pendientes = (reclamos.d ?? []).filter((r) => r.estado === 'DECIDIDO' && r.descuento > 0)
  const facturasDe = (cliente?: number) => (q.d ?? []).filter((c) => ['FACTURA', 'BOLETA'].includes(c.tipo) && c.estado === 'ACEPTADA' && (!cliente || c.cliente_id === cliente))
  const nota = (r?: Fila) =>
    form({
      titulo: r ? `Nota de crédito por ${r.codigo}` : 'Nota de crédito o débito',
      desc: r ? `${r.cliente}: ${r.detalle}` : 'Descuenta el saldo de la factura elegida.',
      inicial: r ? { motivo: 'DEVOLUCION', monto: r.descuento, descripcion: `Descuento por reclamo ${r.codigo}` } : { motivo: 'REBATE' },
      campos: [
        { n: 'motivo', l: 'Motivo', t: 'sel', ops: ['REBATE', 'DEVOLUCION', 'DESCUENTO_ITEM', ...(r ? [] : ['AUMENTO'])].map((m) => [m, m === 'AUMENTO' ? 'Aumento de valor (nota de débito)' : MOTIVO[m]]) },
        { n: 'monto', l: 'Monto sin IGV', t: 'num' },
        { n: 'referencia_id', l: 'Factura que modifica', t: 'sel', todo: true, ops: facturasDe(r?.cliente_id).map((c) => [c.id, `${c.codigo} · ${c.cliente} · saldo ${soles(c.saldo)}`]) },
        { n: 'descripcion', l: 'Descripción', todo: true },
      ],
      accion: 'Emitir', ok: 'Nota emitida',
      enviar: (v) => api.post('/comprobantes/nota', { ...v, tipo: v.motivo === 'AUMENTO' ? 'ND' : 'NC', reclamo_id: r?.id }),
    })
  const filas = (q.d ?? []).filter((c) => !tipo || (tipo === 'NOTAS' ? ['NC', 'ND'].includes(c.tipo) : tipo === 'VENTAS' ? ['FACTURA', 'BOLETA'].includes(c.tipo) : c.tipo === tipo))
  return (
    <Pagina titulo="Facturación" texto="Facturas, notas y el sustento que pide cada cliente." acciones={emite && <Btn tipo="p" icono={FilePlus} g="nueva-nota" onClick={() => nota()}>Nota de crédito o débito</Btn>}>
      {yo.sunat === 'simulado' && <Nota c="wa">SUNAT está en modo de prueba. Los comprobantes no tienen valor tributario hasta conectar un proveedor autorizado.</Nota>}
      {pestanas.length > 1 && <Tabs ops={pestanas} v={tab} onV={setTab} />}
      {tab === 'Comprobantes' && (
        <>
          {directas.length > 0 && (
            <Card titulo="Ventas directas por facturar" cuerpo={false}>
              <Tabla
                filas={directas}
                cols={[
                  { t: 'Cliente', v: (p) => <>{p.cliente}<span className="sub">{p.codigo}</span></> },
                  { t: 'Total sin IGV', v: (p) => soles(p.total), n: true },
                  { t: '', v: (p) => <Btn chico tipo="p" onClick={async () => { const c = await api.post('/comprobantes/factura', { pedido_id: p.id }); toast(`${c.codigo}: ${legible(c.estado).toLowerCase()}`, c.estado === 'RECHAZADA') }}>Facturar</Btn> },
                ]}
              />
            </Card>
          )}
          {emite && pendientes.length > 0 && (
            <Card titulo="Reclamos por descontar" cuerpo={false}>
              <Tabla
                filas={pendientes}
                cols={[
                  { t: 'Cliente', v: (r) => <>{r.cliente}<span className="sub">{r.codigo} · {r.detalle}</span></> },
                  { t: 'Descuento', v: (r) => soles(r.descuento), n: true },
                  { t: '', v: (r) => <Btn chico onClick={() => nota(r)}>Emitir nota</Btn> },
                ]}
              />
            </Card>
          )}
          <Filtro v={tipo} onV={setTipo} ops={[['', 'Todos'], ['VENTAS', 'Facturas y boletas'], ['NOTAS', 'Notas'], ['NOTA_PEDIDO', 'Notas de pedido']]} />
          <Card titulo="Comprobantes" cuerpo={false}>
            <Espera q={q} />
            {q.d && (
              <Tabla
                filas={filas}
                onFila={(c) => abrir(c.id)}
                cols={[
                  { t: 'Comprobante', v: (c) => <>{c.codigo}<span className="sub">{TIPO[c.tipo]}{c.referencia && ` de ${c.referencia}`}</span></> },
                  { t: 'Cliente', v: (c) => c.cliente },
                  { t: 'Emisión', v: (c) => dia(c.fecha) },
                  { t: 'Vence', v: (c) => (c.portal_estado && c.portal_estado !== 'APROBADO' ? 'Al aprobar en el portal' : fecha(c.vence)) },
                  { t: 'Total', v: (c) => soles(c.total), n: true },
                  { t: 'Saldo', v: (c) => (c.tipo === 'NC' ? '—' : soles(c.saldo)), n: true },
                  { t: 'Estado', v: (c) => <Estado e={c.estado} /> },
                ]}
              />
            )}
          </Card>
        </>
      )}
      {tab === 'Portal del cliente' && <Portal filas={(q.d ?? []).filter((c) => c.portal_estado && !['ANULADA', 'RECHAZADA'].includes(c.estado))} abrir={abrir} />}
      {tab === 'Rebates' && <Rebates />}
    </Pagina>
  )
}

function Portal({ filas, abrir }: { filas: Fila[]; abrir: (id: number) => void }) {
  return (
    <Card titulo="Seguimiento del portal" sub="El plazo de pago corre desde la aprobación" cuerpo={false}>
      <Tabla
        filas={filas}
        onFila={(c) => abrir(c.id)}
        vacio="No hay comprobantes para el portal."
        cols={[
          { t: 'Factura', v: (c) => <>{c.codigo}<span className="sub">{c.cliente} · OC {c.oc_cliente ?? '—'}</span></> },
          { t: 'Pasos', v: (c) => `${c.portal_checklist.length} de 4` },
          { t: 'Aprobada', v: (c) => fecha(c.portal_aprobado) },
          { t: 'Vence', v: (c) => (c.portal_estado === 'APROBADO' ? fecha(c.vence) : 'Por aprobar') },
          { t: 'Total', v: (c) => soles(c.total), n: true },
          { t: 'Portal', v: (c) => <Estado e={c.portal_estado} /> },
        ]}
      />
    </Card>
  )
}

function Rebates() {
  const [periodo, setPeriodo] = useState(mes())
  const [anio, m] = periodo.split('-').map(Number)
  const q = useDatos(periodo ? `/rebates?anio=${anio}&mes=${m}` : null)
  return (
    <Card
      titulo="Rebates del mes"
      cuerpo={false}
      accion={
        <>
          <input type="month" className="inp" style={{ height: 36 }} aria-label="Mes" value={periodo} onChange={(e) => setPeriodo(e.target.value)} />
          <Btn chico onClick={() => verPdf(`/rebates?anio=${anio}&mes=${m}&excel=true`)}>Excel</Btn>
        </>
      }
    >
      <Espera q={q} />
      {q.d && (
        <>
          <Tabla
            filas={q.d.notas}
            vacio="No hay notas por rebate en este mes."
            cols={[
              { t: 'Nota', v: (n) => <>{n.codigo}<span className="sub">de {n.referencia}</span></> },
              { t: 'Cliente', v: (n) => n.cliente },
              { t: 'Fecha', v: (n) => fecha(n.fecha) },
              { t: 'Total', v: (n) => soles(n.total), n: true },
            ]}
          />
          <div className="cb"><Dato l="Total del mes">{soles(q.d.total)}</Dato></div>
        </>
      )}
    </Card>
  )
}

function Detalle({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/comprobantes')
  const emite = puede('facturacion.emitir')
  const cobros = useDatos<Fila[]>(puede('cobranzas.ver') ? `/comprobantes/${id}/cobros` : null)
  const c = q.d?.find((x) => x.id === id)
  if (!c) return q.d ? <Nota c="wa">Este comprobante es antiguo y ya no está en la lista reciente.</Nota> : <Espera q={q} />
  return (
    <>
      <div className="fila"><h2 style={{ margin: 0 }}>{c.codigo}</h2><Estado e={c.estado} /><Tag>{TIPO[c.tipo]}</Tag></div>
      {c.estado !== 'ACEPTADA' && c.respuesta?.mensaje && <Nota c={c.estado === 'RECHAZADA' ? 'er' : 'wa'}>{c.respuesta.mensaje}</Nota>}
      <div>
        <Dato l="Cliente">{c.cliente}</Dato>
        <Dato l="Emisión">{fecha(c.fecha)}</Dato>
        {c.tipo !== 'NC' && <Dato l="Vence">{fecha(c.vence)}</Dato>}
        {c.oc_cliente && <Dato l="OC del cliente">{c.oc_cliente}</Dato>}
        {c.lotes && <Dato l="Lotes">{c.lotes}</Dato>}
        {c.referencia && <Dato l="Modifica">{c.referencia}</Dato>}
        {c.motivo && <Dato l="Motivo">{MOTIVO[c.motivo] ?? legible(c.motivo)}</Dato>}
      </div>
      <Tabla
        filas={c.items}
        cols={[
          { t: 'Descripción', v: (i) => i.descripcion },
          { t: 'Cantidad', v: (i) => i.cantidad, n: true },
          { t: 'Precio', v: (i) => soles(i.precio), n: true },
          { t: 'Importe', v: (i) => soles(i.subtotal), n: true },
        ]}
      />
      <div>
        <Dato l="Gravado">{soles(c.gravado)}</Dato>
        <Dato l="Exonerado">{soles(c.exonerado)}</Dato>
        <Dato l="IGV">{soles(c.igv)}</Dato>
        <Dato l="Total">{soles(c.total)}</Dato>
        {c.tipo !== 'NC' && <Dato l="Saldo">{soles(c.saldo)}</Dato>}
      </div>
      {!!cobros.d?.length && (
        <>
          <h3>Cobros</h3>
          {cobros.d.map((x) => <Dato key={x.id} l={`${fecha(x.fecha)} · ${x.cuenta} · ${x.operacion ?? 'sin operación'}`}>{soles(x.monto)}</Dato>)}
        </>
      )}
      <div className="pasos">
        <Btn icono={FileText} onClick={() => verPdf(`/comprobantes/${id}/pdf`)}>Ver PDF</Btn>
        {emite && ['PENDIENTE', 'ENVIADA'].includes(c.estado) && <Btn tipo="p" onClick={() => api.post(`/comprobantes/${id}/reintentar`)}>Reintentar envío</Btn>}
        {emite && c.estado === 'ACEPTADA' && (
          <Btn tipo="r" onClick={() => form({ titulo: `Dar de baja ${c.codigo}`, desc: 'Solo hasta 7 días después de emitido y sin cobros aplicados.', campos: [{ n: 'motivo', l: 'Motivo', t: 'area' }], accion: 'Dar de baja', ok: 'Comprobante anulado', enviar: (v) => api.post(`/comprobantes/${id}/anular`, v) })}>Dar de baja</Btn>
        )}
      </div>
      {emite && c.portal_estado && <Sustento c={c} />}
    </>
  )
}

function Sustento({ c }: { c: Fila }) {
  const { form, toast } = useUi()
  const q = useDatos(`/comprobantes/${c.id}/sustento`)
  const archivos = useDatos<Fila[]>(`/archivos?entidad=comprobante&entidad_id=${c.id}`)
  if (!q.d) return <Espera q={q} />
  const unido = archivos.d?.find((a) => a.tipo === 'SUSTENTO')
  const portal = (v: Fila) => api.post(`/comprobantes/${c.id}/portal`, v)
  const marcar = (n: number) => portal({ checklist: c.portal_checklist.includes(n) ? c.portal_checklist.filter((x: number) => x !== n) : [...c.portal_checklist, n] }).catch((e) => toast(e.message, true))
  return (
    <>
      <h3>PDF de sustento</h3>
      <p className="chico" style={{ margin: 0 }}>Cinco documentos en el orden que pide el portal.</p>
      <div>
        {q.d.documentos.map((x: Fila, i: number) => (
          <div className={`chk ${x.listo ? 'on' : ''}`} key={x.tipo}>
            <span className="bx">{x.listo ? '✓' : ''}</span>
            <span>{i + 1}. {x.nombre}{x.archivo && <span className="sub chico"> · {x.archivo.nombre}</span>}{x.automatico && <span className="chico"> · automática</span>}</span>
            <span className="fin"><Subir texto={x.archivo ? 'Cambiar' : 'Subir'} ruta="/archivos" campos={{ entidad: 'comprobante', entidad_id: c.id, tipo: x.tipo }} acepta=".pdf,.png,.jpg,.jpeg" /></span>
          </div>
        ))}
      </div>
      <div className="pasos">
        <Btn tipo="p" desactivado={!q.d.listo} onClick={async () => { await api.post(`/comprobantes/${c.id}/sustento`); toast('PDF de sustento listo') }}>{unido ? 'Volver a unir' : 'Unir en un PDF'}</Btn>
        {unido && <Btn icono={FileText} onClick={() => verPdf(`/archivos/${unido.id}`)}>Ver sustento</Btn>}
      </div>
      <h3>Portal del cliente</h3>
      <div>
        {q.d.pasos.map((p: string, i: number) => (
          <button key={p} className={`chk ${c.portal_checklist.includes(i) ? 'on' : ''}`} style={{ width: '100%', textAlign: 'left' }} aria-pressed={c.portal_checklist.includes(i)} onClick={() => marcar(i)}>
            <span className="bx">{c.portal_checklist.includes(i) ? '✓' : ''}</span>{p}
          </button>
        ))}
      </div>
      <div className="fila">
        <Estado e={c.portal_estado} />
        {['POR_SUBIR', 'OBSERVADO'].includes(c.portal_estado) && <Btn chico tipo="p" onClick={() => portal({ estado: 'SUBIDO' })}>Marcar subido</Btn>}
        {['SUBIDO', 'OBSERVADO'].includes(c.portal_estado) && (
          <Btn chico tipo="g" onClick={() => form({ titulo: 'Aprobado en el portal', desc: 'Con esta fecha se calcula el vencimiento real.', inicial: { fecha_aprobacion: hoy() }, campos: [{ n: 'fecha_aprobacion', l: 'Fecha de aprobación', t: 'fecha', todo: true }], ok: 'Vencimiento actualizado', enviar: (v) => portal({ ...v, estado: 'APROBADO' }) })}>Aprobado</Btn>
        )}
        {c.portal_estado === 'SUBIDO' && <Btn chico tipo="r" onClick={() => portal({ estado: 'OBSERVADO' })}>Observado</Btn>}
      </div>
    </>
  )
}
