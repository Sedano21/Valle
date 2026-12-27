import { Bell, LogOut, Menu, Search } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { alPerderSesion, api, avisarCambio, useDatos, type Fila } from './api'
import { iniciales, momento } from './formato'
import { ENTRADAS, MENU } from './menu'
import { ListaAlertas } from './alertas'
import { Recorrido, useRecorrido } from './recorrido'
import { ContextoSesion, useSesion } from './sesion'
import { Btn, Nota, ProveedorUi, Resguardo, useUi, Vacio } from './ui'

const PAGINAS = {
  panel: lazy(() => import('./paginas/Panel')),
  tablero: lazy(() => import('./paginas/Tablero')),
  flujos: lazy(() => import('./paginas/Flujos')),
  pedidos: lazy(() => import('./paginas/Pedidos')),
  cotizador: lazy(() => import('./paginas/Cotizador')),
  clientes: lazy(() => import('./paginas/Clientes')),
  compras: lazy(() => import('./paginas/Compras')),
  recepcion: lazy(() => import('./paginas/Recepcion')),
  inventario: lazy(() => import('./paginas/Inventario')),
  envases: lazy(() => import('./paginas/Envases')),
  produccion: lazy(() => import('./paginas/Produccion')),
  calidad: lazy(() => import('./paginas/Calidad')),
  costeo: lazy(() => import('./paginas/Costeo')),
  fichas: lazy(() => import('./paginas/Fichas')),
  mantenimiento: lazy(() => import('./paginas/Mantenimiento')),
  despachos: lazy(() => import('./paginas/Despachos')),
  facturacion: lazy(() => import('./paginas/Facturacion')),
  reclamos: lazy(() => import('./paginas/Reclamos')),
  transportistas: lazy(() => import('./paginas/Transportistas')),
  cobranzas: lazy(() => import('./paginas/Cobranzas')),
  pagos: lazy(() => import('./paginas/Pagos')),
  contabilidad: lazy(() => import('./paginas/Contabilidad')),
  tramites: lazy(() => import('./paginas/Tramites')),
  personal: lazy(() => import('./paginas/Personal')),
  usuarios: lazy(() => import('./paginas/Usuarios')),
  ajustes: lazy(() => import('./paginas/Ajustes')),
}

export function App() {
  const [yo, setYo] = useState<Fila | null | undefined>(undefined)
  const [falla, setFalla] = useState<string | null>(null)
  const cargar = useCallback(() => {
    setFalla(null)
    return api.get('/yo').then(setYo, (e) => (e.estado === 401 ? setYo(null) : setFalla(e.message)))
  }, [])
  useEffect(() => {
    cargar()
    return alPerderSesion(() => setYo(null))
  }, [cargar])
  const sesion = useMemo(
    () => yo && { yo, puede: (p: string) => yo.permisos.includes(p), solo: (r: string) => yo.rol === r && !yo.cubre.length },
    [yo],
  )
  if (falla)
    return (
      <div className="empty">
        <p>{falla}</p>
        <Btn onClick={cargar}>Reintentar</Btn>
      </div>
    )
  if (yo === undefined) return <Vacio>Cargando…</Vacio>
  if (!sesion) return <Entrar listo={cargar} />
  if (sesion.yo.debe_cambiar_clave) return <CambiarClave listo={cargar} />
  return (
    <ContextoSesion.Provider value={sesion}>
      {/* Los diálogos se dibujan dentro de la sesión porque consultan los permisos. */}
      <ProveedorUi>
        <Marco salir={() => api.borrar('/yo/sesion').then(() => setYo(null))} />
      </ProveedorUi>
    </ContextoSesion.Provider>
  )
}

function Portada({ children }: { children: React.ReactNode }) {
  return (
    <div className="login">
      <div className="lgL">
        <div className="blob" style={{ width: 420, height: 420, left: -140, bottom: -160 }} />
        <div className="blob" style={{ width: 260, height: 260, right: -80, top: -60 }} />
        <div className="brand" style={{ padding: 0, position: 'relative' }}>
          <img src="/logo.png" alt="" />
          <div>
            <b>Valle Grande</b>
            <span style={{ color: '#D3C6BC' }}>Sistema de gestión</span>
          </div>
        </div>
        <h2>Del campo andino a la mesa, sin perder un dato.</h2>
        <p>Pedidos, compras, planta, guías, facturas, bancos y personal en un solo lugar.</p>
      </div>
      <div className="lgR">{children}</div>
    </div>
  )
}

