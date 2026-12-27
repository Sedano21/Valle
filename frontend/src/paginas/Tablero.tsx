import { FileText } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useDatos, verPdf, type Fila } from '../api'
import { nombreMes, num, pct, soles } from '../formato'
import { Barra, Btn, Card, Espera, Kpi, Nota, Pagina, Tabla, Vacio } from '../ui'

export default function Tablero() {
  const ir = useNavigate()
  const q = useDatos('/tablero')
  const [tabla, setTabla] = useState(false)
  const t = q.d
  if (!t) return <Pagina titulo="Tablero gerencial"><Espera q={q} /></Pagina>
  const m = t.serie.at(-1)
  const previo = t.serie.at(-2)
  const cambio = previo?.facturado ? ((m.facturado - previo.facturado) / previo.facturado) * 100 : null
  const configurar = <button className="enlace" onClick={() => ir('/ajustes')}>Configurar</button>
  const avance = (l: string, objetivo: number | null, falta: React.ReactNode) => objetivo ? (
    <div className="mbar">
      <span>{l}</span><b>{soles(objetivo)}</b>
      <Barra p={(m.facturado / objetivo) * 100} c={m.facturado >= objetivo ? 'var(--ok)' : 'var(--sun)'} />
      <span className="chico" style={{ gridColumn: '1/-1' }}>{m.facturado >= objetivo ? 'Alcanzado' : `Faltan ${soles(objetivo - m.facturado)}`}</span>
    </div>
  ) : <div className="mbar"><span>{l}</span>{falta}</div>
  return (
    <Pagina titulo="Tablero gerencial" texto="Ventas sin IGV, según los comprobantes emitidos." acciones={<Btn tipo="p" icono={FileText} g="exportar" onClick={() => verPdf('/tablero/pdf')}>Exportar PDF</Btn>}>
      <div className="grid g4 kpis">
        <Kpi l="Facturado este mes" v={soles(m.facturado)} d={cambio === null ? 'Sin mes anterior para comparar' : `${cambio >= 0 ? '+' : ''}${num(Math.round(cambio))} % contra el mes pasado`} />
        <Kpi l="Cobrado este mes" v={soles(m.cobrado)} />
        <Kpi l="Margen bruto" v={pct(m.margen_pct)} />
        <Kpi l="Cuotas de préstamos" v={soles(t.cuota_mensual)} d="Al mes" />
      </div>
      <div className="grid g21">
        <Card titulo="Ventas y cobros" sub="Últimos seis meses" accion={<Btn chico onClick={() => setTabla(!tabla)}>{tabla ? 'Ver gráfico' : 'Ver tabla'}</Btn>}>
          {tabla ? (
            <Tabla
              filas={t.serie.map((s: Fila) => ({ ...s, id: s.mes }))}
              cols={[
                { t: 'Mes', v: (s) => nombreMes(s.mes) },
                { t: 'Facturado', v: (s) => soles(s.facturado), n: true },
                { t: 'Cobrado', v: (s) => soles(s.cobrado), n: true },
                { t: 'Margen', v: (s) => pct(s.margen_pct), n: true },
              ]}
            />
          ) : <Grafico serie={t.serie} />}
        </Card>
        <Card titulo="Punto de equilibrio">
          {avance('Punto de equilibrio', t.equilibrio, t.gastos_fijos ? <span className="chico">Falta margen del mes</span> : configurar)}
          {avance('Meta del mes', t.meta, configurar)}
          <Nota>El equilibrio usa los gastos fijos de Ajustes y el margen bruto del mes.</Nota>
        </Card>
      </div>
      <div className="grid g2">
        <Ranking titulo="Productos" filas={t.productos} />
        <Ranking titulo="Clientes" filas={t.clientes} />
      </div>
      <Card titulo="Préstamos" cuerpo={false}>
        <Tabla
          filas={t.prestamos}
          vacio="No hay préstamos vigentes."
          cols={[
            { t: 'Entidad', v: (p) => p.entidad },
            { t: 'Cuota', v: (p) => soles(p.cuota), n: true },
            { t: 'Faltan', v: (p) => `${p.faltan} cuotas`, n: true },
            { t: 'Pendiente', v: (p) => soles(p.pendiente), n: true },
            { t: 'Termina', v: (p) => nombreMes(p.termina) },
          ]}
        />
      </Card>
    </Pagina>
  )
}

