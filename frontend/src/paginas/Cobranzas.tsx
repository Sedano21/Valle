import { Landmark, Plus } from 'lucide-react'
import { useState } from 'react'
import { api, useDatos, type Fila } from '../api'
import { fecha, hoy, soles } from '../formato'
import { useSesion } from '../sesion'
import { Barra, Btn, Card, Dato, Espera, Estado, Filtro, Kpi, Nota, opciones, Pagina, ResultadoImportacion, Subir, Tabla, Tabs, Tag, useTab, useUi } from '../ui'

const dinero = (v: number, moneda = 'PEN') => (moneda === 'USD' ? soles(v).replace('S/', 'US$') : soles(v))
const PESTANAS = ['Por cobrar', 'Bancos', 'Detracciones', 'Préstamos', 'Caja chica']

export default function Cobranzas() {
  const [tab, setTab] = useTab(PESTANAS)
  return (
    <Pagina titulo="Cobranzas y bancos" texto="Cada abono se identifica y se aplica a su factura.">
      <Tabs ops={PESTANAS} v={tab} onV={setTab} />
      {tab === 'Por cobrar' && <PorCobrar />}
      {tab === 'Bancos' && <Bancos />}
      {tab === 'Detracciones' && <Detracciones />}
      {tab === 'Préstamos' && <Prestamos />}
      {tab === 'Caja chica' && <Caja />}
    </Pagina>
  )
}

function PorCobrar() {
  const { detalle } = useUi()
  const [ver, setVer] = useState('todos')
  const q = useDatos('/cuentas-cobrar')
  if (!q.d) return <Espera q={q} />
  const { tramos: t, total, documentos } = q.d
  const tramos: [string, number, string][] = [
    ['Por vencer', t.por_vencer, 'var(--ok)'], ['1 a 30 días', t.d1_30, 'var(--sun)'], ['31 a 60 días', t.d31_60, 'var(--wa)'], ['61 a 90 días', t.d61_90, 'var(--er)'], ['Más de 90 días', t.d90, 'var(--er)'],
  ]
  const filas = documentos.filter((d: Fila) => ver === 'todos' || (ver === 'vencidos' ? d.atraso > 0 : d.gestor === 'GERENCIA'))
  return (
    <>
      <div className="grid g4 kpis">
        <Kpi l="Por cobrar" v={soles(total)} />
        <Kpi l="Vencido" v={soles(total - t.por_vencer)} d={`${documentos.filter((d: Fila) => d.atraso > 0).length} documentos`} />
      </div>
      <Card titulo="Antigüedad de la deuda">
        {tramos.map(([l, v, c]) => <div className="mbar" key={l}><span>{l}</span><b>{soles(v)}</b><Barra p={total ? (v / total) * 100 : 0} c={c} /></div>)}
      </Card>
      <Filtro v={ver} onV={setVer} ops={[['todos', 'Todas'], ['vencidos', 'Vencidas'], ['gerencia', 'Las cobra Gerencia']]} />
      <Card titulo="Cuentas por cobrar" cuerpo={false}>
        <Tabla
          filas={filas}
          vacio="No hay cuentas por cobrar."
          cols={[
            { t: 'Cliente', v: (d) => <>{d.cliente}<span className="sub">{d.codigo}</span></> },
            { t: 'Vence', v: (d) => (d.en_portal ? 'Falta aprobar en el portal' : fecha(d.vence)) },
            { t: 'Total', v: (d) => soles(d.total), n: true },
            { t: 'Saldo', v: (d) => <>{soles(d.saldo)}{d.parcial && <span className="sub">Pago parcial</span>}</>, n: true },
            { t: 'Atraso', v: (d) => <Tag c={d.atraso > 30 ? 'er' : d.atraso ? 'wa' : 'ok'}>{d.atraso ? `${d.atraso} días` : 'Al día'}</Tag> },
            { t: '', v: (d) => d.atraso > 0 && <Btn chico onClick={() => detalle(`Recordar a ${d.cliente}`, <Recordatorio id={d.cliente_id} />)}>Recordar</Btn> },
          ]}
        />
      </Card>
    </>
  )
}