function Acceso({ titulo, texto, campos, accion, enviar }: {
  titulo: string
  texto: string
  campos: { n: string; l: string; tipo: string; auto: string }[]
  accion: string
  enviar: (v: Record<string, string>) => Promise<unknown>
}) {
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const mandar = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    setOcupado(true)
    setError('')
    try {
      await enviar(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>)
    } catch (x) {
      setError((x as Error).message)
      setOcupado(false)
    }
  }
  return (
    <Portada>
      <form className="lgBox" onSubmit={mandar}>
        <img src="/logo.png" alt="Valle Grande" style={{ width: 92 }} />
        <div>
          <h1 style={{ margin: 0, fontSize: 28, fontWeight: 600 }}>{titulo}</h1>
          <div className="chico" style={{ marginTop: 6, fontSize: 14 }}>{texto}</div>
        </div>
        {campos.map((c, i) => (
          <div className="fld" key={c.n}>
            <label htmlFor={c.n}>{c.l}</label>
            <input id={c.n} name={c.n} type={c.tipo} className="inp" autoComplete={c.auto} autoCapitalize="none" required autoFocus={!i} minLength={c.auto === 'new-password' ? 10 : undefined} />
          </div>
        ))}
        {error && <Nota c="er">{error}</Nota>}
        <Btn submit tipo="p" desactivado={ocupado}>{ocupado ? 'Un momento…' : accion}</Btn>
      </form>
    </Portada>
  )
}

const Entrar = ({ listo }: { listo: () => Promise<unknown> }) => (
  <Acceso
    titulo="Hola de nuevo"
    texto="Entra con el usuario que te dio Gerencia."
    campos={[
      { n: 'usuario', l: 'Usuario', tipo: 'text', auto: 'username' },
      { n: 'clave', l: 'Contraseña', tipo: 'password', auto: 'current-password' },
    ]}
    accion="Entrar"
    enviar={(v) => api.calcular('/sesion', v).then(listo)}
  />
)

const CambiarClave = ({ listo }: { listo: () => Promise<unknown> }) => (
  <Acceso
    titulo="Crea tu contraseña"
    texto="La que usaste es temporal. Elige una de al menos 10 caracteres que solo conozcas tú."
    campos={[
      { n: 'actual', l: 'Contraseña temporal', tipo: 'password', auto: 'current-password' },
      { n: 'nueva', l: 'Contraseña nueva', tipo: 'password', auto: 'new-password' },
      { n: 'repetir', l: 'Repite la nueva', tipo: 'password', auto: 'new-password' },
    ]}
    accion="Guardar y entrar"
    enviar={async (v) => {
      if (v.nueva !== v.repetir) throw new Error('Las contraseñas nuevas no coinciden')
      await api.calcular('/yo/clave', { actual: v.actual, nueva: v.nueva })
      await listo()
    }}
  />
)

function Marco({ salir }: { salir: () => void }) {
  const { yo, puede } = useSesion()
  const [menu, setMenu] = useState(false)
  const lugar = useLocation()
  const actual = ENTRADAS.find((e) => lugar.pathname.startsWith(`/${e.ruta}`))
  const avisos = useDatos('/avisos')
  const recorrido = useRecorrido()
  const { detalle, form } = useUi()
  useEffect(() => setMenu(false), [lugar.pathname])
  useEffect(() => {
    const t = setInterval(avisos.recargar, 60_000)
    return () => clearInterval(t)
  }, [avisos.recargar])
  const sinLeer = avisos.d?.avisos.filter((a: Fila) => !a.leida).length ?? 0
  const porRuta = useMemo(() => {
    const m: Record<string, number> = {}
    avisos.d?.alertas.forEach((a: Fila) => a.nivel !== 'info' && a.nivel !== 'ok' && (m[a.ruta] = (m[a.ruta] ?? 0) + 1))
    return m
  }, [avisos.d])
  const clave = () =>
    form({
      titulo: 'Cambiar mi contraseña',
      desc: 'Se cerrará tu sesión en los otros dispositivos.',
      campos: [
        { n: 'actual', l: 'Contraseña actual', t: 'clave', todo: true },
        { n: 'nueva', l: 'Contraseña nueva', t: 'clave', todo: true, ayuda: 'Al menos 10 caracteres' },
      ],
      enviar: (v) => api.post('/yo/clave', v),
      ok: 'Contraseña cambiada',
    })
  return (
    <div className="app">
      {menu && <div className="velo solo-movil" onClick={() => setMenu(false)} />}
      <aside className={`lado ${menu ? 'open' : ''}`}>
        <Link to="/panel" className="brand">
          <img src="/logo.png" alt="" />
          <div>
            <b>Valle Grande</b>
            <span>Sistema de gestión</span>
          </div>
        </Link>
        <nav>
          {MENU.map(([grupo, entradas]) => {
            const visibles = entradas.filter((e) => !e.permiso || puede(e.permiso))
            return visibles.length ? (
              <div key={grupo}>
                <div className="grp">{grupo}</div>
                {visibles.map(({ ruta, t, i: I }) => (
                  <NavLink key={ruta} to={`/${ruta}`} className={({ isActive }) => `nav ${isActive ? 'on' : ''}`}>
                    <I className="i" />
                    {t}
                    {!!porRuta[ruta] && <span className="ct">{porRuta[ruta]}</span>}
                  </NavLink>
                ))}
              </div>
            ) : null
          })}
        </nav>
        <div className="me">
          <div className="av" style={{ background: '#8A6A4F' }}>{iniciales(yo.nombre)}</div>
          <div>
            <b>{yo.nombre}</b>
            <span>{yo.rol_nombre}</span>
          </div>
          <button onClick={salir} aria-label="Cerrar sesión" title="Cerrar sesión"><LogOut className="i" /></button>
        </div>
      </aside>
      <main className="centro">
        <header className="barra">
          <button className="ib menu-btn" aria-label="Menú" onClick={() => setMenu(true)}><Menu className="i" /></button>
          <div className="crumb"><b>{actual?.t}</b></div>
          <Buscador />
          <button
            className="ib"
            aria-label={`Avisos, ${sinLeer} sin leer`}
            onClick={() => {
              detalle('Avisos', <Avisos />)
              if (sinLeer) api.post('/avisos/leidos')
            }}
          >
            <Bell className="i" />
            {sinLeer > 0 && <span className="dot pulse" />}
          </button>
          <button className="ib" title="Cambiar contraseña" aria-label="Mi cuenta" onClick={clave}>
            <span className="disp" style={{ fontWeight: 600, fontSize: 13 }}>{iniciales(yo.nombre)}</span>
          </button>
        </header>
        <section className="vista" key={lugar.pathname}>
          {yo.cubre.length > 0 && <div style={{ marginBottom: 12 }}><Nota c="wa">Estás cubriendo vacaciones: hasta que termine el periodo tienes también esos permisos.</Nota></div>}
          <Resguardo>
          <Suspense fallback={<Vacio>Cargando…</Vacio>}>
            <Routes>
              {ENTRADAS.map((e) => {
                const P = PAGINAS[e.ruta as keyof typeof PAGINAS]
                return <Route key={e.ruta} path={`/${e.ruta}`} element={!e.permiso || puede(e.permiso) ? <P /> : <SinPermiso />} />
              })}
              <Route path="*" element={<Navigate to="/panel" replace />} />
            </Routes>
          </Suspense>
          </Resguardo>
        </section>
      </main>
      <Recorrido {...recorrido} />
    </div>
  )
}

