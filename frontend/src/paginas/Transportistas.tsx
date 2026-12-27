import { Plus } from 'lucide-react'
import { api, useDatos, type Fila } from '../api'
import { num, soles } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Espera, Pagina, Tabla, Tag, useUi } from '../ui'

export default function Transportistas() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/transportistas')
  const edita = puede('transportistas.editar')
  const editar = (t?: Fila) =>
    form({
      titulo: t ? t.empresa : 'Nuevo transportista', desc: 'La guía electrónica usa estos datos.',
      inicial: t ?? { tipo: 'PUBLICO', tonelaje: 10, carroceria: 'FURGON', tarifa_kg: 0.15, adicional_zona: 0.05, activo: true },
      campos: [
        { n: 'empresa', l: 'Empresa o nombre', todo: true },
        { n: 'tipo', l: 'Tipo', t: 'sel', ops: [['PUBLICO', 'Empresa de transporte'], ['PRIVADO', 'Vehículo propio'], ['AGENCIA', 'Agencia']] },
        { n: 'documento', l: 'RUC', op: true },
        { n: 'chofer', l: 'Nombres del chofer', op: true },
        { n: 'chofer_apellidos', l: 'Apellidos del chofer', op: true },
        { n: 'chofer_documento', l: 'DNI del chofer', op: true },
        { n: 'licencia', l: 'Licencia', op: true },
        { n: 'telefono', l: 'Teléfono', op: true },
        { n: 'placa', l: 'Placa', op: true },
        { n: 'tonelaje', l: 'Toneladas', t: 'num' },
        { n: 'carroceria', l: 'Carrocería', t: 'sel', ops: [['FURGON', 'Furgón'], ['TOLDERA', 'Toldera'], ['AGENCIA', 'Agencia']] },
        { n: 'tarifa_kg', l: 'Tarifa por kg', t: 'num' },
        { n: 'adicional_zona', l: 'Adicional zona lejana', t: 'num' },
        { n: 'apto_cita', l: 'Habilitado para el centro de distribución', t: 'check' },
        { n: 'activo', l: 'Activo', t: 'check' },
      ],
      ok: 'Transportista guardado', enviar: (v) => (t ? api.put(`/transportistas/${t.id}`, v) : api.post('/transportistas', v)),
    })
  return (
    <Pagina titulo="Transportistas" texto="Un solo maestro: nadie vuelve a pedir los datos del chofer." acciones={edita && <Btn tipo="p" icono={Plus} onClick={() => editar()}>Agregar</Btn>}>
      <Card titulo="Maestro de transportistas" cuerpo={false}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={q.d}
            onFila={edita ? editar : undefined}
            cols={[
              { t: 'Empresa', v: (t) => <>{t.empresa}<span className="sub">{t.documento ?? 'Sin RUC'}</span></> },
              { t: 'Chofer', v: (t) => <>{[t.chofer, t.chofer_apellidos].filter(Boolean).join(' ') || '—'}<span className="sub">{t.telefono}</span></> },
              { t: 'Vehículo', v: (t) => <>{t.placa ?? '—'}<span className="sub">{num(t.tonelaje)} t · {t.carroceria.toLowerCase()}</span></> },
              { t: 'Tarifa por kg', v: (t) => (t.tipo === 'AGENCIA' ? 'Según agencia' : `${soles(t.tarifa_kg)} + ${soles(t.adicional_zona)}`) },
              { t: 'Centro de distribución', v: (t) => <Tag c={t.apto_cita ? 'ok' : 'n'}>{t.apto_cita ? 'Habilitado' : 'No habilitado'}</Tag> },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}
