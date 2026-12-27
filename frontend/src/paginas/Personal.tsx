import { UserPlus } from 'lucide-react'
import { useState } from 'react'
import { api, useDatos, verPdf, type Fila } from '../api'
import { dia, fecha, hoy, legible, mes, momento, num, soles, sumarDias } from '../formato'
import { useSesion } from '../sesion'
import { Adjuntos, Barra, Btn, Card, Dato, Espera, Estado, Nota, opciones, Pagina, ResultadoImportacion, Subir, Tabla, Tabs, Tag, useTab, useUi } from '../ui'

const AREAS: [string, string][] = [['PLANTA', 'Planta'], ['SUPERVISION', 'Supervisión'], ['JEFATURA', 'Jefatura']]

export default function Personal() {
  const { puede } = useSesion()
  const pestanas = ['Asistencia', 'Jefaturas 48 h', 'Permisos', ...(puede('personal.planilla') ? ['Pre-planilla'] : []), 'Contratación', 'Equipo']
  const [tab, setTab] = useTab(pestanas)
  return (
    <Pagina titulo="Personal" texto="Del huellero a la boleta, con las horas extra aprobadas por quien corresponde.">
      <Tabs ops={pestanas} v={tab} onV={setTab} />
      {tab === 'Asistencia' && <Asistencia />}
      {tab === 'Jefaturas 48 h' && <Jefaturas />}
      {tab === 'Permisos' && <Permisos />}
      {tab === 'Pre-planilla' && <Planilla />}
      {tab === 'Contratación' && <Contratacion />}
      {tab === 'Equipo' && <Equipo />}
    </Pagina>
  )
}

function Asistencia() {
  const { puede } = useSesion()
  const { detalle, form } = useUi()
  const [f, setF] = useState(hoy())
  const q = useDatos(`/asistencia?dia=${f}`)
  const aprobar = (x: Fila) =>
    form({
      titulo: `Horas extra de ${x.nombre}`, desc: `El huellero registra ${num(x.extras)} h el ${fecha(f)}.`, inicial: { horas: x.extras_aprobadas ?? x.extras },
      campos: [{ n: 'horas', l: 'Horas que se pagan', t: 'num', todo: true }], accion: 'Aprobar', ok: 'Horas aprobadas',
      enviar: (v) => api.post('/horas', { ...v, empleado_id: x.empleado_id, fecha: f }),
    })
  return (
    <Card
      titulo="Asistencia"
      cuerpo={false}
      sub={q.d?.ultimo_archivo && `Último archivo ${momento(q.d.ultimo_archivo.creado_en)}`}
      accion={
        <>
          <input type="date" className="inp" style={{ height: 36 }} aria-label="Día" value={f} max={hoy()} onChange={(e) => e.target.value && setF(e.target.value)} />
          {puede('personal.importar') && <Subir texto="Importar huellero" g="huellero" ruta="/huellero" acepta=".csv,.txt,.xlsx" alListo={(r) => detalle('Importación del huellero', <ResultadoImportacion r={r} />)} />}
        </>
      }
    >
      <Espera q={q} />
      {q.d && (
        <Tabla
          filas={q.d.filas.map((x: Fila) => ({ ...x, id: x.empleado_id }))}
          cols={[
            { t: 'Persona', v: (x) => <>{x.nombre}<span className="sub">{AREAS.find((a) => a[0] === x.area)![1]}</span></> },
            { t: 'Entrada y salida', v: (x) => (x.permiso ? <Tag c="b">Permiso: {x.permiso}</Tag> : x.entrada ? `${x.entrada} a ${x.salida ?? '—'}` : <Tag c="er">Sin marcación</Tag>) },
            { t: 'Marcaciones', v: (x) => (x.marcaciones ? <Tag c={x.marcaciones === x.esperadas ? 'ok' : 'wa'}>{x.marcaciones} de {x.esperadas}</Tag> : '—') },
            { t: 'Horas', v: (x) => (x.horas ? num(x.horas) : '—'), n: true },
            { t: 'Extra', v: (x) => (x.extras ? <>{num(x.extras)}{x.extras_aprobadas !== null && <span className="sub">Aprobadas {num(x.extras_aprobadas)}</span>}</> : '—'), n: true },
            { t: '', v: (x) => x.extras > 0 && x.puede_aprobar && <Btn chico tipo={x.extras_aprobadas === null ? 'g' : undefined} onClick={() => aprobar(x)}>{x.extras_aprobadas === null ? 'Aprobar' : 'Corregir'}</Btn> },
          ]}
        />
      )}
    </Card>
  )
}

