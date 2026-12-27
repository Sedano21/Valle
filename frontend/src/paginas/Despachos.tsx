import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, useDatos, verPdf, type Fila } from '../api'
import { cant, dia, legible, momento, num, paraCita, soles } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Dato, Espera, Estado, Filtro, Nota, Pagina, Pasos, Tabla, Tag, useAbrir, useUi } from '../ui'

const ETAPAS = ['POR_CARGAR', 'CARGADO', 'VALIDADO', 'CON_TRANSPORTE', 'CON_GUIA', 'FACTURADO', 'ENTREGADO']
const NOMBRES = ['Cargar', 'Validar', 'Transporte', 'Guías', 'Facturar', 'Entregar']

export default function Despachos() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const [ver, setVer] = useState('curso')
  const q = useDatos<Fila[]>('/despachos')
  const pedidos = useDatos<Fila[]>(puede('despachos.gestionar') ? '/pedidos?abiertos=true&modalidad=PLANTA' : null)
  const abrir = (id: number) => detalle('Despacho', <Detalle id={id} />, true)
  useAbrir(abrir)
  const usados = new Set((q.d ?? []).flatMap((d) => d.pedidos.map((p: Fila) => p.id)))
  const listos = (pedidos.d ?? []).filter((p) => ['PROGRAMADO', 'EN_PRODUCCION', 'LISTO'].includes(p.estado) && !usados.has(p.id))
  const nuevo = () => {
    const ops = listos.map((p): [number, string] => [p.id, `${p.codigo} · ${p.cliente} · ${p.items.map((i: Fila) => `${num(i.cantidad)} ${i.producto}`).join(', ')}`])
    form({
      titulo: 'Nuevo despacho', desc: 'Puedes juntar varios pedidos del mismo cliente. Producción recibe el aviso para registrar la carga.',
      campos: [{ n: 'pedidos', l: 'Pedidos', t: 'lineas', campos: [{ n: 'id', l: 'Pedido', t: 'sel', ops, todo: true }] }],
      accion: 'Crear', ok: 'Despacho creado', enviar: (v) => api.post('/despachos', { pedidos: v.pedidos.map((p: Fila) => p.id) }),
    })
  }
  const filas = (q.d ?? []).filter((d) => ver === 'todos' || (ver === 'curso') === (d.estado !== 'ENTREGADO'))
  return (
    <Pagina titulo="Despachos y guías" texto="Producción escribe las cantidades finales y de ahí salen las guías y la factura." acciones={puede('despachos.gestionar') && <Btn tipo="p" icono={Plus} g="nuevo-despacho" onClick={nuevo}>Nuevo despacho</Btn>}>
      <Filtro v={ver} onV={setVer} ops={[['curso', 'En curso'], ['entregados', 'Entregados'], ['todos', 'Todos']]} />
      <Card titulo="Despachos" cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={filas}
            onFila={(d) => abrir(d.id)}
            cols={[
              { t: 'Cliente', v: (d) => <>{d.cliente}<span className="sub">{d.codigo} · {d.pedidos.map((p: Fila) => p.codigo).join(', ')}</span></> },
              { t: 'Entrega', v: (d) => dia(d.pedidos[0]?.fecha_entrega) },
              { t: 'Carga', v: (d) => (d.kg ? `${num(d.kg)} kg` : '—'), n: true },
              { t: 'Transporte', v: (d) => <>{d.transportista?.empresa ?? '—'}{d.cita && <span className="sub">Cita {momento(d.cita)}</span>}</> },
              { t: 'Estado', v: (d) => <Estado e={d.estado} /> },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}

function Detalle({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form, toast } = useUi()
  const ir = useNavigate()
  const q = useDatos(`/despachos/${id}`)
  const existencias = useDatos<Fila[]>(puede('despachos.cargar') ? '/existencias' : null)
  const transportistas = useDatos<Fila[]>('/transportistas')
  const d = q.d
  if (!d) return <Espera q={q} />
  const paso = ETAPAS.indexOf(d.estado)
  const gestiona = puede('despachos.gestionar')
  const pedidos: Fila[] = d.pedidos.flatMap((p: Fila) => p.items)
  const vivas = d.guias.filter((g: Fila) => g.estado !== 'ANULADA')
  const sinOc = d.requiere.oc && !d.pedidos.some((p: Fila) => p.oc_cliente)

  const cargar = async () => {
    const previa = d.items.length ? d.items : await api.get(`/despachos/${id}/sugerencia`)
    const lotes = (existencias.d ?? []).filter((e) => e.estado === 'DISPONIBLE' && pedidos.some((p) => p.producto_id === e.producto_id))
    form({
      titulo: 'Registrar carga', ancho: true, desc: 'Escribe lo que de verdad subió al camión. Se propone primero el lote más antiguo.',
      inicial: { items: previa.map((i: Fila) => ({ pedido_item_id: i.pedido_item_id, lote: `${i.lote_id}-${i.almacen_id}`, cantidad: i.cantidad })) },
      campos: [{
        n: 'items', l: 'Carga', t: 'lineas', campos: [
          { n: 'pedido_item_id', l: 'Producto del pedido', t: 'sel', todo: true, ops: pedidos.map((p) => [p.id, `${p.producto} · pidieron ${cant(p.cantidad, p.unidad)}`]) },
          { n: 'lote', l: 'Lote', t: 'sel', ops: lotes.map((e) => [`${e.lote_id}-${e.almacen_id}`, `${e.lote} · ${e.producto} · ${e.almacen} (${num(e.cantidad)})`]) },
          { n: 'cantidad', l: 'Cantidad cargada', t: 'num' },
        ],
      }],
      accion: 'Guardar carga', ok: 'Carga registrada',
      enviar: (v) => api.put(`/despachos/${id}/carga`, { items: v.items.map((i: Fila) => { const [lote_id, almacen_id] = i.lote.split('-').map(Number); return { pedido_item_id: i.pedido_item_id, lote_id, almacen_id, cantidad: i.cantidad } }) }),
    })
  }
  const transporte = () => {
    const aptos = (transportistas.d ?? []).filter((t) => !d.requiere.cita || t.apto_cita)
    form({
      titulo: 'Transporte y cita', desc: d.requiere.cita ? 'Solo aparecen los vehículos habilitados para el centro de distribución.' : undefined,
      inicial: { transportista_id: d.transportista_id ?? '', zona_lejana: d.zona_lejana, cita: paraCita(d.cita) },
      campos: [
        { n: 'transportista_id', l: 'Transportista', t: 'sel', todo: true, ops: aptos.map((t) => [t.id, `${t.empresa} · ${t.placa ?? 'sin placa'} · ${num(t.tonelaje)} t`]) },
        { n: 'cita', l: 'Cita', t: 'cita', op: !d.requiere.cita },
        { n: 'motivo_cita', l: 'Motivo del cambio de cita', op: true, si: () => !!d.cita },
        { n: 'zona_lejana', l: 'Zona lejana (tarifa adicional)', t: 'check' },
      ],
      extra: (v) => {
        const t = aptos.find((x) => String(x.id) === String(v.transportista_id))
        return t && t.tipo !== 'AGENCIA' && <Dato l="Flete estimado">{soles(d.kg * (t.tarifa_kg + (v.zona_lejana ? t.adicional_zona : 0)))}</Dato>
      },
      ok: 'Transporte asignado', enviar: (v) => api.post(`/despachos/${id}/transporte`, v),
    })
  }
  const facturar = () =>
    form({
      titulo: 'Emitir factura', desc: 'Se factura exactamente lo que se cargó.', inicial: { oc_cliente: d.pedidos.find((p: Fila) => p.oc_cliente)?.oc_cliente },
      campos: [{ n: 'oc_cliente', l: 'OC del cliente', op: !d.requiere.oc, todo: true }], accion: 'Emitir',
      enviar: async (v) => {
        const c = await api.post('/comprobantes/factura', { despacho_id: id, oc_cliente: v.oc_cliente })
        toast(`${c.codigo}: ${legible(c.estado).toLowerCase()}`, c.estado === 'RECHAZADA')
        if (c.reclamos_pendientes.length) toast(`Hay ${c.reclamos_pendientes.length} reclamo(s) de este cliente por descontar`)
      },
    })
  return (
    <>
      <div className="fila"><h2 style={{ margin: 0 }}>{d.codigo}</h2><Estado e={d.estado} />{d.requiere.doble_guia && <Tag>Doble guía</Tag>}</div>
      <Pasos pasos={NOMBRES} actual={paso} />
      <div>
        <Dato l="Cliente">{d.cliente}</Dato>
        <Dato l="Pedidos">{d.pedidos.map((p: Fila) => p.codigo).join(', ')}</Dato>
        <Dato l="OC del cliente">{d.pedidos.map((p: Fila) => p.oc_cliente).filter(Boolean).join(', ') || '—'}</Dato>
        <Dato l="Peso">{num(d.kg)} kg</Dato>
        {d.transportista && <Dato l="Transporte">{d.transportista.empresa} · {d.transportista.placa ?? 'sin placa'}</Dato>}
        {d.flete !== null && <Dato l="Flete">{soles(d.flete)}</Dato>}
        {d.cita && <Dato l="Cita">{momento(d.cita)}</Dato>}
      </div>
      {sinOc && paso < 5 && <Nota c="wa">Falta la OC del cliente. Las guías pueden salir, pero la factura queda bloqueada hasta tenerla.</Nota>}
      <Tabla
        filas={d.items}
        vacio="Producción todavía no registra la carga."
        cols={[
          { t: 'Producto', v: (i) => <>{i.producto}<span className="sub mono">{i.lote}</span></> },
          { t: 'Cargado', v: (i) => cant(i.cantidad, i.unidad), n: true },
          { t: 'Kg', v: (i) => num(i.kg), n: true },
        ]}
      />
      {d.guias.length > 0 && (
        <>
          <h3>Guías</h3>
          <Tabla
            filas={d.guias}
            cols={[
              { t: 'Guía', v: (g) => <>{g.codigo}<span className="sub">{g.tipo === 'TRASLADO' ? 'Traslado' : 'Venta'} · hacia {g.llegada.direccion}</span></> },
              { t: 'Estado', v: (g) => <><Estado e={g.estado} />{g.respuesta?.mensaje && g.estado !== 'ACEPTADA' && <span className="sub">{g.respuesta.mensaje}</span>}</> },
              {
                t: '', v: (g) => (
                  <span className="fila">
                    <Btn chico onClick={() => verPdf(`/guias/${g.id}/pdf`)}>PDF</Btn>
                    {gestiona && ['PENDIENTE', 'ENVIADA'].includes(g.estado) && <Btn chico onClick={() => api.post(`/guias/${g.id}/reintentar`)}>Reintentar</Btn>}
                  </span>
                ),
              },
            ]}
          />
        </>
      )}
      {d.comprobantes.map((c: Fila) => (
        <Dato key={c.id} l="Comprobante"><button className="enlace" onClick={() => ir(`/facturacion?id=${c.id}`)}>{c.codigo}</button> · {soles(c.total)}</Dato>
      ))}
      {d.citas.length > 1 && (
        <details className="chico">
          <summary>Cambios de cita ({d.citas.length - 1})</summary>
          {d.citas.map((c: Fila) => <p key={c.id}>{momento(c.cita)}: {c.motivo ?? 'sin motivo'}</p>)}
        </details>
      )}
      <div className="pasos">
        {puede('despachos.cargar') && paso <= 3 && <Btn tipo={paso === 0 ? 'p' : undefined} onClick={cargar}>{paso ? 'Corregir carga' : 'Registrar carga'}</Btn>}
        {gestiona && paso === 1 && <Btn tipo="p" onClick={() => api.post(`/despachos/${id}/validar`)}>Validar cliente y cantidades</Btn>}
        {gestiona && [2, 3].includes(paso) && <Btn tipo={paso === 2 ? 'p' : undefined} onClick={transporte}>{paso === 2 ? 'Asignar transporte' : 'Cambiar transporte'}</Btn>}
        {gestiona && paso === 3 && <Btn tipo="p" onClick={async () => { const r = await api.post(`/despachos/${id}/guias`); const mal = r.guias.some((g: Fila) => g.estado === 'RECHAZADA'); toast(mal ? 'SUNAT rechazó una guía' : 'Guías emitidas', mal) }}>Emitir {d.requiere.doble_guia ? 'las 2 guías' : 'guía'}</Btn>}
        {puede('facturacion.emitir') && paso === 4 && <Btn tipo="p" onClick={facturar}>Facturar</Btn>}
        {gestiona && paso === 5 && <Btn tipo="p" onClick={async () => { await api.post(`/despachos/${id}/entregar`); toast('Entrega registrada') }}>Marcar entregado</Btn>}
        {gestiona && paso >= 3 && paso < 6 && d.cita && (
          <Btn onClick={() => form({ titulo: 'Cambiar cita', inicial: { cita: paraCita(d.cita) }, campos: [{ n: 'cita', l: 'Nueva cita', t: 'cita', todo: true }, { n: 'motivo', l: 'Motivo', t: 'area' }], ok: 'Cita actualizada', enviar: (v) => api.post(`/despachos/${id}/cita`, v) })}>Cambiar cita</Btn>
        )}
        {gestiona && paso === 4 && vivas.length > 0 && (
          <Btn tipo="r" onClick={() => form({
            titulo: 'Anular guías', desc: 'El stock vuelve al almacén y se puede corregir la carga o el transporte.', campos: [{ n: 'motivo', l: 'Motivo', t: 'area' }], accion: 'Anular',
            enviar: async (v) => { const r = await api.post(`/despachos/${id}/anular-guias`, v); toast(r.baja_manual ? 'Anuladas aquí. Falta darlas de baja también en SUNAT' : 'Guías anuladas') },
          })}>Anular guías</Btn>
        )}
      </div>
    </>
  )
}
