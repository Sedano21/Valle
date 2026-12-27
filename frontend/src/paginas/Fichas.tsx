import { Plus } from 'lucide-react'
import { api, useDatos, type Fila } from '../api'
import { momento } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Dato, Espera, Nota, opciones, Pagina, useUi, Vacio } from '../ui'

export default function Fichas() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/fichas')
  const productos = useDatos<Fila[]>('/productos?categoria=PT')
  const editar = (f?: Fila) =>
    form({
      titulo: f ? `Nueva versión: ${f.producto}` : 'Nueva ficha', desc: 'Se firma con tu usuario. La versión anterior queda en el historial.', inicial: f,
      campos: [
        { n: 'producto_id', l: 'Producto', t: 'sel', ops: opciones(productos.d), todo: true },
        { n: 'malla', l: 'Malla' },
        { n: 'velocidad', l: 'Velocidad' },
        { n: 'tostado', l: 'Tostado' },
        { n: 'enfriado', l: 'Enfriado' },
        { n: 'cuidados', l: 'Cuidados', t: 'area', op: true },
      ],
      accion: 'Firmar', ok: 'Ficha firmada', enviar: (v) => api.post('/fichas', v),
    })
  const vigentes = q.d?.filter((f) => f.vigente) ?? []
  return (
    <Pagina titulo="Fichas de maquinaria" texto="Los parámetros de cada producto, para que cualquiera del equipo pueda operar." acciones={puede('fichas.editar') && <Btn tipo="p" icono={Plus} onClick={() => editar()}>Nueva ficha</Btn>}>
      <Espera q={q} />
      {q.d && !vigentes.length && <Vacio>Todavía no hay fichas.</Vacio>}
      <div className="grid g2" data-g="fichas">
        {vigentes.map((f) => {
          const antes = q.d!.filter((x) => x.producto_id === f.producto_id && !x.vigente)
          return (
            <Card key={f.id} titulo={f.producto} sub={`Versión ${f.version}`} accion={puede('fichas.editar') && <Btn chico onClick={() => editar(f)}>Actualizar</Btn>}>
              <Dato l="Malla">{f.malla}</Dato>
              <Dato l="Velocidad">{f.velocidad}</Dato>
              <Dato l="Tostado">{f.tostado}</Dato>
              <Dato l="Enfriado">{f.enfriado}</Dato>
              {f.cuidados && <div style={{ marginTop: 10 }}><Nota>{f.cuidados}</Nota></div>}
              <p className="chico">Firmó {f.firmado_por}, {momento(f.firmado_en)}</p>
              {antes.length > 0 && (
                <details className="chico">
                  <summary>Versiones anteriores ({antes.length})</summary>
                  {antes.map((x) => <p key={x.id}>v{x.version}: {x.malla}, {x.velocidad}, {x.tostado}, {x.enfriado}</p>)}
                </details>
              )}
            </Card>
          )
        })}
      </div>
    </Pagina>
  )
}