const SinPermiso = () => <Vacio>Tu perfil no usa esta pantalla. Si la necesitas, pídele acceso a Gerencia.</Vacio>

function Avisos() {
  const { d } = useDatos('/avisos')
  const { cerrar } = useUi()
  const ir = useNavigate()
  if (!d) return <Vacio>Cargando…</Vacio>
  return (
    <>
      <h3>Requiere atención</h3>
      <ListaAlertas alertas={d.alertas} alIr={cerrar} />
      <h3>Últimos avisos</h3>
      <div className="alist" style={{ padding: 0 }}>
        {d.avisos.map((a: Fila) => (
          <button key={a.id} className="al" onClick={() => { cerrar(); ir(`/${a.ruta}`) }}>
            <div>
              <b>{a.titulo}</b>
              <span>{a.detalle}</span>
            </div>
            <span className="tm">{momento(a.momento)}</span>
          </button>
        ))}
        {!d.avisos.length && <Vacio>Nada nuevo.</Vacio>}
      </div>
    </>
  )
}

function Buscador() {
  const [q, setQ] = useState('')
  const [abre, setAbre] = useState(false)
  const [r, setR] = useState<Fila[] | null>(null)
  const ir = useNavigate()
  useEffect(() => {
    if (q.trim().length < 2) return setR(null)
    let vigente = true
    const t = setTimeout(() => api.get(`/buscar?q=${encodeURIComponent(q)}`).then((x) => vigente && setR(x), () => vigente && setR([])), 250)
    return () => {
      vigente = false
      clearTimeout(t)
    }
  }, [q])
  const cerrar = () => {
    setQ('')
    setR(null)
    setAbre(false)
  }
  return (
    <div className={`buscar ${abre ? 'abre' : ''}`} onKeyDown={(e) => e.key === 'Escape' && cerrar()}>
      <button className="ib solo-movil" aria-label="Buscar" onClick={() => setAbre(true)}><Search className="i" /></button>
      <label className="search">
        <Search className="i" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar lote, cliente, OC, factura…" aria-label="Buscar" />
        {(q || abre) && <button onClick={cerrar} className="chico">Cerrar</button>}
      </label>
      {r && (
        <div className="res">
          {r.map((x) => (
            <button
              key={`${x.tipo}${x.id}`}
              className="al"
              onClick={() => {
                cerrar()
                avisarCambio()
                ir(`/${x.ruta}?id=${x.id}`)
              }}
            >
              <div>
                <b>{x.titulo}</b>
                <span>{x.tipo} · {x.detalle}</span>
              </div>
            </button>
          ))}
          {!r.length && <Vacio>Sin resultados para «{q}».</Vacio>}
        </div>
      )}
    </div>
  )
}
