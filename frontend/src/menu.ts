import {
  BarChart3, Bell, Boxes, Building2, Calculator, Coins, Factory, FileText, FlaskConical, Home, IdCard, Inbox, Landmark, Package, Receipt, Route, Settings,
  ShieldCheck, ShoppingCart, Tags, Truck, Undo2, Users, Wallet, Wrench, type LucideIcon,
} from 'lucide-react'

export type Entrada = { ruta: string; t: string; i: LucideIcon; permiso?: string }
export const MENU: [string, Entrada[]][] = [
  ['Inicio', [
    { ruta: 'panel', t: 'Panel', i: Home },
    { ruta: 'tablero', t: 'Tablero gerencial', i: BarChart3, permiso: 'tablero.ver' },
    { ruta: 'flujos', t: 'Flujos de trabajo', i: Route },
  ]],
  ['Comercial', [
    { ruta: 'pedidos', t: 'Pedidos', i: ShoppingCart, permiso: 'pedidos.ver' },
    { ruta: 'cotizador', t: 'Cotizador', i: Calculator, permiso: 'cotizador.ver' },
    { ruta: 'clientes', t: 'Clientes', i: Building2, permiso: 'clientes.ver' },
  ]],
  ['Compras y almacén', [
    { ruta: 'compras', t: 'Órdenes de compra', i: Tags, permiso: 'compras.ver' },
    { ruta: 'recepcion', t: 'Recepción', i: Inbox, permiso: 'recepcion.ver' },
    { ruta: 'inventario', t: 'Inventario', i: Boxes, permiso: 'inventario.ver' },
    { ruta: 'envases', t: 'Stock mínimo', i: Bell, permiso: 'compras.ver' },
  ]],
  ['Planta', [
    { ruta: 'produccion', t: 'Producción', i: Factory, permiso: 'produccion.ver' },
    { ruta: 'calidad', t: 'Calidad y fumigación', i: FlaskConical, permiso: 'calidad.ver' },
    { ruta: 'costeo', t: 'Costeo', i: Coins, permiso: 'costeo.ver' },
    { ruta: 'fichas', t: 'Fichas de maquinaria', i: FileText, permiso: 'fichas.ver' },
    { ruta: 'mantenimiento', t: 'Mantenimiento', i: Wrench, permiso: 'mantenimiento.ver' },
  ]],
  ['Ventas y documentos', [
    { ruta: 'despachos', t: 'Despachos y guías', i: Truck, permiso: 'despachos.ver' },
    { ruta: 'facturacion', t: 'Facturación', i: Receipt, permiso: 'facturacion.ver' },
    { ruta: 'reclamos', t: 'Reclamos y merma', i: Undo2, permiso: 'reclamos.ver' },
    { ruta: 'transportistas', t: 'Transportistas', i: Package, permiso: 'despachos.ver' },
  ]],
  ['Finanzas', [
    { ruta: 'cobranzas', t: 'Cobranzas y bancos', i: Landmark, permiso: 'cobranzas.ver' },
    { ruta: 'pagos', t: 'Planilla de pagos', i: Wallet, permiso: 'pagos.ver' },
    { ruta: 'contabilidad', t: 'Cierre contable', i: FileText, permiso: 'contabilidad.ver' },
    { ruta: 'tramites', t: 'Trámites', i: IdCard, permiso: 'tramites.ver' },
  ]],
  ['Personas y sistema', [
    { ruta: 'personal', t: 'Personal', i: Users, permiso: 'personal.ver' },
    { ruta: 'usuarios', t: 'Usuarios y auditoría', i: ShieldCheck, permiso: 'usuarios.admin' },
    { ruta: 'ajustes', t: 'Ajustes', i: Settings, permiso: 'usuarios.admin' },
  ]],
]
export const ENTRADAS = MENU.flatMap(([, e]) => e)