function Ranking({ titulo, filas }: { titulo: string; filas: Fila[] }) {
  const maximo = Math.max(1, ...filas.map((f) => f.ventas))
  return (
    <Card titulo={titulo} sub="Ventas de seis meses y margen">
      {!filas.length && <Vacio>Sin ventas todavía.</Vacio>}
      {filas.slice(0, 8).map((f) => (
        <div className="mbar" key={f.nombre}>
          <span>{f.nombre}</span>
          <span><b>{soles(f.ventas)}</b> <span className={f.margen_pct !== null && f.margen_pct < 10 ? 'dn' : 'chico'}>· {pct(f.margen_pct)}</span></span>
          <Barra p={(f.ventas / maximo) * 100} c="var(--serie1)" />
        </div>
      ))}
    </Card>
  )
}

const SERIES = [['facturado', 'Facturado', 'var(--serie1)'], ['cobrado', 'Cobrado', 'var(--serie2)']] as const
const corto = (v: number) => (v >= 1000 ? `${num(Math.round(v / 100) / 10)} mil` : num(v))

function Grafico({ serie }: { serie: Fila[] }) {
  const [en, setEn] = useState<number | null>(null)
  const W = 640, H = 250, izq = 56, abajo = 26, arriba = 10
  const mayor = Math.max(1, ...serie.flatMap((s) => [s.facturado, s.cobrado]))
  const base = 10 ** Math.floor(Math.log10(mayor / 4))
  const paso = [1, 2, 2.5, 5, 10].map((x) => x * base).find((x) => x * 4 >= mayor)!
  const y = (v: number) => H - abajo - (Math.max(0, v) / (paso * 4)) * (H - abajo - arriba)
  const banda = (W - izq) / serie.length
  const ancho = Math.min(24, banda / 3.2)
  const columna = (x: number, v: number, c: string) => {
    const t = y(v), alto = H - abajo - t, r = Math.min(4, alto)
    return alto > 0 && <path d={`M${x} ${H - abajo}V${t + r}q0 ${-r} ${r} ${-r}h${ancho - 2 * r}q${r} 0 ${r} ${r}V${H - abajo}z`} fill={c} />
  }
  return (
    <>
      <div className="leyenda">{SERIES.map(([k, t, c]) => <span key={k}><i style={{ background: c }} />{t}</span>)}</div>
      <div className="grafico" onMouseLeave={() => setEn(null)}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Facturado y cobrado por mes. Usa Ver tabla para leer los valores.">
          {[0, 1, 2, 3, 4].map((n) => (
            <g key={n}>
              <line x1={izq} x2={W} y1={y(n * paso)} y2={y(n * paso)} stroke="var(--line)" />
              <text x={izq - 8} y={y(n * paso) + 4} textAnchor="end">{corto(n * paso)}</text>
            </g>
          ))}
          {serie.map((s, i) => {
            const x = izq + banda * i + banda / 2
            return (
              <g key={s.mes} opacity={en === null || en === i ? 1 : 0.45} onMouseEnter={() => setEn(i)} onClick={() => setEn(i)}>
                <rect x={izq + banda * i} y={0} width={banda} height={H} fill="transparent" />
                {columna(x - ancho - 1, s.facturado, SERIES[0][2])}
                {columna(x + 1, s.cobrado, SERIES[1][2])}
                <text x={x} y={H - 6} textAnchor="middle">{nombreMes(s.mes)}</text>
              </g>
            )
          })}
        </svg>
        {en !== null && (
          <div className="globo" style={{ left: `${Math.min(84, Math.max(16, ((izq + banda * (en + 0.5)) / W) * 100))}%`, top: `${(y(Math.max(serie[en].facturado, serie[en].cobrado)) / H) * 100}%` }}>
            <b>{nombreMes(serie[en].mes)}</b>
            {SERIES.map(([k, t, c]) => <span key={k}><i style={{ background: c }} />{t}: {soles(serie[en][k])}</span>)}
            <span>Margen: {pct(serie[en].margen_pct)}</span>
          </div>
        )}
      </div>
    </>
  )
}