function Jefaturas() {
  const { puede } = useSesion()
  const { form } = useUi()
  const [semana, setSemana] = useState(hoy())
  const q = useDatos(`/jefaturas?semana=${semana}`)
  if (!q.d) return <Espera q={q} />
  const aprobar = (x: Fila) =>
    form({
      titulo: `Compensar a ${x.nombre}`, desc: `Pasó ${num(x.exceso)} h de las 48 semanales.`, inicial: { horas: x.aprobado?.horas ?? x.exceso, bono: x.aprobado?.bono ?? 0 },
      campos: [{ n: 'horas', l: 'Horas reconocidas', t: 'num' }, { n: 'bono', l: 'Bono en soles', t: 'num' }],
      accion: 'Aprobar', ok: 'Compensación aprobada', enviar: (v) => api.post('/horas', { ...v, empleado_id: x.empleado_id, fecha: q.d!.lunes }),
    })
  return (
    <Card
      titulo="Control de jefaturas"
      sub={`Semana del ${dia(q.d.lunes)} al ${dia(sumarDias(q.d.lunes, 6))}`}
      accion={<><Btn chico onClick={() => setSemana(sumarDias(semana, -7))}>Anterior</Btn><Btn chico desactivado={semana >= hoy()} onClick={() => setSemana(sumarDias(semana, 7))}>Siguiente</Btn></>}
    >
      {q.d.personas.map((x: Fila) => (
        <div className="mbar" key={x.empleado_id}>
          <span>{x.nombre}{x.aprobado && <span className="chico"> · aprobado: {num(x.aprobado.horas)} h y {soles(x.aprobado.bono)}</span>}</span>
          <span className="fila"><b className={x.exceso ? 'dn' : ''}>{num(x.horas)} h</b>{x.exceso > 0 && puede('personal.jefaturas') && <Btn chico onClick={() => aprobar(x)}>{x.aprobado ? 'Corregir' : 'Aprobar'}</Btn>}</span>
          <Barra p={(x.horas / 60) * 100} c={x.exceso ? 'var(--er)' : 'var(--ok)'} />
        </div>
      ))}
      <p className="chico">El límite legal es 48 horas por semana.</p>
    </Card>
  )
}

function Permisos() {
  const { form } = useUi()
  const q = useDatos<Fila[]>('/permisos')
  const empleados = useDatos<Fila[]>('/empleados')
  const nuevo = () =>
    form({
      titulo: 'Registrar permiso o vacaciones', inicial: { desde: hoy(), hasta: hoy(), con_goce: true },
      campos: [
        { n: 'empleado_id', l: 'Persona', t: 'sel', ops: opciones((empleados.d ?? []).filter((e) => e.activo)), todo: true },
        { n: 'desde', l: 'Desde', t: 'fecha' },
        { n: 'hasta', l: 'Hasta', t: 'fecha' },
        { n: 'motivo', l: 'Motivo', todo: true },
        { n: 'con_goce', l: 'Con goce de sueldo', t: 'check' },
      ],
      accion: 'Enviar', ok: 'Permiso enviado para aprobar', enviar: (v) => api.post('/permisos', v),
    })
  const decidir = (p: Fila, aprobar: boolean) => api.post(`/permisos/${p.id}/decidir`, { aprobar })
  return (
    <Card titulo="Permisos y vacaciones" sub="Las jefaturas nunca salen juntas" cuerpo={false} accion={<Btn chico tipo="p" onClick={nuevo}>Registrar</Btn>}>
      <Espera q={q} />
      {q.d && (
        <Tabla
          filas={q.d}
          cols={[
            { t: 'Persona', v: (p) => <>{p.empleado}<span className="sub">{p.motivo}{!p.con_goce && ' · sin goce'}</span></> },
            { t: 'Fechas', v: (p) => (p.desde === p.hasta ? fecha(p.desde) : `${dia(p.desde)} al ${fecha(p.hasta)}`) },
            { t: 'Aprueba', v: (p) => p.decidido_por ?? p.aprueba },
            { t: 'Estado', v: (p) => <Estado e={p.estado} /> },
            { t: '', v: (p) => p.estado === 'PENDIENTE' && p.puede_decidir && <span className="fila"><Btn chico tipo="g" onClick={() => decidir(p, true)}>Aprobar</Btn><Btn chico onClick={() => decidir(p, false)}>Rechazar</Btn></span> },
          ]}
        />
      )}
    </Card>
  )
}

