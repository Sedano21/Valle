import { FileCheck, Plus } from 'lucide-react'
import { api, useDatos, verPdf, type Fila } from '../api'
import { cant, fecha, momento } from '../formato'
import { useSesion } from '../sesion'
import { Barra, Btn, Card, Espera, Pagina, Tabla, Tag, useUi, Vacio } from '../ui'

function falta(fin: string) {
  const h = Math.max(0, (new Date(fin).getTime() - Date.now()) / 3_600_000)
  return h >= 24 ? `${Math.floor(h / 24)} d ${Math.floor(h % 24)} h` : `${Math.floor(h)} h ${Math.floor((h * 60) % 60)} min`
}

export default function Calidad() {
  const { puede } = useSesion()
  const { form, toast } = useUi()
  const fum = useDatos<Fila[]>('/fumigaciones')
  const cert = useDatos<Fila[]>('/certificados')
  const ex = useDatos<Fila[]>('/existencias')
  const disponibles = (cat: string): [number, string][] => [...new Map((ex.d ?? []).filter((e) => e.estado === 'DISPONIBLE' && e.categoria === cat).map((e): [number, string] => [e.lote_id, `${e.producto} · ${e.lote}`]))]
  const activas = fum.d?.filter((f) => !f.destape) ?? []
  const fumigar = () =>
    form({
      titulo: 'Fumigar un lote disponible', desc: 'El lote queda bloqueado hasta terminar la exposición y la ventilación.', inicial: { dias: 5 },
      campos: [
        { n: 'lote_id', l: 'Lote de materia prima', t: 'sel', ops: disponibles('MP'), todo: true },
        { n: 'dias', l: 'Días de exposición', t: 'sel', ops: [[3, '3 días'], [4, '4 días'], [5, '5 días']] },
        { n: 'pastillas', l: 'Pastillas', t: 'num', op: true },
      ],
      accion: 'Empezar', ok: 'Fumigación en marcha', enviar: (v) => api.post('/fumigaciones', v),
    })
  const certificar = () =>
    form({
      titulo: 'Certificado de calidad', desc: 'Queda firmado con tu usuario, la fecha y la hora.', inicial: { color: 'Característico', olor: 'Característico', sabor: 'Característico' },
      campos: [
        { n: 'lote_id', l: 'Lote', t: 'sel', ops: disponibles('PT'), todo: true },
        { n: 'humedad', l: 'Humedad %', t: 'num' },
        { n: 'color', l: 'Color' },
        { n: 'olor', l: 'Olor' },
        { n: 'sabor', l: 'Sabor' },
        { n: 'referencia', l: 'Norma de referencia', op: true, todo: true },
      ],
      accion: 'Firmar y emitir', ok: 'Certificado emitido', enviar: (v) => api.post('/certificados', v),
    })
  return (
    <Pagina
      titulo="Calidad y fumigación"
      texto="El tiempo de cada lote corre solo y avisa cuando se puede destapar."
      acciones={
        <>
          {puede('calidad.fumigar') && <Btn icono={Plus} onClick={fumigar}>Fumigar lote</Btn>}
          {puede('calidad.firmar') && <Btn tipo="p" icono={FileCheck} g="certificado" onClick={certificar}>Certificado</Btn>}
        </>
      }
    >
      <Card titulo="Fumigaciones en curso">
        <Espera q={fum} />
        {fum.d && !activas.length && <Vacio>No hay lotes en fumigación.</Vacio>}
        <div className="grid g3">
          {activas.map((f) => {
            const total = new Date(f.fin_ventilacion).getTime() - new Date(f.inicio).getTime()
            const p = ((Date.now() - new Date(f.inicio).getTime()) / total) * 100
            const ventila = Date.now() > new Date(f.fin_exposicion).getTime()
            return (
              <div className="tile" key={f.id}>
                <div className="fila"><b className="mono">{f.lote}</b><span className="fin"><Tag c={f.lista ? 'ok' : 'wa'}>{f.lista ? 'Listo' : ventila ? 'Ventilando' : 'Expuesto'}</Tag></span></div>
                <span>{f.producto} · {cant(f.cantidad, f.unidad)}</span>
                <b style={{ fontSize: 22 }}>{f.lista ? 'Puedes destapar' : falta(f.fin_ventilacion)}</b>
                <Barra p={p} c={f.lista ? 'var(--ok)' : 'var(--sun)'} />
                <span>Destape desde el {momento(f.fin_ventilacion)}</span>
                {f.lista && puede('calidad.fumigar') && <div style={{ marginTop: 6 }}><Btn chico tipo="g" onClick={async () => { await api.post(`/fumigaciones/${f.id}/destapar`); toast('Lote disponible para producción') }}>Destapar y liberar</Btn></div>}
              </div>
            )
          })}
        </div>
      </Card>
      <Card titulo="Certificados y constancias" cuerpo={false}>
        <Espera q={cert} />
        {cert.d && (
          <Tabla
            filas={cert.d}
            cols={[
              { t: 'Documento', v: (c) => <>{c.tipo === 'CALIDAD' ? 'Certificado de calidad' : 'Constancia de fumigación'}<span className="sub">{c.codigo}</span></> },
              { t: 'Lote', v: (c) => <>{c.producto}<span className="sub mono">{c.lote}</span></> },
              { t: 'Fecha', v: (c) => fecha(c.fecha) },
              { t: 'Firma', v: (c) => (c.firma ? <Tag c="ok">{c.firmado_por}</Tag> : <Tag c="wa">Por firmar</Tag>) },
              {
                t: '', v: (c) => (
                  <span className="fila">
                    {!c.firma && puede('calidad.firmar') && <Btn chico tipo="g" onClick={async () => { await api.post(`/certificados/${c.id}/firmar`); toast('Documento firmado') }}>Firmar</Btn>}
                    <Btn chico onClick={() => verPdf(`/certificados/${c.id}/pdf`)}>PDF</Btn>
                  </span>
                ),
              },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}