function Recordatorio({ id }: { id: number }) {
  const { copiar } = useUi()
  const q = useDatos(`/recordatorio/${id}`)
  if (!q.d) return <Espera q={q} />
  const { mensaje, telefono, correo } = q.d
  const numero = telefono && (telefono.length === 9 ? `51${telefono}` : telefono)
  return (
    <>
      <p className="pre">{mensaje}</p>
      <div className="pasos">
        <Btn tipo="p" onClick={() => copiar(mensaje)}>Copiar mensaje</Btn>
        {numero && <a className="btn" href={`https://wa.me/${numero}?text=${encodeURIComponent(mensaje)}`} target="_blank" rel="noreferrer">Abrir WhatsApp</a>}
        {correo && <a className="btn" href={`mailto:${correo}?subject=${encodeURIComponent('Comprobantes pendientes')}&body=${encodeURIComponent(mensaje)}`}>Escribir correo</a>}
      </div>
      <p className="chico">Revisa el texto antes de enviarlo. El sistema no lo manda por su cuenta.</p>
    </>
  )
}

function Bancos() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const [cuenta, setCuenta] = useState('')
  const [pend, setPend] = useState(true)
  const cuentas = useDatos<Fila[]>('/cuentas')
  const movs = useDatos<Fila[]>(`/movimientos?por_aplicar=${pend}${cuenta && `&cuenta_id=${cuenta}`}`)
  const edita = puede('cobranzas.editar')
  const nuevaCuenta = () =>
    form({
      titulo: 'Agregar cuenta', inicial: { moneda: 'PEN', saldo_inicial: 0 },
      campos: [
        { n: 'nombre', l: 'Nombre', todo: true, ayuda: 'Por ejemplo: Banco A soles' },
        { n: 'moneda', l: 'Moneda', t: 'sel', ops: [['PEN', 'Soles'], ['USD', 'Dólares']] },
        { n: 'saldo_inicial', l: 'Saldo inicial', t: 'num', min: -1e12 },
        { n: 'es_detraccion', l: 'Es la cuenta de detracciones', t: 'check', todo: true },
      ],
      ok: 'Cuenta agregada', enviar: (v) => api.post('/cuentas', v),
    })
  const nuevo = () =>
    form({
      titulo: 'Registrar movimiento', inicial: { fecha: hoy(), cuenta_id: cuenta, signo: '1' },
      campos: [
        { n: 'cuenta_id', l: 'Cuenta', t: 'sel', ops: opciones(cuentas.d) },
        { n: 'signo', l: 'Tipo', t: 'sel', ops: [['1', 'Abono'], ['-1', 'Cargo']] },
        { n: 'fecha', l: 'Fecha', t: 'fecha' },
        { n: 'monto', l: 'Monto', t: 'num' },
        { n: 'operacion', l: 'N.º de operación', op: true },
        { n: 'descripcion', l: 'Descripción' },
      ],
      ok: 'Movimiento registrado', enviar: ({ signo, ...v }) => api.post('/movimientos', { ...v, monto: Number(signo) * v.monto }),
    })
  const elegida = cuentas.d?.find((c) => String(c.id) === cuenta)
  return (
    <>
      <Espera q={cuentas} />
      <div className="grid g4 kpis" data-g="cuentas">
        {cuentas.d?.map((c) => (
          <button key={c.id} className="card kpi" aria-pressed={cuenta === String(c.id)} style={cuenta === String(c.id) ? { outline: '2px solid var(--taupe)' } : undefined} onClick={() => setCuenta(cuenta === String(c.id) ? '' : String(c.id))}>
            <span className="l">{c.nombre}</span>
            <span className="v">{dinero(c.saldo, c.moneda)}</span>
            {c.es_detraccion && <span className="d">Solo para impuestos</span>}
          </button>
        ))}
      </div>
      <div className="fila">
        <Filtro v={pend ? 'p' : 't'} onV={(x) => setPend(x === 'p')} ops={[['p', 'Abonos por identificar'], ['t', 'Todos los movimientos']]} />
        {edita && (
          <span className="fila fin">
            {elegida
              ? <Subir texto={`Importar a ${elegida.nombre}`} ruta={`/movimientos/importar/${elegida.id}`} acepta=".xlsx,.csv" alListo={(r) => detalle('Importación', <ResultadoImportacion r={r} />)} />
              : <span className="chico">Elige una cuenta para importar su Excel</span>}
            <Btn chico icono={Plus} onClick={nuevo}>Movimiento</Btn>
            <Btn chico icono={Landmark} onClick={nuevaCuenta}>Cuenta</Btn>
          </span>
        )}
      </div>
      <Card titulo="Movimientos" cuerpo={false}>
        <Espera q={movs} />
        {movs.d && (
          <Tabla
            filas={movs.d}
            vacio={pend ? 'Todos los abonos están identificados.' : undefined}
            cols={[
              { t: 'Fecha', v: (m) => fecha(m.fecha) },
              { t: 'Movimiento', v: (m) => <>{m.descripcion}<span className="sub">{m.cuenta} · {m.operacion ?? 'sin operación'}{m.cliente && ` · ${m.cliente}`}</span></> },
              { t: 'Monto', v: (m) => <b className={m.monto < 0 ? 'dn' : 'up'}>{dinero(m.monto, m.moneda)}</b>, n: true },
              { t: 'Por aplicar', v: (m) => (m.por_aplicar ? dinero(m.por_aplicar, m.moneda) : '—'), n: true },
              { t: '', v: (m) => edita && m.por_aplicar > 0 && <Btn chico tipo="p" onClick={() => detalle('Aplicar abono', <Conciliar m={m} />)}>Aplicar</Btn> },
            ]}
          />
        )}
      </Card>
    </>
  )
}