function Planilla() {
  const [periodo, setPeriodo] = useState(hoy().slice(8) < '10' ? mes(-1) : mes())
  const q = useDatos(periodo ? `/planilla/${periodo}` : null)
  const t = q.d?.totales
  return (
    <>
      <Nota>Es una pre-planilla: usa las horas y los permisos aprobados. El estudio contable confirma los aportes antes de declarar.</Nota>
      <Card
        titulo="Pre-planilla"
        cuerpo={false}
        accion={
          <>
            <input type="month" className="inp" style={{ height: 36 }} aria-label="Periodo" value={periodo} onChange={(e) => setPeriodo(e.target.value)} />
            <Btn chico onClick={() => verPdf(`/planilla/${periodo}/excel`)}>Excel</Btn>
          </>
        }
      >
        <Espera q={q} />
        {q.d && (
          <Tabla
            filas={q.d.filas.map((x: Fila) => ({ ...x, id: x.empleado_id }))}
            cols={[
              { t: 'Persona', v: (x) => <>{x.nombre} {x.nuevo && <Tag c="b">Ingresó el {dia(x.ingreso)}</Tag>}<span className="sub">{x.puesto}</span></> },
              { t: 'Básico', v: (x) => soles(x.basico), n: true },
              { t: 'Extras y bono', v: (x) => soles(x.extras + x.bono), n: true },
              { t: 'Faltas', v: (x) => soles(x.faltas), n: true },
              { t: 'Aporte', v: (x) => <>{soles(x.aporte)}<span className="sub">{x.pension}</span></>, n: true },
              { t: 'Neto', v: (x) => <b>{soles(x.neto)}</b>, n: true },
              { t: '', v: (x) => <Btn chico onClick={() => verPdf(`/planilla/${periodo}/boleta/${x.empleado_id}`)}>Boleta</Btn> },
            ]}
          />
        )}
        {t && (
          <div className="cb">
            <Dato l="Bruto">{soles(t.bruto)}</Dato>
            <Dato l="Aportes de trabajadores">{soles(t.aporte)}</Dato>
            <Dato l="Neto a pagar">{soles(t.neto)}</Dato>
            <Dato l="EsSalud de la empresa">{soles(t.essalud)}</Dato>
          </div>
        )}
      </Card>
    </>
  )
}

function Contratacion() {
  const { puede } = useSesion()
  const { form, detalle } = useUi()
  const q = useDatos('/contrataciones')
  if (!q.d) return <Espera q={q} />
  const solicitar = () =>
    form({
      titulo: 'Solicitar personal', inicial: { area: 'PLANTA', fecha_ingreso: sumarDias(hoy(), 7) },
      campos: [{ n: 'puesto', l: 'Puesto', todo: true }, { n: 'area', l: 'Área', t: 'sel', ops: AREAS }, { n: 'fecha_ingreso', l: 'Fecha de ingreso', t: 'fecha' }],
      accion: 'Solicitar', ok: 'Solicitud enviada a Gerencia', enviar: (v) => api.post('/contrataciones', v),
    })
  const decidir = (c: Fila) =>
    form({
      titulo: `${c.codigo}: ${c.puesto}`, inicial: { aprobar: 'si', fecha_ingreso: c.fecha_ingreso },
      campos: [
        { n: 'aprobar', l: 'Decisión', t: 'sel', ops: [['si', 'Aprobar'], ['no', 'Rechazar']], todo: true },
        { n: 'sueldo', l: 'Sueldo mensual', t: 'num', si: (v) => v.aprobar === 'si' },
        { n: 'fecha_ingreso', l: 'Fecha de ingreso', t: 'fecha', si: (v) => v.aprobar === 'si' },
      ],
      ok: 'Decisión registrada', enviar: (v) => api.post(`/contrataciones/${c.id}/decidir`, { ...v, aprobar: v.aprobar === 'si' }),
    })
  const avance = (c: Fila) => Object.values(c.checklist).filter(Boolean).length
  return (
    <Card titulo="Contratación" cuerpo={false} accion={puede('contratacion.solicitar') && <Btn chico tipo="p" icono={UserPlus} g="solicitar" onClick={solicitar}>Solicitar personal</Btn>}>
      <Tabla
        filas={q.d.solicitudes}
        vacio="No hay solicitudes."
        cols={[
          { t: 'Puesto', v: (c) => <>{c.puesto}<span className="sub">{c.codigo}{c.nombre && ` · ${c.nombre}`}</span></> },
          { t: 'Ingreso', v: (c) => fecha(c.fecha_ingreso) },
          { t: 'Avance', v: (c) => (['APROBADA', 'COMPLETADA'].includes(c.estado) ? <div style={{ minWidth: 90 }}>{avance(c)} de 5<Barra p={avance(c) * 20} /></div> : '—') },
          { t: 'Estado', v: (c) => <Estado e={c.estado} /> },
          {
            t: '', v: (c) => (
              <>
                {c.estado === 'SOLICITADA' && puede('contratacion.aprobar') && <Btn chico tipo="g" onClick={() => decidir(c)}>Decidir</Btn>}
                {['APROBADA', 'COMPLETADA'].includes(c.estado) && <Btn chico onClick={() => detalle('Contratación', <Expediente id={c.id} />)}>Expediente</Btn>}
              </>
            ),
          },
        ]}
      />
    </Card>
  )
}

