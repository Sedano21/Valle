import { api, useDatos, type Fila } from '../api'
import { pct, soles } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Dato, Espera, Nota, opciones, Pagina, Tabla, Tag, useUi } from '../ui'

export default function Costeo() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos('/costeo')
  const productos = useDatos<Fila[]>('/productos?categoria=MP,ENVASE,INSUMO')
  if (!q.d) return <Pagina titulo="Costeo"><Espera q={q} /></Pagina>
  const pa = q.d.parametros
  const edita = puede('costeo.editar')
  const receta = (p: Fila) =>
    form({
      titulo: p.producto, desc: 'Son supuestos para costear. Los balances y rendimientos reales los reemplazan solos.', ancho: true,
      inicial: p.receta ?? { rendimiento_pct: 90, kg_hora: 40, kwh_kg: 0.12, gas_balon_kg: 0, recuperable_kg: 0, mezcla: [{ pct: 100 }] },
      campos: [
        {
          n: 'mezcla', l: 'Mezcla de materia prima (debe sumar 100 %)', t: 'lineas', campos: [
            { n: 'producto_id', l: 'Materia prima', t: 'sel', ops: opciones((productos.d ?? []).filter((x) => x.categoria === 'MP')) },
            { n: 'pct', l: 'Porcentaje', t: 'num' },
          ],
        },
        { n: 'envase_id', l: 'Envase', t: 'sel', op: true, ops: opciones((productos.d ?? []).filter((x) => x.categoria === 'ENVASE')) },
        { n: 'rendimiento_pct', l: 'Rendimiento esperado %', t: 'num' },
        { n: 'kg_hora', l: 'Kg por hora de trabajo', t: 'num' },
        { n: 'kwh_kg', l: 'kWh por kg', t: 'num' },
        { n: 'gas_balon_kg', l: 'Balones de gas por kg', t: 'num' },
        { n: 'recuperable_kg', l: 'Soles que se recuperan por kg', t: 'num' },
      ],
      ok: 'Costeo actualizado', enviar: (v) => api.put(`/costeo/${p.producto_id}`, v),
    })
  const parametros = () =>
    form({
      titulo: 'Parámetros de costeo', inicial: pa,
      campos: [
        { n: 'kwh', l: 'Precio del kWh', t: 'num' },
        { n: 'balon_gas', l: 'Balón de gas', t: 'num' },
        { n: 'hora_hombre', l: 'Hora de trabajo', t: 'num' },
        { n: 'costo_fijo_kg', l: 'Costo fijo por kg', t: 'num', ayuda: 'Lo usa el cotizador' },
      ],
      ok: 'Parámetros guardados', enviar: (v) => api.put('/costeo-parametros', v),
    })
  const incompletos = q.d.productos.filter((p: Fila) => !p.completo)
  return (
    <Pagina titulo="Costeo" texto="Toma el precio de la última compra, el rendimiento de los balances y los kg por hora de planta." acciones={edita && <Btn onClick={parametros}>Cambiar parámetros</Btn>}>
      {incompletos.length > 0 && <Nota c="wa">Faltan datos en: {incompletos.map((p: Fila) => `${p.producto} (${p.faltan.join(', ')})`).join('; ')}.</Nota>}
      <Card titulo="Costo por producto" cuerpo={false}>
        <Tabla
          filas={q.d.productos.map((p: Fila) => ({ ...p, id: p.producto_id }))}
          onFila={edita ? receta : undefined}
          cols={[
            { t: 'Producto', v: (p) => p.producto },
            { t: 'Materia prima', v: (p) => soles(p.desglose.materia_prima ?? p.desglose.compra), n: true },
            { t: 'Envase', v: (p) => soles(p.desglose.envase), n: true },
            { t: 'Mano de obra', v: (p) => soles(p.desglose.mano_obra), n: true },
            { t: 'Energía y gas', v: (p) => soles((p.desglose.energia ?? 0) + (p.desglose.gas ?? 0)), n: true },
            { t: 'Costo por kg', v: (p) => <b>{soles(p.costo_kg)}</b>, n: true },
            { t: 'Rendimiento', v: (p) => <>{pct(p.rendimiento_pct)} {p.rendimiento_pct && <Tag c={p.rendimiento_real ? 'ok' : 'n'}>{p.rendimiento_real ? 'Real' : 'Supuesto'}</Tag>}</> },
            { t: 'Margen', v: (p) => <b className={p.margen_pct < 10 ? 'dn' : 'up'}>{pct(p.margen_pct)}</b>, n: true },
          ]}
        />
      </Card>
      <Card titulo="Parámetros">
        <Dato l="kWh">{soles(pa.kwh)}</Dato>
        <Dato l="Balón de gas">{soles(pa.balon_gas)}</Dato>
        <Dato l="Hora de trabajo">{soles(pa.hora_hombre)}</Dato>
        <Dato l="Costo fijo por kg (lo agrega el cotizador)">{soles(pa.costo_fijo_kg)}</Dato>
      </Card>
    </Pagina>
  )
}
