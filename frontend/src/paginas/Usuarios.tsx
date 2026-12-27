import { UserPlus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, useDatos, type Fila } from '../api'
import { fecha, hoy, legible, momento, sumarDias } from '../formato'
import { Btn, Card, Espera, Nota, opciones, Pagina, Tabla, Tabs, Tag, useTab, useUi } from '../ui'

const PESTANAS = ['Usuarios', 'Cobertura', 'Auditoría', 'Permisos']
const CANALES: [string, string][] = [['PANTALLA', 'Solo en el sistema'], ['CORREO', 'También por correo'], ['WHATSAPP', 'También por WhatsApp']]

export default function Usuarios() {
  const [tab, setTab] = useTab(PESTANAS)
  const q = useDatos('/usuarios')
  return (
    <Pagina titulo="Usuarios y auditoría" texto="Cada persona con su propia cuenta. Los operarios no necesitan acceso.">
      <Tabs ops={PESTANAS} v={tab} onV={setTab} />
      <Espera q={q} />
      {q.d && tab === 'Usuarios' && <Lista d={q.d} />}
      {q.d && tab === 'Cobertura' && <Cobertura usuarios={q.d.usuarios} />}
      {tab === 'Auditoría' && <Auditoria />}
      {q.d && tab === 'Permisos' && <Matriz d={q.d} />}
    </Pagina>
  )
}

function Lista({ d }: { d: Fila }) {
  const { form } = useUi()
  const roles = Object.entries(d.roles as Record<string, string>)
  const editar = (u?: Fila) =>
    form({
      titulo: u ? u.nombre : 'Nuevo usuario', desc: u ? undefined : 'Tendrá que cambiar la contraseña la primera vez que entre.', inicial: u ?? { canal_avisos: 'PANTALLA' },
      campos: [
        { n: 'nombre', l: 'Nombre' },
        { n: 'usuario', l: 'Usuario', si: () => !u, ayuda: 'Minúsculas, sin espacios' },
        { n: 'rol', l: 'Perfil', t: 'sel', ops: roles },
        { n: 'canal_avisos', l: 'Avisos', t: 'sel', ops: CANALES },
        { n: 'correo', l: 'Correo', op: true },
        { n: 'telefono', l: 'Teléfono', op: true, ayuda: 'Con código de país para WhatsApp: 51…' },
        { n: 'clave', l: u ? 'Nueva contraseña temporal' : 'Contraseña temporal', t: 'clave', op: !!u, ayuda: 'Mínimo 10 caracteres' },
        { n: 'activo', l: 'Puede entrar', t: 'check', si: () => !!u },
      ],
      ok: 'Usuario guardado', enviar: (v) => (u ? api.patch(`/usuarios/${u.id}`, v) : api.post('/usuarios', v)),
    })
  return (
    <Card titulo="Usuarios" cuerpo={false} accion={<Btn chico tipo="p" icono={UserPlus} onClick={() => editar()}>Agregar</Btn>}>
      <Tabla
        filas={d.usuarios}
        onFila={editar}
        cols={[
          { t: 'Nombre', v: (u) => <>{u.nombre}<span className="sub">{u.usuario}</span></> },
          { t: 'Perfil', v: (u) => u.rol_nombre },
          { t: 'Avisos', v: (u) => CANALES.find((c) => c[0] === u.canal_avisos)![1] },
          { t: 'Estado', v: (u) => <Tag c={!u.activo ? 'n' : u.debe_cambiar_clave ? 'wa' : 'ok'}>{!u.activo ? 'Sin acceso' : u.debe_cambiar_clave ? 'Contraseña temporal' : 'Activo'}</Tag> },
        ]}
      />
    </Card>
  )
}

