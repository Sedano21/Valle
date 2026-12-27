import { useState } from 'react'
import { api, useDatos, type Fila } from '../api'
import { enDias, fecha, hoy, momento, soles, sumarDias } from '../formato'
import { useSesion } from '../sesion'
import { Adjuntos, Btn, Card, Dato, Espera, Estado, Kpi, Nota, opciones, Pagina, Pasos, Tabla, Tabs, Tag, useTab, useUi } from '../ui'

const PRIORIDAD: Record<number, string> = { 1: 'SUNAT', 2: 'Planilla', 3: 'Préstamos', 4: 'Proveedores' }
const ETAPAS = ['BORRADOR', 'PROPUESTA', 'APROBADA', 'PAGADA']

export default function Pagos() {
  const { puede } = useSesion()
  const pestanas = ['Planilla de la semana', ...(puede('cobranzas.ver') ? ['Cuentas por pagar'] : [])]
  const [tab, setTab] = useTab(pestanas)
  return (
    <Pagina titulo="Planilla de pagos" texto="Primero SUNAT, después planilla, préstamos y proveedores.">
      {pestanas.length > 1 && <Tabs ops={pestanas} v={tab} onV={setTab} />}
      {tab === 'Cuentas por pagar' ? <PorPagar /> : <Planilla />}
    </Pagina>
  )
}

