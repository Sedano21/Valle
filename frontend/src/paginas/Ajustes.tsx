import { api, useDatos, type Fila } from '../api'
import { num } from '../formato'
import { Btn, Card, Dato, Espera, Nota, Pagina, Tabla, Tag, useUi, type Campo } from '../ui'

type Grupo = { k: string; t: string; d?: string; campos: Campo[] }
const n = (k: string, l: string): Campo => ({ n: k, l, t: 'num' })
const GRUPOS: Grupo[] = [
  {
    k: 'empresa', t: 'Empresa', d: 'Aparece en guías, comprobantes y certificados.', campos: [
      { n: 'razon_social', l: 'Razón social', todo: true }, { n: 'ruc', l: 'RUC' }, { n: 'ubigeo', l: 'Ubigeo' }, { n: 'direccion', l: 'Dirección fiscal', todo: true },
      { n: 'telefono', l: 'Teléfono', op: true }, { n: 'licencia_sanitaria', l: 'Licencia sanitaria', op: true },
    ],
  },
  {
    k: 'series', t: 'Series de comprobantes', d: 'Deben ser las autorizadas en SUNAT.', campos: [
      ['FACTURA', 'Factura'], ['BOLETA', 'Boleta'], ['NC_FACTURA', 'Nota de crédito de factura'], ['NC_BOLETA', 'Nota de crédito de boleta'],
      ['ND_FACTURA', 'Nota de débito de factura'], ['ND_BOLETA', 'Nota de débito de boleta'], ['GUIA', 'Guía de remisión'],
    ].map(([k, l]) => ({ n: k, l })),
  },
  { k: 'finanzas', t: 'Metas', d: 'Con esto el tablero calcula el punto de equilibrio.', campos: [n('gastos_fijos_mes', 'Gastos fijos del mes'), n('meta_ventas_mes', 'Meta de ventas del mes, sin IGV')] },
  { k: 'limites_muestreo', t: 'Límites del muestreo', d: 'Porcentaje máximo para aceptar materia prima.', campos: [n('humedad', 'Humedad'), n('danado', 'Grano dañado'), n('impurezas', 'Impurezas'), n('infestado', 'Infestado')] },
  { k: 'capacidad_horas', t: 'Horas por día de cada línea', campos: [n('SELECCION', 'Selección'), n('HARINAS', 'Harinas'), n('HOJUELAS', 'Hojuelas'), n('ENVASADO', 'Envasado')] },
  { k: 'horario_planta', t: 'Horario de planta', d: 'Fuera de este horario, los ingresos quedan marcados.', campos: [{ n: 'inicio', l: 'Abre', t: 'hora' }, { n: 'fin', l: 'Cierra', t: 'hora' }, { n: 'fin_sabado', l: 'Cierra el sábado', t: 'hora' }] },
]
const SUELTOS: Campo[] = [n('igv_pct', 'IGV %'), n('ventilacion_horas', 'Horas de ventilación tras fumigar'), n('dias_sin_rotacion', 'Días sin moverse para avisar'), n('dias_alerta_mp', 'Días de stock para pedir materia prima')]

export default function Ajustes() {
  const { form } = useUi()
  const q = useDatos('/ajustes')
  const almacenes = useDatos<Fila[]>('/almacenes')
  if (!q.d) return <Pagina titulo="Ajustes"><Espera q={q} /></Pagina>
  const { ajustes, integraciones: i } = q.d
  const mostrar = (c: Campo, v: unknown) => (v === '' || v == null ? '—' : c.t === 'num' ? num(Number(v)) : String(v))
  const editarAlmacen = (a: Fila) =>
    form({
      titulo: a.nombre, desc: 'La dirección y el ubigeo se usan en las guías.', inicial: a,
      campos: [{ n: 'nombre', l: 'Nombre' }, n('capacidad_kg', 'Capacidad en kg'), { n: 'direccion', l: 'Dirección', op: true, todo: true }, { n: 'ubigeo', l: 'Ubigeo', op: true }],
      ok: 'Almacén actualizado', enviar: (v) => api.put(`/almacenes/${a.id}`, v),
    })
  return (
    <Pagina titulo="Ajustes" texto="Los cambios quedan en la auditoría.">
      <Card titulo="Integraciones">
        <Dato l="SUNAT"><Tag c={i.sunat === 'simulado' ? 'wa' : 'ok'}>{i.sunat === 'simulado' ? 'Modo de prueba' : `Conectado con ${i.sunat}`}</Tag></Dato>
        <Dato l="Correo"><Tag c={i.correo ? 'ok' : 'n'}>{i.correo ? 'Configurado' : 'Sin configurar'}</Tag></Dato>
        <Dato l="WhatsApp"><Tag c={i.whatsapp ? 'ok' : 'n'}>{i.whatsapp ? 'Configurado' : 'Sin configurar'}</Tag></Dato>
        <Dato l="Mensajes por enviar">{i.mensajes_pendientes}</Dato>
        <p className="chico">Las claves de estos servicios se guardan en el servidor, no en esta pantalla.</p>
      </Card>
      {i.sunat === 'simulado' && <Nota c="wa">Antes de facturar de verdad hay que contratar un proveedor de facturación electrónica y poner su clave en el servidor.</Nota>}
      <div className="grid g2">
        {GRUPOS.map((g) => (
          <Card key={g.k} titulo={g.t} accion={<Btn chico onClick={() => form({ titulo: g.t, desc: g.d, campos: g.campos, inicial: ajustes[g.k], ok: 'Ajuste guardado', enviar: (v) => api.put(`/ajustes/${g.k}`, { valor: Object.fromEntries(Object.entries(v).map(([k, x]) => [k, x ?? ''])) }) })}>Editar</Btn>}>
            {g.campos.map((c) => <Dato key={c.n} l={c.l}>{mostrar(c, ajustes[g.k][c.n])}</Dato>)}
          </Card>
        ))}
        <Card titulo="Otros">
          {SUELTOS.map((c) => (
            <Dato key={c.n} l={c.l}>
              {mostrar(c, ajustes[c.n])}{' '}
              <button className="enlace" onClick={() => form({ titulo: c.l, campos: [{ ...c, l: 'Valor', todo: true }], inicial: ajustes, ok: 'Ajuste guardado', enviar: (v) => api.put(`/ajustes/${c.n}`, { valor: v[c.n] }) })}>Cambiar</button>
            </Dato>
          ))}
        </Card>
      </div>
      <Card titulo="Almacenes" cuerpo={false}>
        <Espera q={almacenes} />
        {almacenes.d && (
          <Tabla
            filas={almacenes.d}
            onFila={editarAlmacen}
            cols={[
              { t: 'Almacén', v: (a) => a.nombre },
              { t: 'Dirección', v: (a) => a.direccion ?? 'Por completar' },
              { t: 'Ubigeo', v: (a) => a.ubigeo ?? '—' },
              { t: 'Capacidad', v: (a) => (a.capacidad_kg ? `${num(a.capacidad_kg)} kg` : 'Sin límite'), n: true },
            ]}
          />
        )}
      </Card>
    </Pagina>
  )
}