function Expediente({ id }: { id: number }) {
  const { puede } = useSesion()
  const { form, toast } = useUi()
  const q = useDatos('/contrataciones')
  const c = q.d?.solicitudes.find((x: Fila) => x.id === id)
  if (!c) return <Espera q={q} />
  const edita = puede('contratacion.gestionar') && c.estado === 'APROBADA'
  const marcar = (k: string) => api.post(`/contrataciones/${id}/avanzar`, { checklist: { [k]: !c.checklist[k] } }).catch((e) => toast(e.message, true))
  return (
    <>
      <div className="fila"><h2 style={{ margin: 0 }}>{c.puesto}</h2><Estado e={c.estado} /></div>
      <div>
        <Dato l="Persona">{c.nombre ?? 'Por definir'}</Dato>
        <Dato l="Documento">{c.documento ?? '—'}</Dato>
        <Dato l="Ingreso">{fecha(c.fecha_ingreso)}</Dato>
        {c.sueldo != null && <Dato l="Sueldo">{soles(c.sueldo)}</Dato>}
      </div>
      {edita && (
        <div>
          <Btn chico onClick={() => form({ titulo: 'Datos de la persona', inicial: c, campos: [{ n: 'nombre', l: 'Nombre completo', todo: true }, { n: 'documento', l: 'DNI o carné de extranjería', todo: true }], enviar: (v) => api.post(`/contrataciones/${id}/avanzar`, { ...v, checklist: {} }) })}>Completar datos</Btn>
        </div>
      )}
      <div>
        {Object.entries(q.d!.pasos as Record<string, string>).map(([k, t]) => (
          <button key={k} className={`chk ${c.checklist[k] ? 'on' : ''}`} style={{ width: '100%', textAlign: 'left' }} disabled={!edita} aria-pressed={!!c.checklist[k]} onClick={() => marcar(k)}>
            <span className="bx">{c.checklist[k] ? '✓' : ''}</span>{t}
          </button>
        ))}
      </div>
      {edita && <Nota>Al completar los cinco pasos, la persona entra sola a la planilla con su fecha de ingreso.</Nota>}
      <h3>Documentos</h3>
      <Adjuntos entidad="contratacion" id={id} tipo="DOCUMENTO" editar={edita} />
    </>
  )
}

function Equipo() {
  const { puede } = useSesion()
  const { form } = useUi()
  const q = useDatos<Fila[]>('/empleados')
  const edita = puede('personal.planilla')
  const editar = (e?: Fila) =>
    form({
      titulo: e ? e.nombre : 'Agregar persona', inicial: e ?? { area: 'PLANTA', pension: 'ONP', pension_pct: 13, ingreso: hoy(), activo: true },
      campos: [
        { n: 'nombre', l: 'Nombre completo', todo: true },
        { n: 'documento', l: 'DNI o carné de extranjería' },
        { n: 'telefono', l: 'Teléfono', op: true },
        { n: 'area', l: 'Área', t: 'sel', ops: AREAS },
        { n: 'puesto', l: 'Puesto' },
        { n: 'sueldo', l: 'Sueldo mensual', t: 'num' },
        { n: 'ingreso', l: 'Fecha de ingreso', t: 'fecha' },
        { n: 'pension', l: 'Pensión', t: 'sel', ops: [['ONP', 'ONP'], ['AFP', 'AFP']] },
        { n: 'pension_pct', l: 'Porcentaje de aporte', t: 'num' },
        { n: 'activo', l: 'Trabaja actualmente', t: 'check' },
      ],
      ok: 'Datos guardados', enviar: (v) => (e ? api.put(`/empleados/${e.id}`, v) : api.post('/empleados', v)),
    })
  return (
    <Card titulo="Equipo" cuerpo={false} accion={edita && <Btn chico tipo="p" onClick={() => editar()}>Agregar persona</Btn>}>
      <Espera q={q} />
      {q.d && (
        <Tabla
          filas={q.d}
          onFila={edita ? editar : undefined}
          cols={[
            { t: 'Persona', v: (e) => <>{e.nombre}<span className="sub">{e.documento}</span></> },
            { t: 'Puesto', v: (e) => <>{e.puesto}<span className="sub">{legible(e.area)}</span></> },
            { t: 'Ingreso', v: (e) => fecha(e.ingreso) },
            ...(edita ? [{ t: 'Sueldo', v: (e: Fila) => soles(e.sueldo), n: true }] : []),
            { t: 'Estado', v: (e) => <Tag c={e.activo ? 'ok' : 'n'}>{e.activo ? 'Activo' : 'Retirado'}</Tag> },
          ]}
        />
      )}
    </Card>
  )
}
