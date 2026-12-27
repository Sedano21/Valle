import { Copy } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, useDatos, verPdf, type Fila } from '../api'
import { fecha, pct, soles } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Dato, Espera, lista, Nota, opciones, Pagina, Tabla, Tag, useUi } from '../ui'

const DESGLOSE: Record<string, string> = {
  materia_prima: 'Materia prima', envase: 'Envase', mano_obra: 'Mano de obra', energia: 'Energía', gas: 'Gas', recuperable: 'Recuperables', compra: 'Última compra',
}

function Calculadora() {
  const { toast, copiar } = useUi()
  const productos = useDatos<Fila[]>('/productos?categoria=PT')
  const clientes = useDatos<Fila[]>('/clientes')
  const costeo = useDatos('/costeo')
  const [v, setV] = useState<Fila>({ producto_id: '', cliente_id: '', origen: 'NACIONAL', costo_kg: '', costo_fijo_kg: '', margen_pct: 25, recargo_credito_pct: 4, flete_kg: 0, vigencia_dias: 1 })
  const [r, setR] = useState<Fila | null>(null)
  const [error, setError] = useState('')
  const fijo = costeo.d?.parametros.costo_fijo_kg
  const cuerpo = { ...v, cliente_id: v.cliente_id || null, costo_kg: v.costo_kg || null, costo_fijo_kg: v.costo_fijo_kg === '' ? (fijo ?? 0) : v.costo_fijo_kg, recargo_credito_pct: v.recargo_credito_pct || 0, flete_kg: v.flete_kg || 0 }
  const clave = JSON.stringify(cuerpo)
  useEffect(() => {
    if (!v.producto_id || v.margen_pct === '') return
    let vigente = true
    const t = setTimeout(() => {
      api.calcular('/cotizaciones/calcular', JSON.parse(clave)).then(
        (x) => { if (vigente) { setR(x); setError('') } },
        (e) => { if (vigente) { setR(null); setError(e.message) } },
      )
    }, 250)
    return () => { vigente = false; clearTimeout(t) }
  }, [clave])
  const campo = (n: string, l: string, extra: Fila = {}) => (
    <div className="fld">
      <label htmlFor={n}>{l}</label>
      <input id={n} className="inp" type="number" step="any" min={0} value={v[n]} onChange={(e) => setV({ ...v, [n]: e.target.value })} {...extra} />
    </div>
  )
  const elegir = (n: string, l: string, ops: [string | number, string][], vacio?: string) => (
    <div className="fld">
      <label htmlFor={n}>{l}</label>
      <select id={n} className="inp" value={v[n]} onChange={(e) => setV({ ...v, [n]: e.target.value })}>
        {vacio && <option value="">{vacio}</option>}
        {ops.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
      </select>
    </div>
  )
  return (
    <div className="grid g2">
      <Card titulo="Calcular precio" sub="El costo viene del costeo de planta">
        <div className="campos">
          {elegir('producto_id', 'Producto', opciones(productos.d), 'Elige…')}
          {elegir('cliente_id', 'Cliente', opciones(clientes.d), 'Precio general')}
          {campo('costo_fijo_kg', 'Costo fijo por kg', { placeholder: fijo })}
          {campo('margen_pct', 'Margen %')}
          {campo('recargo_credito_pct', 'Recargo por crédito %')}
          {campo('flete_kg', 'Flete por kg')}
          {campo('costo_kg', 'Otro costo por kg', { placeholder: 'El de planta' })}
          {campo('vigencia_dias', 'Días de vigencia', { min: 1 })}
          {elegir('origen', 'Origen', lista('NACIONAL IMPORTADO'))}
        </div>
        {error && <div style={{ marginTop: 14 }}><Nota c="er">{error}</Nota></div>}
      </Card>
      <Card titulo="Precio de hoy">
        {r ? (
          <div className="sep" style={{ gap: 12 }}>
            <div className="grid g2 kpis">
              <div className="tile"><span>Contado con IGV</span><b style={{ fontSize: 24 }}>{soles(r.contado_con_igv)}</b></div>
              <div className="tile"><span>Crédito con IGV</span><b style={{ fontSize: 24 }}>{soles(r.credito_con_igv)}</b></div>
            </div>
            <div>
              {Object.entries(r.costo.desglose as Record<string, number>).filter(([, x]) => x).map(([k, x]) => <Dato key={k} l={`${DESGLOSE[k] ?? k} por kg`}>{soles(x)}</Dato>)}
              <Dato l="Costo de planta por kg">{soles(r.costo_kg)}</Dato>
            </div>
            {!r.costo.completo && <Nota c="wa">Al costeo le falta: {r.costo.faltan.join(', ')}.</Nota>}
            <pre className="pre">{r.mensaje}</pre>
            <div className="pasos">
              <Btn icono={Copy} onClick={() => copiar(r.mensaje)}>Copiar para WhatsApp</Btn>
              <Btn tipo="p" onClick={async () => { const x = await api.post('/cotizaciones', cuerpo); toast(`Cotización ${x.codigo} aprobada`) }}>Aprobar precio</Btn>
            </div>
          </div>
        ) : (
          <div className="empty">Elige un producto para ver el precio.</div>
        )}
      </Card>
    </div>
  )
}

export default function Cotizador() {
  const { puede } = useSesion()
  const q = useDatos<Fila[]>('/cotizaciones')
  const crea = puede('cotizador.crear')
  return (
    <Pagina titulo="Cotizador" texto={crea ? 'Precio al contado y al crédito a partir del costo real de planta.' : 'Precios aprobados por Gerencia.'}>
      {crea && <Calculadora />}
      <Card titulo="Precios aprobados" cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={q.d}
            onFila={(c) => verPdf(`/cotizaciones/${c.id}/pdf`)}
            cols={[
              { t: 'Producto', v: (c) => <>{c.producto}<span className="sub">{c.codigo} · {c.cliente ?? 'Precio general'}</span></> },
              { t: 'Contado sin IGV', v: (c) => soles(c.precio_contado), n: true },
              { t: 'Crédito sin IGV', v: (c) => soles(c.precio_credito), n: true },
              ...(crea ? [{ t: 'Margen', v: (c: Fila) => pct(c.margen_pct), n: true }] : []),
              { t: 'Vence', v: (c) => fecha(c.vence) },
              { t: 'Estado', v: (c) => (c.vigente ? <Tag c="ok">Vigente</Tag> : <Tag>Vencida</Tag>) },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}
