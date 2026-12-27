import { Plus } from 'lucide-react'
import { api, useDatos, type Fila } from '../api'
import { enDias, fecha, momento } from '../formato'
import { useSesion } from '../sesion'
import { Adjuntos, Btn, Card, Dato, Espera, Estado, Pagina, Tabla, Tag, useUi } from '../ui'

const TIPOS: [string, string][] = [['ALQUILER', 'Alquiler'], ['BANCO', 'Banco'], ['SERVICIO', 'Servicio'], ['RECLAMO', 'Reclamo'], ['CARTA', 'Carta']]

export default function Tramites() {
  const { puede } = useSesion()
  const { form, detalle, toast } = useUi()
  const q = useDatos<Fila[]>('/tramites')
  const edita = puede('tramites.editar')
  const nuevo = () =>
    form({
      titulo: 'Nuevo trámite', inicial: { tipo: 'SERVICIO' },
      campos: [
        { n: 'nombre', l: 'Trámite', todo: true },
        { n: 'entidad', l: 'Entidad' },
        { n: 'tipo', l: 'Tipo', t: 'sel', ops: TIPOS },
        { n: 'vence', l: 'Vence', t: 'fecha', op: true },
        { n: 'requiere_firma', l: 'Necesita firma de Gerencia', t: 'check' },
        { n: 'nota', l: 'Nota', t: 'area', op: true },
      ],
      ok: 'Trámite registrado', enviar: (v) => api.post('/tramites', v),
    })
  const firmar = async (t: Fila) => { await api.post(`/tramites/${t.id}/firmar`); toast('Firma registrada') }
  const abiertos = q.d?.filter((t) => t.estado === 'ABIERTO') ?? []
  const firmas = abiertos.filter((t) => t.requiere_firma && !t.firmado_en)
  const ver = (t: Fila) =>
    detalle(t.nombre, (
      <>
        <div>
          <Dato l="Entidad">{t.entidad}</Dato>
          <Dato l="Vence">{fecha(t.vence)}</Dato>
          {t.requiere_firma && <Dato l="Firma de Gerencia">{t.firmado_en ? momento(t.firmado_en) : 'Pendiente'}</Dato>}
          {t.nota && <Dato l="Nota">{t.nota}</Dato>}
        </div>
        <h3>Documentos</h3>
        <Adjuntos entidad="tramite" id={t.id} tipo="DOCUMENTO" editar={edita} />
      </>
    ))
  return (
    <Pagina titulo="Trámites" texto="Contratos, bancos y servicios con su vencimiento y su firma." acciones={edita && <Btn tipo="p" icono={Plus} g="nuevo-tramite" onClick={nuevo}>Nuevo trámite</Btn>}>
      {firmas.length > 0 && (
        <Card titulo="Por firmar" cuerpo={false}>
          <Tabla
            filas={firmas}
            onFila={ver}
            cols={[
              { t: 'Trámite', v: (t) => <>{t.nombre}<span className="sub">{t.entidad}</span></> },
              { t: 'Vence', v: (t) => fecha(t.vence) },
              { t: '', v: (t) => (puede('tramites.firmar') ? <Btn chico tipo="g" onClick={() => firmar(t)}>Firmar</Btn> : <Tag c="wa">Espera a Gerencia</Tag>) },
            ]}
          />
        </Card>
      )}
      <Card titulo="Vencimientos y expedientes" cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={q.d}
            onFila={ver}
            cols={[
              { t: 'Trámite', v: (t) => <>{t.nombre}<span className="sub">{t.entidad} · {TIPOS.find((x) => x[0] === t.tipo)![1]}</span></> },
              { t: 'Vence', v: (t) => <>{fecha(t.vence)} {t.estado === 'ABIERTO' && t.dias !== null && <Tag c={t.dias < 0 ? 'er' : t.dias <= 7 ? 'wa' : 'n'}>{enDias(t.dias)}</Tag>}</> },
              { t: 'Abierto hace', v: (t) => (t.estado === 'ABIERTO' ? `${t.antiguedad} días` : '—') },
              { t: 'Estado', v: (t) => <Estado e={t.estado} /> },
              { t: '', v: (t) => edita && t.estado === 'ABIERTO' && <Btn chico onClick={async () => { await api.post(`/tramites/${t.id}/cerrar`); toast('Trámite cerrado') }}>Cerrar</Btn> },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}