/** Reparte el abono: propone cubrir primero lo más antiguo y deja corregir cada monto. */
function Conciliar({ m }: { m: Fila }) {
  const { toast, cerrar } = useUi()
  const q = useDatos('/cuentas-cobrar')
  const [cliente, setCliente] = useState(m.cliente_id ? String(m.cliente_id) : '')
  const [montos, setMontos] = useState<Record<number, string>>({})
  if (!q.d) return <Espera q={q} />
  const docs: Fila[] = q.d.documentos
  const clientes = [...new Map(docs.map((d) => [String(d.cliente_id), d.cliente as string]))]
  const suyos = docs.filter((d) => String(d.cliente_id) === cliente)
  const repartir = (lista: Fila[]) => {
    let queda = m.por_aplicar
    const r: Record<number, string> = {}
    for (const d of lista) {
      const x = Math.min(queda, d.saldo)
      if (x > 0) r[d.id] = x.toFixed(2)
      queda = Math.round((queda - x) * 100) / 100
    }
    setMontos(r)
  }
  const elegir = (id: string) => {
    setCliente(id)
    repartir(docs.filter((d) => String(d.cliente_id) === id))
  }
  const suma = Object.values(montos).reduce((s, x) => s + Number(x || 0), 0)
  const resto = Math.round((m.por_aplicar - suma) * 100) / 100
  const guardar = async () => {
    const aplicaciones = Object.entries(montos).filter(([, x]) => Number(x) > 0).map(([k, x]) => ({ comprobante_id: Number(k), monto: Number(x) }))
    await api.post(`/movimientos/${m.id}/conciliar`, { cliente_id: Number(cliente), aplicaciones })
    toast(resto > 0 ? `Aplicado. Quedan ${soles(resto)} a favor` : 'Abono aplicado')
    cerrar()
  }
  return (
    <>
      <div>
        <Dato l="Abono">{fecha(m.fecha)} · {m.descripcion}</Dato>
        <Dato l="Por aplicar">{soles(m.por_aplicar)}</Dato>
      </div>
      <div className="fld">
        <label htmlFor="quien">Cliente que depositó</label>
        <select id="quien" className="inp" value={cliente} disabled={!!m.cliente_id} onChange={(e) => elegir(e.target.value)}>
          <option value="">Elige…</option>
          {clientes.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
        </select>
      </div>
      {m.cliente_id && !Object.keys(montos).length && suyos.length > 0 && <div><Btn chico onClick={() => repartir(suyos)}>Repartir desde lo más antiguo</Btn></div>}
      {suyos.map((d) => (
        <div className="fila" key={d.id}>
          <div style={{ flex: 1 }}><b>{d.codigo}</b><span className="chico"> · vence {fecha(d.vence)} · debe {soles(d.saldo)}</span></div>
          <input className="inp" style={{ width: 130 }} type="number" step="any" min={0} max={d.saldo} aria-label={`Monto para ${d.codigo}`} value={montos[d.id] ?? ''} onChange={(e) => setMontos({ ...montos, [d.id]: e.target.value })} />
        </div>
      ))}
      {cliente && !suyos.length && <Nota>Este cliente no tiene comprobantes pendientes. El abono queda a su favor.</Nota>}
      {cliente && <Nota c={resto < 0 ? 'er' : 'ok'}>{resto < 0 ? `Te pasaste por ${soles(-resto)}.` : resto > 0 ? `Quedarán ${soles(resto)} a favor del cliente.` : 'El abono queda aplicado por completo.'}</Nota>}
      <div><Btn tipo="p" desactivado={!cliente || resto < 0} onClick={guardar}>Aplicar</Btn></div>
    </>
  )
}

function Detracciones() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/detracciones')
  const cobrar = useDatos('/cuentas-cobrar')
  const edita = puede('cobranzas.editar')
  const facturas = (cobrar.d?.documentos ?? []).filter((d: Fila) => ['FACTURA', 'BOLETA'].includes(d.tipo))
  const nueva = () =>
    form({
      titulo: 'Registrar detracción o retención', desc: 'El saldo de la factura baja recién cuando registras la constancia.', inicial: { tipo: 'DETRACCION' },
      campos: [
        { n: 'comprobante_id', l: 'Factura', t: 'sel', todo: true, ops: opciones(facturas, (d) => `${d.codigo} · ${d.cliente} · saldo ${soles(d.saldo)}`) },
        { n: 'tipo', l: 'Tipo', t: 'sel', ops: [['DETRACCION', 'Detracción'], ['RETENCION', 'Retención']] },
        { n: 'monto', l: 'Monto', t: 'num' },
      ],
      ok: 'Registrado', enviar: (v) => api.post('/detracciones', v),
    })
  const regularizar = (d: Fila) =>
    form({
      titulo: `Regularizar ${d.comprobante}`, desc: d.tipo === 'DETRACCION' ? 'Entra a la cuenta de detracciones del Banco de la Nación.' : 'Queda como crédito tributario.', inicial: { fecha: hoy() },
      campos: [{ n: 'constancia', l: 'N.º de constancia' }, { n: 'fecha', l: 'Fecha', t: 'fecha' }],
      ok: 'Regularizada', enviar: (v) => api.post(`/detracciones/${d.id}/regularizar`, v),
    })
  return (
    <Card titulo="Detracciones y retenciones" cuerpo={false} accion={edita && <Btn chico tipo="p" onClick={nueva}>Registrar</Btn>}>
      <Espera q={q} />
      {q.d && (
        <Tabla
          filas={q.d}
          cols={[
            { t: 'Factura', v: (d) => <>{d.comprobante}<span className="sub">{d.cliente}</span></> },
            { t: 'Tipo', v: (d) => (d.tipo === 'DETRACCION' ? 'Detracción' : 'Retención') },
            { t: 'Monto', v: (d) => soles(d.monto), n: true },
            { t: 'Constancia', v: (d) => (d.constancia ? <>{d.constancia}<span className="sub">{fecha(d.fecha)}</span></> : '—') },
            { t: 'Estado', v: (d) => <Estado e={d.estado} /> },
            { t: '', v: (d) => edita && d.estado === 'PENDIENTE' && <Btn chico onClick={() => regularizar(d)}>Regularizar</Btn> },
          ]}
        />
      )}
    </Card>
  )
}