function Cobertura({ usuarios }: { usuarios: Fila[] }) {
  const { form, confirmar } = useUi()
  const q = useDatos<Fila[]>('/coberturas')
  const activos = usuarios.filter((u) => u.activo)
  const nueva = () =>
    form({
      titulo: 'Registrar vacaciones', desc: 'El reemplazo recibe los permisos del titular solo en esas fechas.', inicial: { desde: hoy(), hasta: sumarDias(hoy(), 7) },
      campos: [
        { n: 'titular_id', l: 'Quién sale', t: 'sel', ops: opciones(activos) },
        { n: 'reemplazo_id', l: 'Quién cubre', t: 'sel', ops: opciones(activos) },
        { n: 'desde', l: 'Desde', t: 'fecha' },
        { n: 'hasta', l: 'Hasta', t: 'fecha' },
        { n: 'nota', l: 'Nota', t: 'area', op: true },
      ],
      ok: 'Cobertura registrada', enviar: (v) => api.post('/coberturas', v),
    })
  return (
    <>
      <Nota>Producción y Administración nunca pueden salir a la vez. El sistema lo impide al registrar.</Nota>
      <Card titulo="Cobertura de vacaciones" cuerpo={false} accion={<Btn chico tipo="p" onClick={nueva}>Registrar vacaciones</Btn>}>
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={q.d}
            vacio="No hay vacaciones registradas."
            cols={[
              { t: 'Sale', v: (c) => <>{c.titular}<span className="sub">{c.titular_rol}</span></> },
              { t: 'Cubre', v: (c) => c.reemplazo },
              { t: 'Fechas', v: (c) => `${fecha(c.desde)} al ${fecha(c.hasta)}` },
              { t: 'Estado', v: (c) => <Tag c={c.activa ? 'ok' : 'n'}>{c.activa ? 'Vigente' : c.desde > hoy() ? 'Programada' : 'Terminada'}</Tag> },
              { t: '', v: (c) => c.hasta >= hoy() && <Btn chico onClick={async () => { if (await confirmar('Quitar cobertura', `${c.reemplazo} perderá los permisos de ${c.titular}.`, 'Quitar')) await api.borrar(`/coberturas/${c.id}`) }}>Quitar</Btn> },
            ]}
          />
        )}
      </Card>
    </>
  )
}

function Auditoria() {
  const [texto, setTexto] = useState('')
  const [buscado, setBuscado] = useState('')
  const [mas, setMas] = useState<Fila[]>([])
  const [fin, setFin] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => { setBuscado(texto.trim()); setMas([]); setFin(false) }, 300)
    return () => clearTimeout(t)
  }, [texto])
  const ruta = `/auditoria?q=${encodeURIComponent(buscado)}`
  const q = useDatos<Fila[]>(ruta)
  const filas = [...(q.d ?? []), ...mas]
  return (
    <Card titulo="Auditoría" sub="Nadie puede editarla ni borrarla" cuerpo={false} accion={<input className="inp" style={{ height: 36 }} placeholder="Buscar" aria-label="Buscar en la auditoría" value={texto} onChange={(e) => setTexto(e.target.value)} />}>
      <Espera q={q} />
      {q.d && (
        <>
          <Tabla
            key={filas.length}
            tope={filas.length}
            filas={filas}
            cols={[
              { t: 'Cuándo', v: (a) => momento(a.momento) },
              { t: 'Quién', v: (a) => a.usuario },
              { t: 'Qué hizo', v: (a) => <>{a.accion} <b>{a.referencia}</b></> },
              {
                t: 'Detalle', v: (a) => a.detalle && (
                  <details><summary className="chico">Ver</summary>{Object.entries(a.detalle).map(([k, v]) => <span className="sub" key={k}>{legible(k)}: {typeof v === 'object' ? JSON.stringify(v) : String(v)}</span>)}</details>
                ),
              },
            ]}
          />
          {q.d.length === 60 && !fin && (
            <div style={{ textAlign: 'center', padding: 12 }}>
              <Btn chico onClick={async () => { const r = await api.get(`${ruta}&antes=${filas[filas.length - 1].id}`); setMas([...mas, ...r]); setFin(r.length < 60) }}>Ver anteriores</Btn>
            </div>
          )}
        </>
      )}
    </Card>
  )
}

function Matriz({ d }: { d: Fila }) {
  const roles = Object.entries(d.roles as Record<string, string>)
  return (
    <Card titulo="Qué puede hacer cada perfil" cuerpo={false}>
      <Tabla
        tope={200}
        filas={d.matriz.map((m: Fila) => ({ ...m, id: m.permiso }))}
        cols={[
          { t: 'Permiso', v: (m) => { const [a, b] = m.permiso.split('.'); return <>{legible(a)}<span className="sub">{legible(b)}</span></> } },
          ...roles.map(([k, t]) => ({ t, v: (m: Fila) => (m.roles.includes(k) ? <Tag c="ok">Sí</Tag> : <span className="chico">No</span>) })),
        ]}
      />
    </Card>
  )
}