function Planilla() {
  const { puede } = useSesion()
  const { form, detalle, confirmar, toast } = useUi()
  const q = useDatos('/planillas-pago')
  const cuentas = useDatos<Fila[]>(puede('cobranzas.ver') ? '/cuentas' : null)
  const [elegida, setElegida] = useState('')
  const [ajustes, setAjustes] = useState<Record<number, string>>({})
  if (!q.d) return <Espera q={q} />
  const { planillas, semana, caja } = q.d
  const p: Fila | undefined = planillas.find((x: Fila) => x.semana === elegida) ?? planillas.find((x: Fila) => x.estado !== 'PAGADA') ?? planillas[0]
  const propone = puede('pagos.proponer')
  const aprueba = puede('pagos.aprobar')
  const crear = propone && !planillas.some((x: Fila) => x.semana === semana || x.estado !== 'PAGADA') && (
    <Btn tipo="p" g="armar-planilla" onClick={async () => { await api.post('/planillas-pago'); setElegida(''); toast('Planilla armada con lo que vence en 10 días') }}>Armar la semana {semana.slice(-2)}</Btn>
  )
  if (!p) return <Card titulo="Pagos de la semana"><Nota>Todavía no hay una planilla de pagos.</Nota>{crear && <div style={{ marginTop: 12 }}>{crear}</div>}</Card>
  const pagables = opciones((cuentas.d ?? []).filter((c) => c.moneda === 'PEN'), (c) => `${c.nombre} · ${soles(c.saldo)}`)
  const etapa = ETAPAS.indexOf(p.estado)
  const revisa = aprueba && etapa === 1
  const valor = (x: Fila) => (revisa ? Number(ajustes[x.id] ?? x.propuesto) : (x.aprobado ?? x.propuesto))
  const total = p.pagos.reduce((s: number, x: Fila) => s + valor(x), 0)
  const cuentaDe = (x: Fila) => (
    <select className="inp" style={{ height: 34, minWidth: 150 }} aria-label={`Cuenta para ${x.beneficiario}`} value={x.cuenta_id ?? ''} onChange={(e) => api.patch(`/pagos/${x.id}`, { cuenta_id: Number(e.target.value) }).catch((err) => toast(err.message, true))}>
      <option value="" disabled>Elige cuenta</option>
      {pagables.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
    </select>
  )
  const agregar = () =>
    form({
      titulo: 'Agregar pago', inicial: { prioridad: 4, categoria: 'PROVEEDOR' },
      campos: [
        { n: 'beneficiario', l: 'A quién', todo: true },
        { n: 'categoria', l: 'Tipo', t: 'sel', ops: [['SUNAT', 'SUNAT'], ['PLANILLA', 'Planilla'], ['PRESTAMO', 'Préstamo'], ['PROVEEDOR', 'Proveedor'], ['LABORATORIO', 'Laboratorio'], ['FLETE', 'Flete']] },
        { n: 'prioridad', l: 'Prioridad', t: 'sel', ops: Object.entries(PRIORIDAD).map(([k, t]) => [Number(k), `${k}. ${t}`]) },
        { n: 'propuesto', l: 'Monto', t: 'num' },
        { n: 'cuenta_id', l: 'Cuenta', t: 'sel', ops: pagables, op: true },
      ],
      ok: 'Pago agregado', enviar: (v) => api.post(`/planillas-pago/${p.id}/pagos`, v),
    })
  const ejecutar = (x: Fila) =>
    form({
      titulo: `Registrar pago a ${x.beneficiario}`, desc: `${soles(x.aprobado)} desde ${x.cuenta}. Primero haz la transferencia en el banco.`,
      campos: [{ n: 'operacion', l: 'N.º de operación', todo: true }], accion: 'Registrar', ok: 'Pago registrado', enviar: (v) => api.post(`/pagos/${x.id}/ejecutar`, v),
    })
  const ver = (x: Fila) =>
    detalle(x.beneficiario, (
      <>
        <div>
          <Dato l="Propuesto">{soles(x.propuesto)}</Dato>
          <Dato l="Aprobado">{soles(x.aprobado)}</Dato>
          <Dato l="Cuenta">{x.cuenta}</Dato>
          <Dato l="N.º de operación">{x.operacion}</Dato>
          <Dato l="Pagado">{momento(x.pagado_en)}</Dato>
        </div>
        {puede('cobranzas.ver') && <><h3>Voucher</h3><Adjuntos entidad="pago" id={x.id} tipo="VOUCHER" editar={puede('pagos.ejecutar')} /></>}
      </>
    ))
  return (
    <>
      <div className="fila">
        <select className="inp" aria-label="Semana" value={p.semana} onChange={(e) => setElegida(e.target.value)} style={{ width: 210 }}>
          {planillas.map((x: Fila) => <option key={x.id} value={x.semana}>Semana {x.semana.slice(-2)} de {x.semana.slice(0, 4)}</option>)}
        </select>
        <Estado e={p.estado} />
        <span className="fin">{crear}</span>
      </div>
      <Pasos pasos={['Armar', 'Aprobar', 'Pagar', 'Auditar']} actual={etapa === 3 && p.pagos.every((x: Fila) => x.auditado || !x.pagado_en) ? 4 : etapa} />
      <div className="grid g4 kpis">
        <Kpi l="Total de la planilla" v={soles(total)} d={`${p.pagos.length} pagos`} />
        {caja !== null && <Kpi l="Caja en soles" v={soles(caja)} d="Sin la cuenta de detracciones" />}
        {caja !== null && etapa < 2 && <Kpi l="Quedaría" v={<span className={caja < total ? 'dn' : ''}>{soles(caja - total)}</span>} d={caja < total ? 'No alcanza: posterga pagos' : 'Alcanza'} />}
      </div>
      <Card titulo="Pagos de la semana" cuerpo={false} accion={propone && etapa === 0 && <Btn chico onClick={agregar}>Agregar pago</Btn>}>
        <Tabla
          filas={p.pagos}
          cols={[
            { t: 'Beneficiario', v: (x) => <>{x.beneficiario}<span className="sub">{x.prioridad}. {PRIORIDAD[x.prioridad]}</span></> },
            {
              t: 'Monto', n: true, v: (x) => revisa ? (
                x.obligacion_id || x.prestamo_id
                  ? <label className="fila" style={{ justifyContent: 'flex-end' }}>{soles(x.propuesto)}<input type="checkbox" aria-label={`Pagar ${x.beneficiario}`} checked={valor(x) > 0} onChange={(e) => setAjustes({ ...ajustes, [x.id]: e.target.checked ? String(x.propuesto) : '0' })} /></label>
                  : <input className="inp" style={{ height: 34, width: 120, textAlign: 'right' }} type="number" min={0} step="any" aria-label={`Monto para ${x.beneficiario}`} value={ajustes[x.id] ?? x.propuesto} onChange={(e) => setAjustes({ ...ajustes, [x.id]: e.target.value })} />
              ) : <>{soles(valor(x))}{x.aprobado !== null && x.aprobado !== x.propuesto && <span className="sub">Pedido {soles(x.propuesto)}</span>}</>,
            },
            { t: 'Cuenta', v: (x) => (propone && etapa < 3 && !x.pagado_en ? cuentaDe(x) : (x.cuenta ?? '—')) },
            {
              t: '', v: (x) => (
                <span className="fila">
                  {x.pagado_en && <Tag c="ok">Op. {x.operacion}</Tag>}
                  {etapa >= 2 && x.aprobado === 0 && <Tag>Postergado</Tag>}
                  {propone && etapa === 0 && <Btn chico onClick={() => form({ titulo: 'Cambiar monto', inicial: x, campos: [{ n: 'propuesto', l: 'Monto', t: 'num', todo: true }], ok: 'Monto actualizado', enviar: (v) => api.patch(`/pagos/${x.id}`, v) })}>Monto</Btn>}
                  {propone && etapa === 0 && <Btn chico onClick={async () => { if (await confirmar('Quitar pago', `${x.beneficiario} saldrá de esta semana.`, 'Quitar')) await api.borrar(`/pagos/${x.id}`) }}>Quitar</Btn>}
                  {puede('pagos.ejecutar') && etapa === 2 && x.aprobado > 0 && !x.pagado_en && <Btn chico tipo="p" onClick={() => ejecutar(x)}>Registrar pago</Btn>}
                  {x.pagado_en && <Btn chico onClick={() => ver(x)}>Voucher</Btn>}
                  {aprueba && x.pagado_en && (x.auditado ? <Tag c="ok">Auditado</Tag> : <Btn chico tipo="g" onClick={() => api.post(`/pagos/${x.id}/auditar`)}>Auditar</Btn>)}
                </span>
              ),
            },
          ]}
        />
      </Card>
      <div className="pasos">
        {propone && etapa === 0 && <Btn tipo="p" onClick={async () => { await api.post(`/planillas-pago/${p.id}/proponer`); toast('Enviada a Gerencia') }}>Enviar a Gerencia</Btn>}
        {revisa && (
          <Btn tipo="p" onClick={async () => {
            const montos = Object.fromEntries(p.pagos.map((x: Fila) => [x.id, valor(x)]))
            if (!(await confirmar('Aprobar planilla', `Se aprueban ${soles(total)}. Lo que quede en cero se posterga.`, 'Aprobar'))) return
            await api.post(`/planillas-pago/${p.id}/aprobar`, { montos })
            setAjustes({})
            toast('Planilla aprobada')
          }}>Aprobar {soles(total)}</Btn>
        )}
      </div>
      {etapa === 1 && !aprueba && <Nota>Gerencia está revisando la planilla.</Nota>}
    </>
  )
}

function PorPagar() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/cuentas-pagar')
  const proveedores = useDatos<Fila[]>('/proveedores')
  const planillas = useDatos('/planillas-pago')
  const borrador = planillas.d?.planillas.find((x: Fila) => x.estado === 'BORRADOR')
  const incluidas = new Set(borrador?.pagos.map((x: Fila) => x.cuenta_pagar_id))
  const nueva = () =>
    form({
      titulo: 'Registrar cuenta por pagar', desc: 'Para servicios sin orden de compra: laboratorio, fletes y otros.', inicial: { fecha: hoy(), vence: sumarDias(hoy(), 15), categoria: 'LABORATORIO' },
      campos: [
        { n: 'proveedor_id', l: 'Proveedor', t: 'sel', ops: opciones(proveedores.d), todo: true },
        { n: 'documento', l: 'Documento' },
        { n: 'categoria', l: 'Tipo', t: 'sel', ops: [['LABORATORIO', 'Laboratorio'], ['FLETE', 'Flete'], ['PROVEEDOR', 'Otro servicio']] },
        { n: 'fecha', l: 'Fecha', t: 'fecha' },
        { n: 'vence', l: 'Vence', t: 'fecha' },
        { n: 'monto', l: 'Total', t: 'num' },
      ],
      ok: 'Cuenta registrada', enviar: (v) => api.post('/cuentas-pagar', v),
    })
  return (
    <Card titulo="Cuentas por pagar" cuerpo={false} accion={puede('pagos.proponer') && <Btn chico tipo="p" onClick={nueva}>Registrar</Btn>}>
      <Espera q={q} />
      {q.d && (
        <Tabla
          filas={q.d}
          vacio="No hay cuentas por pagar."
          cols={[
            { t: 'Proveedor', v: (c) => <>{c.proveedor}<span className="sub">{c.documento}</span></> },
            { t: 'Vence', v: (c) => <>{fecha(c.vence)} <Tag c={c.dias < 0 ? 'er' : c.dias <= 7 ? 'wa' : 'n'}>{enDias(c.dias)}</Tag></> },
            { t: 'Saldo', v: (c) => soles(c.saldo), n: true },
            {
              t: '', v: (c) => puede('pagos.proponer') && borrador && (incluidas.has(c.id) ? <Tag c="ok">En la planilla</Tag> : (
                <Btn chico onClick={() => api.post(`/planillas-pago/${borrador.id}/pagos`, { prioridad: 4, beneficiario: `${c.proveedor} · ${c.documento}`, propuesto: c.saldo, categoria: c.categoria, cuenta_pagar_id: c.id })}>Pasar a la planilla</Btn>
              )),
            },
          ]}
        />
      )}
    </Card>
  )
}