function Prestamos() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/prestamos')
  const nuevo = () =>
    form({
      titulo: 'Registrar préstamo', inicial: { cuotas_pagadas: 0 },
      campos: [
        { n: 'entidad', l: 'Entidad', todo: true },
        { n: 'cuota', l: 'Cuota mensual', t: 'num' },
        { n: 'proximo_vencimiento', l: 'Próximo vencimiento', t: 'fecha' },
        { n: 'cuotas_total', l: 'Cuotas en total', t: 'num' },
        { n: 'cuotas_pagadas', l: 'Cuotas ya pagadas', t: 'num' },
      ],
      ok: 'Préstamo registrado', enviar: (v) => api.post('/prestamos', v),
    })
  return (
    <Card titulo="Préstamos" sub="Sus cuotas entran solas a la planilla de pagos" cuerpo={false} accion={puede('cobranzas.editar') && <Btn chico tipo="p" onClick={nuevo}>Registrar préstamo</Btn>}>
      <Espera q={q} />
      {q.d && (
        <Tabla
          filas={q.d}
          cols={[
            { t: 'Entidad', v: (p) => p.entidad },
            { t: 'Cuota', v: (p) => soles(p.cuota), n: true },
            { t: 'Avance', v: (p) => <div style={{ minWidth: 110 }}>{p.cuotas_pagadas} de {p.cuotas_total}<Barra p={(p.cuotas_pagadas / p.cuotas_total) * 100} /></div> },
            { t: 'Pendiente', v: (p) => soles(p.pendiente), n: true },
            { t: 'Próxima cuota', v: (p) => (p.faltan ? fecha(p.proximo_vencimiento) : 'Terminado') },
          ]}
        />
      )}
    </Card>
  )
}

