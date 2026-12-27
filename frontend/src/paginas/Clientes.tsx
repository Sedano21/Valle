import { Plus } from 'lucide-react'
import { useState } from 'react'
import { api, useDatos, type Fila } from '../api'
import { soles } from '../formato'
import { useSesion } from '../sesion'
import { Btn, Card, Espera, lista, Pagina, ResultadoImportacion, Subir, Tabla, Tabs, Tag, useAbrir, useTab, useUi, type Campo } from '../ui'

const CLIENTE: Campo[] = [
  { n: 'documento', l: 'RUC o DNI' },
  { n: 'nombre', l: 'Razón social' },
  { n: 'tipo', l: 'Tipo', t: 'sel', ops: lista('CORPORATIVO MAYORISTA MINORISTA INSTITUCION') },
  { n: 'zona', l: 'Zona', t: 'sel', ops: lista('LIMA HUANCAYO OTRA') },
  { n: 'direccion', l: 'Dirección fiscal', op: true },
  { n: 'ubigeo', l: 'Ubigeo', op: true, ayuda: '6 dígitos, lo pide la guía' },
  { n: 'telefono', l: 'Celular', op: true },
  { n: 'correo', l: 'Correo', op: true },
  { n: 'plazo_dias', l: 'Días de crédito', t: 'num' },
  { n: 'dias_pago', l: 'Días del mes en que paga', op: true, ayuda: 'Por ejemplo: 9, 25' },
  { n: 'gestor', l: 'Quién le cobra', t: 'sel', ops: lista('ADMINISTRACION GERENCIA VENTAS_LIMA') },
  { n: 'direccion_entrega', l: 'Dirección de entrega', op: true, ayuda: 'Si es distinta a la fiscal' },
  { n: 'ubigeo_entrega', l: 'Ubigeo de entrega', op: true },
  { n: 'requiere_oc', l: 'Exige orden de compra en la factura', t: 'check' },
  { n: 'requiere_lote', l: 'Exige lote en la factura', t: 'check' },
  { n: 'requiere_cita', l: 'Recibe con cita', t: 'check' },
  { n: 'doble_guia', l: 'Lleva doble guía por Lima', t: 'check' },
  { n: 'usa_portal', l: 'Se factura por su portal', t: 'check' },
  { n: 'activo', l: 'Activo', t: 'check' },
]
const PROVEEDOR: Campo[] = [
  { n: 'documento', l: 'RUC o DNI' },
  { n: 'nombre', l: 'Razón social' },
  { n: 'direccion', l: 'Dirección', op: true },
  { n: 'telefono', l: 'Celular', op: true },
  { n: 'correo', l: 'Correo', op: true },
  { n: 'plazo_dias', l: 'Días de crédito', t: 'num' },
  { n: 'activo', l: 'Activo', t: 'check' },
]
const PRODUCTO: Campo[] = [
  { n: 'codigo', l: 'Código' },
  { n: 'nombre', l: 'Nombre' },
  { n: 'categoria', l: 'Categoría', t: 'sel', ops: [['PT', 'Producto terminado'], ['MP', 'Materia prima'], ['ENVASE', 'Envase'], ['INSUMO', 'Insumo'], ['RECUPERABLE', 'Recuperable']] },
  { n: 'marca', l: 'Marca', op: true },
  { n: 'unidad', l: 'Unidad', t: 'sel', ops: lista('KG BOLSA SACO UND CAJA') },
  { n: 'kg_por_unidad', l: 'Kilos por unidad', t: 'num' },
  { n: 'prefijo_lote', l: 'Prefijo del lote', ayuda: 'Letras mayúsculas, por ejemplo MPT' },
  { n: 'precio_lista', l: 'Precio de lista sin IGV', t: 'num', op: true },
  { n: 'dias_fumigacion', l: 'Días de fumigación', t: 'num', si: (v) => v.categoria === 'MP' },
  { n: 'vida_util_dias', l: 'Vida útil en días', t: 'num' },
  { n: 'stock_minimo', l: 'Stock mínimo', t: 'num' },
  { n: 'stock_objetivo', l: 'Stock objetivo', t: 'num' },
  { n: 'alerta_pct', l: 'Avisar al bajar a %', t: 'num', si: (v) => v.categoria === 'ENVASE' },
  { n: 'afecto_igv', l: 'Afecto a IGV', t: 'check' },
  { n: 'requiere_codificado', l: 'Se codifica antes de envasar', t: 'check' },
  { n: 'activo', l: 'Activo', t: 'check' },
]
const NUEVO = {
  clientes: { tipo: 'MINORISTA', zona: 'LIMA', gestor: 'ADMINISTRACION', plazo_dias: 0, activo: true },
  proveedores: { plazo_dias: 0, activo: true },
  productos: { categoria: 'PT', unidad: 'BOLSA', kg_por_unidad: 1, prefijo_lote: 'LT', dias_fumigacion: 0, vida_util_dias: 365, stock_minimo: 0, stock_objetivo: 0, alerta_pct: 40, activo: true },
}
const PLANTILLAS: [string, string][] = [
  ['clientes', 'Clientes'], ['proveedores', 'Proveedores'], ['inventario', 'Inventario inicial'], ['cuentas-cobrar', 'Cuentas por cobrar'], ['cuentas-pagar', 'Cuentas por pagar'],
]

