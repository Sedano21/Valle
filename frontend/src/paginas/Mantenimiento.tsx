import { Plus } from 'lucide-react'
import { api, useDatos, type Fila } from '../api'
import { enDias, fecha, hoy } from '../formato'
import { useSesion } from '../sesion'
import { Adjuntos, Btn, Card, Espera, Pagina, Tabla, Tag, useUi } from '../ui'

const TIPOS: [string, string][] = [['PREVENTIVO', 'Mantenimiento'], ['CALIBRACION', 'Calibración'], ['LABORATORIO', 'Laboratorio']]

export default function Mantenimiento() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const q = useDatos<Fila[]>('/mantenimientos')
  const edita = puede('mantenimiento.editar')
  const nuevo = () =>
    form({
      titulo: 'Programar mantenimiento', inicial: { tipo: 'PREVENTIVO', frecuencia_dias: 90, proximo: hoy() },
      campos: [
        { n: 'nombre', l: 'Qué se hace', todo: true },
        { n: 'tipo', l: 'Tipo', t: 'sel', ops: TIPOS },
        { n: 'responsable', l: 'Responsable', op: true },
        { n: 'proximo', l: 'Próxima fecha', t: 'fecha' },
        { n: 'frecuencia_dias', l: 'Se repite cada (días)', t: 'num' },
      ],
      ok: 'Programado', enviar: (v) => api.post('/mantenimientos', v),
    })
  const hecho = (m: Fila) =>
    form({
      titulo: m.nombre, desc: `La próxima fecha se calcula sola: cada ${m.frecuencia_dias} días.`, inicial: { fecha: hoy() },
      campos: [{ n: 'fecha', l: 'Fecha en que se hizo', t: 'fecha', todo: true }, { n: 'nota', l: 'Nota', t: 'area', op: true }],
      ok: 'Registrado', enviar: (v) => api.post(`/mantenimientos/${m.id}/hecho`, v),
    })
  return (
    <Pagina titulo="Mantenimiento" texto="Avisa siete días antes de cada mantenimiento, calibración y análisis." acciones={edita && <Btn tipo="p" icono={Plus} onClick={nuevo}>Programar</Btn>}>
      <Card titulo="Mantenimiento y calibraciones" cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={q.d}
            onFila={(m) => detalle(m.nombre, <Adjuntos entidad="mantenimiento" id={m.id} tipo="EVIDENCIA" editar={edita} />)}
            cols={[
              { t: 'Actividad', v: (m) => <>{m.nombre}<span className="sub">{TIPOS.find((t) => t[0] === m.tipo)![1]} · {m.responsable ?? 'Sin responsable'}</span></> },
              { t: 'Último', v: (m) => <>{fecha(m.ultimo)}{m.nota && <span className="sub">{m.nota}</span>}</> },
              { t: 'Próximo', v: (m) => fecha(m.proximo) },
              { t: 'Estado', v: (m) => <Tag c={m.dias < 0 ? 'er' : m.dias <= 7 ? 'wa' : 'ok'}>{enDias(m.dias)}</Tag> },
              { t: '', v: (m) => edita && <Btn chico onClick={() => hecho(m)}>Marcar hecho</Btn> },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}