const CAJA: Record<string, string> = { FLETE_INTERNO: 'Flete interno', OTROS: 'Otros gastos', REPOSICION: 'Reposición' }
function Caja() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos('/caja-chica')
  const nuevo = () =>
    form({
      titulo: 'Movimiento de caja chica', inicial: { fecha: hoy(), categoria: 'OTROS' },
      campos: [
        { n: 'categoria', l: 'Tipo', t: 'sel', ops: Object.entries(CAJA) },
        { n: 'fecha', l: 'Fecha', t: 'fecha' },
        { n: 'monto', l: 'Monto', t: 'num' },
        { n: 'concepto', l: 'Concepto' },
      ],
      ok: 'Movimiento registrado', enviar: (v) => api.post('/caja-chica', v),
    })
  if (!q.d) return <Espera q={q} />
  const inicioMes = hoy().slice(0, 7)
  const gasto = (c: string) => -q.d!.movimientos.filter((m: Fila) => m.categoria === c && m.fecha.startsWith(inicioMes)).reduce((s: number, m: Fila) => s + m.monto, 0) || 0
  return (
    <>
      <div className="grid g4 kpis">
        <Kpi l="Saldo en caja" v={soles(q.d.saldo)} />
        <Kpi l="Fletes internos del mes" v={soles(gasto('FLETE_INTERNO'))} />
        <Kpi l="Otros gastos del mes" v={soles(gasto('OTROS'))} />
      </div>
      <Card titulo="Caja chica" cuerpo={false} accion={puede('cobranzas.editar') && <Btn chico tipo="p" onClick={nuevo}>Registrar</Btn>}>
        <Tabla
          filas={q.d.movimientos}
          cols={[
            { t: 'Concepto', v: (m) => <>{m.concepto}<span className="sub">{CAJA[m.categoria]}</span></> },
            { t: 'Fecha', v: (m) => fecha(m.fecha) },
            { t: 'Monto', v: (m) => <b className={m.monto < 0 ? 'dn' : 'up'}>{soles(m.monto)}</b>, n: true },
          ]}
        />
      </Card>
    </>
  )
}