export default function Clientes() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const pestanas = ['Clientes', ...(puede('compras.ver') ? ['Proveedores', 'Productos'] : []), ...(puede('importar.maestros') ? ['Importar'] : [])]
  const [tab, setTab] = useTab(pestanas)
  const [filtro, setFiltro] = useState('')
  const q = useDatos<Fila[]>(tab === 'Clientes' ? '/clientes?todos=true' : tab === 'Proveedores' ? '/proveedores' : tab === 'Productos' ? '/productos' : null)
  const editar = (que: keyof typeof NUEVO, f?: Fila) => {
    const campos = { clientes: CLIENTE, proveedores: PROVEEDOR, productos: PRODUCTO }[que]
    form({
      titulo: f ? f.nombre : { clientes: 'Nuevo cliente', proveedores: 'Nuevo proveedor', productos: 'Nuevo producto' }[que],
      campos, inicial: f ? { ...f, dias_pago: f.dias_pago?.join(', ') } : NUEVO[que], ok: 'Guardado',
      enviar: (v) => {
        if (que === 'clientes') v.dias_pago = String(v.dias_pago ?? '').split(/[^\d]+/).filter(Boolean).map(Number)
        return f ? api.put(`/${que}/${f.id}`, v) : api.post(`/${que}`, v)
      },
    })
  }
  useAbrir((id) => api.get('/clientes?todos=true').then((l) => {
    const c = l.find((x: Fila) => x.id === id)
    if (c && puede('clientes.editar')) editar('clientes', c)
  }))
  const filas = (q.d ?? []).filter((x) => `${x.nombre} ${x.documento ?? x.codigo}`.toLowerCase().includes(filtro.toLowerCase()))
  const que = tab.toLowerCase() as keyof typeof NUEVO
  const puedeEditar = que === 'productos' ? puede('productos.editar') : puede('clientes.editar')
  return (
    <Pagina
      titulo="Clientes, proveedores y productos"
      texto="Las reglas de cada cliente mandan en el despacho y la factura."
      acciones={tab !== 'Importar' && puedeEditar && <Btn tipo="p" icono={Plus} onClick={() => editar(que)}>Agregar</Btn>}
    >
      <Tabs ops={pestanas} v={tab} onV={setTab} />
      {tab === 'Importar' ? (
        <Card titulo="Cargar desde Excel" sub="Se puede repetir: lo que ya existe no se duplica">
          {PLANTILLAS.map(([k, t]) => (
            <div className="kv" key={k} style={{ alignItems: 'center' }}>
              <span style={{ color: 'var(--ink)' }}>{t}</span>
              <span className="fin" />
              <Subir texto="Elegir archivo" ruta={`/importar/${k}`} acepta=".xlsx,.csv" alListo={(r) => detalle(`Importación de ${t.toLowerCase()}`, <ResultadoImportacion r={r} />)} />
            </div>
          ))}
          <p className="chico">Empieza por clientes y proveedores: las cuentas por cobrar y pagar los buscan por RUC.</p>
        </Card>
      ) : (
        <Card titulo={tab} sub={q.d && `${filas.length}`} cuerpo={false} accion={<input className="inp" style={{ height: 36 }} placeholder="Filtrar" aria-label="Filtrar" value={filtro} onChange={(e) => setFiltro(e.target.value)} />}>
          <Espera q={q} />
          {q.d && (
            <Tabla
              filas={filas}
              onFila={puedeEditar ? (f) => editar(que, f) : undefined}
              cols={
                tab === 'Clientes'
                  ? [
                      { t: 'Cliente', v: (c) => <>{c.nombre}<span className="sub">{c.documento}{!c.activo && ' · inactivo'}</span></> },
                      { t: 'Zona', v: (c) => c.zona[0] + c.zona.slice(1).toLowerCase() },
                      { t: 'Crédito', v: (c) => (c.plazo_dias ? `${c.plazo_dias} días` : 'Contado') },
                      { t: 'Exige', v: (c) => <span className="fila">{c.requiere_oc && <Tag c="b">OC</Tag>}{c.requiere_lote && <Tag c="b">Lote</Tag>}{c.requiere_cita && <Tag c="b">Cita</Tag>}{c.usa_portal && <Tag c="b">Portal</Tag>}</span> },
                      { t: 'Debe', v: (c) => soles(c.saldo), n: true },
                    ]
                  : tab === 'Proveedores'
                    ? [
                        { t: 'Proveedor', v: (c) => <>{c.nombre}<span className="sub">{c.documento}</span></> },
                        { t: 'Celular', v: (c) => c.telefono ?? '—' },
                        { t: 'Crédito', v: (c) => (c.plazo_dias ? `${c.plazo_dias} días` : 'Contado') },
                      ]
                    : [
                        { t: 'Producto', v: (c) => <>{c.nombre}<span className="sub">{c.codigo}</span></> },
                        { t: 'Categoría', v: (c) => PRODUCTO[2].ops!.find((o) => o[0] === c.categoria)![1] },
                        { t: 'Disponible', v: (c) => `${c.stock} ${c.unidad.toLowerCase()}`, n: true },
                        { t: 'Precio de lista', v: (c) => soles(c.precio_lista), n: true },
                        { t: 'IGV', v: (c) => (c.afecto_igv ? 'Afecto' : 'Exonerado') },
                      ]
              }
            />
          )}
        </Card>
      )}
    </Pagina>
  )
}
