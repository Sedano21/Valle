import { Download } from 'lucide-react'
import { useState } from 'react'
import { api, useDatos, verPdf, type Fila } from '../api'
import { enDias, fecha, hoy, mes, soles } from '../formato'
import { useSesion } from '../sesion'
import { Adjuntos, Btn, Card, Dato, Espera, Kpi, Nota, Pagina, Subir, Tabla, Tag, useUi } from '../ui'

export default function Contabilidad() {
  const { puede } = useSesion()
  const { form } = useUi()
  const [periodo, setPeriodo] = useState(hoy().slice(8) <= '15' ? mes(-1) : mes())
  const cierre = useDatos(periodo ? `/cierre/${periodo}` : null)
  const obligaciones = useDatos<Fila[]>('/obligaciones')
  const edita = puede('contabilidad.editar')
  const editar = (o?: Fila) =>
    form({
      titulo: o ? o.nombre : 'Nueva obligación', desc: 'Con monto y a 10 días de vencer entra sola a la planilla de pagos, con prioridad 1.', inicial: o ?? { periodo },
      campos: [
        { n: 'nombre', l: 'Nombre', todo: true, ayuda: 'Por ejemplo: IGV, Renta, EsSalud, ONP o fraccionamiento' },
        { n: 'periodo', l: 'Periodo (AAAA-MM)' },
        { n: 'vence', l: 'Vence', t: 'fecha' },
        { n: 'monto', l: 'Monto', t: 'num', op: true },
      ],
      ok: 'Obligación guardada', enviar: (v) => (o ? api.put(`/obligaciones/${o.id}`, v) : api.post('/obligaciones', v)),
    })
  const c = cierre.d
  const neto = c ? c.igv_ventas - c.igv_compras : 0
  return (
    <Pagina
      titulo="Cierre contable"
      texto="Todo lo que necesita el estudio contable, sin volver a digitar."
      acciones={
        <>
          <input type="month" className="inp" aria-label="Periodo" value={periodo} onChange={(e) => setPeriodo(e.target.value)} />
          <Btn tipo="p" icono={Download} g="paquete" onClick={() => verPdf(`/cierre/${periodo}/paquete`)}>Descargar paquete</Btn>
        </>
      }
    >
      <Espera q={cierre} />
      {c && (
        <>
          <div className="grid g4 kpis" data-g="resumen-del-mes">
            <Kpi l="Ventas" v={soles(c.ventas_total)} d={`${c.ventas} ${c.ventas === 1 ? 'comprobante' : 'comprobantes'}`} />
            <Kpi l="Compras" v={soles(c.compras_total)} d={`${c.compras} ${c.compras === 1 ? 'factura' : 'facturas'}`} />
            <Kpi l={neto >= 0 ? 'IGV estimado por pagar' : 'Crédito fiscal estimado'} v={soles(Math.abs(neto))} d="Ventas menos compras" />
            <Kpi l="Estados de cuenta" v={`${c.estados_cuenta.length} de ${c.cuentas}`} d="Archivos subidos" />
          </div>
          <div className="grid g2">
            <Card titulo="Antes de enviar">
              {c.sin_escanear.length ? (
                <>
                  <Nota c="wa">Facturas de compra por escanear: {c.sin_escanear.length}.</Nota>
                  {c.sin_escanear.map((f: Fila) => (
                    <div className="kv" key={f.id}>
                      <span>{f.proveedor} · {f.numero}</span>
                      <Subir texto="Subir" ruta="/archivos" campos={{ entidad: 'factura_compra', entidad_id: f.id, tipo: 'ESCANEO' }} />
                    </div>
                  ))}
                </>
              ) : <Nota c="ok">Todas las facturas de compra están escaneadas.</Nota>}
              <div style={{ marginTop: 14 }}><Btn chico onClick={() => verPdf(`/cierre/${periodo}/excel`)}>Solo registro de ventas</Btn></div>
            </Card>
            <Card titulo="Estados de cuenta">
              <Adjuntos key={c.clave_estados} entidad="estado_cuenta" id={c.clave_estados} tipo="ESTADO_CUENTA" editar={edita} />
            </Card>
          </div>
        </>
      )}
      <Card titulo="Calendario tributario" cuerpo={false} accion={edita && <Btn chico onClick={() => editar()}>Agregar</Btn>}>
        <Espera q={obligaciones} />
        {obligaciones.d && (
          <Tabla
            filas={obligaciones.d}
            onFila={edita ? (o) => !o.pagado && editar(o) : undefined}
            cols={[
              { t: 'Obligación', v: (o) => <>{o.nombre}<span className="sub">Periodo {o.periodo}</span></> },
              { t: 'Vence', v: (o) => fecha(o.vence) },
              { t: 'Monto', v: (o) => (o.monto === null ? 'Por definir' : soles(o.monto)), n: true },
              { t: 'Estado', v: (o) => (o.pagado ? <Tag c="ok">Pagado</Tag> : <Tag c={o.dias < 0 ? 'er' : o.dias <= 7 ? 'wa' : 'n'}>{enDias(o.dias)}</Tag>) },
            ]}
          />
        )}
      </Card>
      <Card titulo="Qué trae el paquete">
        <Dato l="Registro de ventas y de compras">Excel con las columnas de SUNAT</Dato>
        <Dato l="Planilla del mes">Excel</Dato>
        <Dato l="Facturas escaneadas y estados de cuenta">En carpetas</Dato>
      </Card>
    </Pagina>
  )
}
