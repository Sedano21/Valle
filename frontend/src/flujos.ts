/** Los 22 procesos validados con cada área. Cada paso dice quién lo hace, en qué pantalla y qué parte resaltar. */
export type Carril = 'gerencia' | 'produccion' | 'supervision' | 'administracion' | 'ventas' | 'contadora' | 'sistema' | 'externo'
export type Paso = {
  c: Carril
  col: number
  t: string
  tipo?: 'decision' | 'auto' | 'fin'
  ruta: string // pantalla, con ?tab=… si hace falta
  g?: string // marca data-g del elemento que se resalta
  d: string
}
export type Flujo = { codigo: string; area: 'Gerencia' | 'Planta' | 'Administración'; titulo: string; req: string[]; logra: string[]; pasos: Paso[] }

export const CARRILES: Record<Carril, { t: string; rol?: string }> = {
  gerencia: { t: 'Gerencia y comercial', rol: 'GERENCIA' },
  produccion: { t: 'Producción y calidad', rol: 'PRODUCCION' },
  supervision: { t: 'Supervisión de planta', rol: 'SUPERVISION' },
  administracion: { t: 'Administración y finanzas', rol: 'ADMINISTRACION' },
  ventas: { t: 'Ventas Lima', rol: 'VENTAS_LIMA' },
  contadora: { t: 'Contabilidad externa' },
  sistema: { t: 'Sistema' },
  externo: { t: 'Cliente, proveedor o banco' },
}

export const FLUJOS: Flujo[] = [
  {
    codigo: 'G1', area: 'Gerencia', titulo: 'Cotización, precios y toma de pedidos', req: ['COM-01', 'COM-02', 'COM-03', 'COM-04'],
    logra: ['Cotización con costo fijo y crédito, lista para copiar', 'Un solo registro de pedidos, con stock a la vista', 'Ventas directas y notas de pedido también quedan registradas'],
    pasos: [
      { c: 'gerencia', col: 0, t: 'El cliente pide precio', ruta: 'cotizador', g: 'calcular-precio', d: 'El costo de producción viene de planta. Gerencia solo ajusta el costo fijo y el margen.' },
      { c: 'produccion', col: 0, t: 'Costo de producción', tipo: 'auto', ruta: 'costeo', g: 'costo-por-producto', d: 'Si sube la materia prima, el precio se vuelve a calcular.' },
      { c: 'gerencia', col: 1, t: 'Precio al contado y al crédito', ruta: 'cotizador', g: 'precio-de-hoy', d: 'Se copia el resumen y se envía al cliente.' },
      { c: 'ventas', col: 2, t: 'Pedido de Lima desde el celular', ruta: 'pedidos', g: 'nuevo-pedido', d: 'Ventas Lima registra el pedido directamente, sin mandar capturas.' },
      { c: 'gerencia', col: 2, t: 'Registrar el pedido', ruta: 'pedidos', g: 'nuevo-pedido', d: 'Cliente, producto, cantidad y fecha. El stock libre aparece al instante.' },
      { c: 'sistema', col: 3, t: 'Aviso a Producción y Administración', tipo: 'auto', ruta: 'panel', g: 'requiere-atencion', d: 'Cada área ve el pedido en su propia lista de pendientes.' },
      { c: 'gerencia', col: 4, t: 'Venta directa o nota de pedido', ruta: 'pedidos', g: 'venta-directa', d: 'Lo que no pasa por planta igual deja su cobro y su pago registrados.' },
    ],
  },
  {
    codigo: 'G2', area: 'Gerencia', titulo: 'Compras de materia prima, envases y almacén externo', req: ['ADM-01', 'PRO-01', 'PRO-02', 'PRO-03'],
    logra: ['Toda compra parte de una orden', 'Lo que llega fuera de horario queda en cuarentena', 'Cada traslado del almacén externo avisa a planta'],
    pasos: [
      { c: 'produccion', col: 0, t: 'Requerimiento de materiales', ruta: 'produccion?tab=faltantes', g: 'lo-que-piden-las-ordenes-abiertas', d: 'Las órdenes de producción calculan lo que falta y se pide con un botón.' },
      { c: 'sistema', col: 0, t: 'Alerta de stock mínimo', tipo: 'auto', ruta: 'envases', g: 'envases', d: 'Los envases avisan por porcentaje y la materia prima por días de consumo.' },
      { c: 'gerencia', col: 1, t: 'Emitir la orden de compra', ruta: 'compras', g: 'nueva-oc', d: 'Si el precio sube, Producción recibe el aviso para revisar el costeo.' },
      { c: 'gerencia', col: 2, t: 'Recibir fuera de horario', ruta: 'recepcion', g: 'recibir', d: 'Se registra desde el celular, con la fecha y la hora automáticas.' },
      { c: 'sistema', col: 2, t: 'Entra en cuarentena', tipo: 'auto', ruta: 'recepcion', g: 'ingresos', d: 'Producción no puede usarlo hasta el muestreo.' },
      { c: 'produccion', col: 3, t: 'Muestrear y liberar', ruta: 'recepcion', g: 'ingresos', d: 'Si cumple los límites, se crea el lote y empieza la fumigación.' },
      { c: 'administracion', col: 4, t: 'Validación de tres vías', ruta: 'compras', g: 'ordenes', d: 'La orden, el ingreso y la factura se comparan solos.' },
      { c: 'gerencia', col: 4, t: 'Traslado a planta', ruta: 'inventario', g: 'trasladar', d: 'Producción recibe el aviso al instante.' },
    ],
  },
  {
    codigo: 'G3', area: 'Gerencia', titulo: 'Transporte, despachos y reclamos', req: ['ADM-02', 'ADM-04', 'PRO-10'],
    logra: ['Un solo maestro de transportistas', 'Historial de citas y sus cambios', 'Un reclamo lo ven tres áreas a la vez'],
    pasos: [
      { c: 'gerencia', col: 0, t: 'Elegir el transportista', ruta: 'transportistas', g: 'maestro-de-transportistas', d: 'Tarifa por kilo, tonelaje, carrocería y si puede entrar al centro de distribución.' },
      { c: 'produccion', col: 1, t: 'Cantidades cargadas', ruta: 'despachos', g: 'despachos', d: 'Producción escribe lo que de verdad subió al camión.' },
      { c: 'sistema', col: 2, t: 'Valida el vehículo', tipo: 'auto', ruta: 'despachos', g: 'despachos', d: 'Si el camión no está habilitado o no aguanta el peso, no deja asignarlo.' },
      { c: 'administracion', col: 3, t: 'Guías y factura', ruta: 'despachos', g: 'despachos', d: 'Salen de la misma carga, sin volver a pedir datos.' },
      { c: 'gerencia', col: 4, t: 'Reclamo del cliente', ruta: 'reclamos', g: 'nuevo-reclamo', d: 'Se registra con su lote y se descuenta con una nota de crédito.' },
      { c: 'sistema', col: 5, t: 'Aviso a las tres áreas', tipo: 'auto', ruta: 'reclamos', g: 'historial-de-reclamos', d: 'Producción, Gerencia y Administración lo ven al mismo tiempo.' },
    ],
  },
  {
    codigo: 'G4', area: 'Gerencia', titulo: 'Liquidez, pagos y cobranza', req: ['COM-05', 'ADM-05', 'ADM-06'],
    logra: ['Alertas del día en un solo lugar', 'Pagos ordenados por prioridad', 'Cada pago con su número de operación auditable'],
    pasos: [
      { c: 'sistema', col: 0, t: 'Resumen de las 8:30', tipo: 'auto', ruta: 'panel', g: 'requiere-atencion', d: 'Pagos urgentes, clientes en mora y stock quieto en un vistazo.' },
      { c: 'administracion', col: 1, t: 'Propone la planilla de pagos', ruta: 'pagos', g: 'pagos-de-la-semana', d: 'Se arma sola con lo que vence, junto a la caja disponible.' },
      { c: 'gerencia', col: 2, t: 'Aprueba o ajusta', ruta: 'pagos', g: 'pagos-de-la-semana', d: 'Cambia montos o posterga pagos antes de aprobar.' },
      { c: 'administracion', col: 3, t: 'Ejecuta los pagos', ruta: 'pagos', g: 'pagos-de-la-semana', d: 'Cada pago se registra con el número de operación del banco.' },
      { c: 'sistema', col: 3, t: 'Cobranza crítica', tipo: 'auto', ruta: 'cobranzas', g: 'cuentas-por-cobrar', d: 'Los clientes vencidos suben solos en la lista.' },
      { c: 'gerencia', col: 4, t: 'Punto de equilibrio', tipo: 'fin', ruta: 'tablero', g: 'punto-de-equilibrio', d: 'Cuánto falta vender para cubrir el mes.' },
    ],
  },
  {
    codigo: 'G5', area: 'Gerencia', titulo: 'Personal, jefaturas y cobertura', req: ['ADM-07', 'TEC-03', 'PRO-09'],
    logra: ['Control de 48 horas de jefaturas', 'Fichas de máquina para cubrir vacaciones', 'Producción y Administración nunca salen a la vez'],
    pasos: [
      { c: 'administracion', col: 0, t: 'Importar el huellero', ruta: 'personal', g: 'asistencia', d: 'Se guarda siempre el archivo original y no se duplican marcaciones.' },
      { c: 'sistema', col: 1, t: 'Calcula 48 horas y extras', tipo: 'auto', ruta: 'personal?tab=jefaturas-48-h', g: 'control-de-jefaturas', d: 'Marca a quien pasa el límite semanal.' },
      { c: 'gerencia', col: 2, t: 'Aprueba horas y bonos de jefaturas', ruta: 'personal?tab=jefaturas-48-h', g: 'control-de-jefaturas', d: 'Gerencia aprueba jefaturas y Producción aprueba planta.' },
      { c: 'produccion', col: 2, t: 'Aprueba permisos de planta', ruta: 'personal?tab=permisos', g: 'permisos-y-vacaciones', d: 'También desde el celular.' },
      { c: 'sistema', col: 3, t: 'Valida las vacaciones', tipo: 'auto', ruta: 'usuarios?tab=cobertura', g: 'cobertura-de-vacaciones', d: 'Impide que las dos jefaturas salgan juntas y da los permisos al reemplazo.' },
      { c: 'supervision', col: 4, t: 'Opera con las fichas', tipo: 'fin', ruta: 'fichas', g: 'fichas', d: 'Los parámetros de cada producto están a la mano.' },
    ],
  },
  {
    codigo: 'G6', area: 'Gerencia', titulo: 'Mapa maestro de gerencia', req: ['COM-05', 'COM-06', 'TEC-01'],
    logra: ['Ventas, margen y cuotas en un tablero', 'Toda la empresa en un solo lugar', 'Resumen en PDF para la reunión'],
    pasos: [
      { c: 'sistema', col: 0, t: 'Consolida el mes', tipo: 'auto', ruta: 'tablero', g: 'ventas-y-cobros', d: 'Ventas, cobros y costos sin armar Excel.' },
      { c: 'gerencia', col: 1, t: 'Revisa las metas', ruta: 'tablero', g: 'punto-de-equilibrio', d: 'Cuánto falta para el equilibrio y para la meta.' },
      { c: 'gerencia', col: 2, t: 'Margen por producto y cliente', ruta: 'tablero', g: 'productos', d: 'Qué deja más y qué conviene revisar.' },
      { c: 'gerencia', col: 3, t: 'Cuotas de préstamos', ruta: 'tablero', g: 'prestamos', d: 'Cuánto se paga al mes y cuándo termina cada uno.' },
      { c: 'gerencia', col: 4, t: 'Resumen para la reunión', tipo: 'fin', ruta: 'tablero', g: 'exportar', d: 'Se exporta en PDF.' },
    ],
  },
  {
    codigo: 'D1', area: 'Planta', titulo: 'Pedidos, planificación y programación', req: ['COM-02', 'PRO-05'],
    logra: ['Órdenes de producción por línea', 'Horas libres a la vista para responder fechas', 'Los pedidos de Lima entran directo'],
    pasos: [
      { c: 'ventas', col: 0, t: 'Pedido de Lima', ruta: 'pedidos', g: 'nuevo-pedido', d: 'Desde el celular.' },
      { c: 'gerencia', col: 0, t: 'Pedido de cuentas grandes', ruta: 'pedidos', g: 'nuevo-pedido', d: 'Con la orden de compra y la fecha del cliente.' },
      { c: 'produccion', col: 1, t: 'Confirma la fecha', ruta: 'pedidos', g: 'lista-de-pedidos', d: 'Abre el pedido y confirma la fecha según las horas libres.' },
      { c: 'produccion', col: 2, t: 'Programa la orden', ruta: 'produccion', g: 'nueva-op', d: 'Selección, harinas, hojuelas o envasado, con sus pasos cargados.' },
      { c: 'supervision', col: 3, t: 'Plan del día', tipo: 'fin', ruta: 'produccion', g: 'plan-de-la-semana', d: 'Qué toca hoy y cuánta capacidad queda.' },
    ],
  },
  {
    codigo: 'D2', area: 'Planta', titulo: 'Abastecimiento, recepción y fumigación', req: ['PRO-03', 'PRO-04', 'ADM-01'],
    logra: ['Código de lote automático', 'El tiempo de fumigación corre solo', 'Nada se usa sin muestreo'],
    pasos: [
      { c: 'gerencia', col: 0, t: 'Recibe la materia prima', ruta: 'recepcion', g: 'por-llegar', d: 'Siempre con su orden de compra.' },
      { c: 'supervision', col: 1, t: 'Muestreo', ruta: 'recepcion', g: 'ingresos', d: 'Humedad, dañados, impurezas e infestado contra los límites.' },
      { c: 'produccion', col: 2, t: '¿Es conforme?', tipo: 'decision', ruta: 'recepcion', g: 'ingresos', d: 'Se libera o se rechaza. Si se rechaza, el proveedor recoge o paga el flete.' },
      { c: 'sistema', col: 3, t: 'Genera el lote', tipo: 'auto', ruta: 'inventario', g: 'existencias', d: 'Con el código sin errores y en orden de llegada.' },
      { c: 'sistema', col: 4, t: 'Tiempo de fumigación', tipo: 'auto', ruta: 'calidad', g: 'fumigaciones-en-curso', d: 'Avisa al cumplir la exposición y la ventilación.' },
      { c: 'produccion', col: 5, t: 'Certificado firmado', tipo: 'fin', ruta: 'calidad', g: 'certificados-y-constancias', d: 'Queda firmado con usuario, fecha y hora.' },
    ],
  },
  {
    codigo: 'D3', area: 'Planta', titulo: 'Selección, envasado y rendimientos', req: ['PRO-07', 'PRO-05'],
    logra: ['Registro simple por persona y lote', 'Kilos por hora automáticos', 'Promedio por lote al instante'],
    pasos: [
      { c: 'supervision', col: 0, t: 'Registra el trabajo', ruta: 'produccion?tab=rendimientos', g: 'registros', d: 'Persona, horas, actividad, lote y kilos.' },
      { c: 'sistema', col: 1, t: 'Calcula kilos por hora', tipo: 'auto', ruta: 'produccion?tab=rendimientos', g: 'kg-por-hora', d: 'Por persona y por lote.' },
      { c: 'produccion', col: 2, t: 'Revisa el rendimiento', ruta: 'produccion?tab=rendimientos', g: 'promedio-por-lote', d: 'Detecta caídas a tiempo.' },
      { c: 'supervision', col: 3, t: 'Envasado codificado', tipo: 'fin', ruta: 'produccion', g: 'plan-de-la-semana', d: 'La orden pide codificar antes de envasar.' },
    ],
  },
  {
    codigo: 'D4', area: 'Planta', titulo: 'Líneas de harinas y hojuelas', req: ['PRO-05', 'PRO-06', 'PRO-09'],
    logra: ['Balance de masa con salidas variables', 'Kárdex de recuperables', 'Ficha por producto'],
    pasos: [
      { c: 'supervision', col: 0, t: 'Consulta la ficha', ruta: 'fichas', g: 'fichas', d: 'Malla, velocidad, tostado y enfriado.' },
      { c: 'supervision', col: 1, t: 'Tostado, molienda y enfriado', ruta: 'produccion', g: 'plan-de-la-semana', d: 'Cada paso se registra y el enfriado bloquea el siguiente hasta cumplir su tiempo.' },
      { c: 'produccion', col: 2, t: 'Balance de masa', ruta: 'produccion?tab=balance-de-masa', g: 'balance-por-orden', d: 'Lo que entró contra producto, recuperables y merma.' },
      { c: 'sistema', col: 3, t: 'Rendimiento', tipo: 'fin', ruta: 'produccion?tab=balance-de-masa', g: 'rendimiento-por-proveedor', d: 'Calculado con datos reales, sin porcentajes fijos.' },
    ],
  },
  {
    codigo: 'D5', area: 'Planta', titulo: 'Despacho, documentación y entrega', req: ['ADM-02', 'ADM-04', 'TEC-04'],
    logra: ['Las cantidades finales salen de planta', 'Doble guía automática cuando el cliente la pide', 'La factura se bloquea si falta un dato'],
    pasos: [
      { c: 'produccion', col: 0, t: 'Registra la carga', ruta: 'despachos', g: 'despachos', d: 'Cantidades finales por lote.' },
      { c: 'administracion', col: 1, t: 'Valida cliente y datos', ruta: 'despachos', g: 'despachos', d: 'Cantidades, transportista y cita.' },
      { c: 'sistema', col: 2, t: 'Guías electrónicas', tipo: 'auto', ruta: 'despachos', g: 'despachos', d: 'De planta al almacén de tránsito y de ahí al cliente.' },
      { c: 'sistema', col: 3, t: '¿Falta la OC o el lote?', tipo: 'decision', ruta: 'despachos', g: 'despachos', d: 'Las guías salen, pero la factura espera hasta completar el dato.' },
      { c: 'administracion', col: 4, t: 'Factura aceptada', tipo: 'fin', ruta: 'facturacion', g: 'comprobantes', d: 'Con el estado de SUNAT a la vista.' },
    ],
  },
  {
    codigo: 'D6', area: 'Planta', titulo: 'Devoluciones y merma', req: ['PRO-10', 'PRO-06'],
    logra: ['Historial de devoluciones con su descuento', 'La merma tiene salida y retorno controlados'],
    pasos: [
      { c: 'gerencia', col: 0, t: 'El cliente devuelve', ruta: 'reclamos', g: 'nuevo-reclamo', d: 'Motivo, lote y cantidad.' },
      { c: 'produccion', col: 1, t: 'Inspecciona y decide', tipo: 'decision', ruta: 'reclamos', g: 'historial-de-reclamos', d: 'Reproceso, merma, lavado o reposición.' },
      { c: 'sistema', col: 2, t: 'Ajusta el kárdex', tipo: 'auto', ruta: 'inventario', g: 'existencias', d: 'Lo recuperado entra a su propio producto.' },
      { c: 'administracion', col: 3, t: 'Nota de crédito', tipo: 'fin', ruta: 'facturacion', g: 'nueva-nota', d: 'Descuenta el saldo de una factura pendiente.' },
    ],
  },
  {
    codigo: 'D7', area: 'Planta', titulo: 'Calidad, mantenimiento y costeo', req: ['PRO-08', 'PRO-09', 'PRO-10'],
    logra: ['Avisos de mantenimiento, calibración y laboratorio', 'Costeo automático con energía y gas editables', 'Alerta cuando sube la materia prima'],
    pasos: [
      { c: 'sistema', col: 0, t: 'Alerta de calibración', tipo: 'auto', ruta: 'mantenimiento', g: 'mantenimiento-y-calibraciones', d: 'Avisa siete días antes.' },
      { c: 'produccion', col: 1, t: 'Registra el mantenimiento', ruta: 'mantenimiento', g: 'mantenimiento-y-calibraciones', d: 'Con responsable, nota y evidencia.' },
      { c: 'sistema', col: 2, t: 'Recalcula el costo', tipo: 'auto', ruta: 'costeo', g: 'costo-por-producto', d: 'Materia prima, envase, mano de obra, energía y gas.' },
      { c: 'gerencia', col: 3, t: 'Revisa el margen', tipo: 'fin', ruta: 'costeo', g: 'costo-por-producto', d: 'Decide si ajusta el precio.' },
    ],
  },
  {
    codigo: 'D8', area: 'Planta', titulo: 'Mapa maestro de planta', req: ['PRO-01', 'PRO-02', 'PRO-05'],
    logra: ['Kárdex por lote en vivo', 'Los cuatro almacenes en una sola pantalla'],
    pasos: [
      { c: 'sistema', col: 0, t: 'Stock en cuatro almacenes', tipo: 'auto', ruta: 'inventario', g: 'almacenes', d: 'Materia prima, producto terminado, almacén externo y tránsito.' },
      { c: 'supervision', col: 1, t: 'Registra los traslados', ruta: 'inventario', g: 'trasladar', d: 'Con aviso a Producción.' },
      { c: 'produccion', col: 2, t: 'Revisa el kárdex', ruta: 'inventario?tab=kardex', g: 'kardex', d: 'Por lote, con usuario y hora.' },
      { c: 'sistema', col: 3, t: 'Stock mínimo', tipo: 'auto', ruta: 'envases', g: 'envases', d: 'Con el seguimiento de la serigrafía.' },
    ],
  },
  {
    codigo: 'A1', area: 'Administración', titulo: 'Guías, citas, portal del cliente y facturación', req: ['ADM-02', 'ADM-03', 'TEC-04'],
    logra: ['PDF de cinco documentos en el orden exacto', 'Lista de pasos del portal', 'Rebates con su resumen en Excel'],
    pasos: [
      { c: 'produccion', col: 0, t: 'Datos de la carga', ruta: 'despachos', g: 'despachos', d: 'Directo desde planta.' },
      { c: 'administracion', col: 1, t: 'Cita y guías', ruta: 'despachos', g: 'despachos', d: 'Los cambios de cita quedan en el historial.' },
      { c: 'administracion', col: 2, t: 'Factura', ruta: 'facturacion', g: 'comprobantes', d: 'Gravada o exonerada según el producto.' },
      { c: 'sistema', col: 3, t: 'Arma el PDF de sustento', tipo: 'auto', ruta: 'facturacion?tab=portal-del-cliente', g: 'seguimiento-del-portal', d: 'Une factura, validación, guía sellada, resumen y orden de compra.' },
      { c: 'gerencia', col: 4, t: 'Cubre vacaciones', ruta: 'facturacion?tab=portal-del-cliente', g: 'seguimiento-del-portal', d: 'Gerencia puede subir al portal con la misma lista.' },
      { c: 'administracion', col: 5, t: 'Rebates del mes', tipo: 'fin', ruta: 'facturacion?tab=rebates', g: 'rebates-del-mes', d: 'Notas de crédito y Excel de resumen.' },
    ],
  },
  {
    codigo: 'A2', area: 'Administración', titulo: 'Cobranzas, conciliación y detracciones', req: ['ADM-05'],
    logra: ['Conciliación con pagos parciales', 'Vencimiento real desde la aprobación del portal', 'Detracciones y retenciones al día'],
    pasos: [
      { c: 'externo', col: 0, t: 'El cliente deposita', ruta: 'cobranzas?tab=bancos', g: 'cuentas', d: 'En cualquiera de los bancos.' },
      { c: 'administracion', col: 1, t: 'Identifica y concilia', ruta: 'cobranzas?tab=bancos', g: 'movimientos', d: 'Se propone cubrir primero lo más antiguo.' },
      { c: 'sistema', col: 2, t: 'Calcula la mora', tipo: 'auto', ruta: 'cobranzas', g: 'antiguedad-de-la-deuda', d: 'Por tramos de 30 días.' },
      { c: 'gerencia', col: 3, t: 'Llama si no pagan', ruta: 'cobranzas', g: 'cuentas-por-cobrar', d: 'Con el recordatorio ya escrito.' },
      { c: 'administracion', col: 4, t: 'Regulariza detracciones', tipo: 'fin', ruta: 'cobranzas?tab=detracciones', g: 'detracciones-y-retenciones', d: 'Cada una con su constancia.' },
    ],
  },
  {
    codigo: 'A3', area: 'Administración', titulo: 'Compras, cuentas por pagar y tesorería', req: ['ADM-01', 'ADM-06'],
    logra: ['La factura puede nombrar otro producto y queda anotado', 'Caja chica separada de los fletes internos'],
    pasos: [
      { c: 'produccion', col: 0, t: 'Pesa lo recibido', ruta: 'recepcion', g: 'ingresos', d: 'El ingreso queda con usuario y hora.' },
      { c: 'sistema', col: 1, t: 'Cruza orden, ingreso y factura', tipo: 'auto', ruta: 'compras', g: 'ordenes', d: 'Marca las diferencias.' },
      { c: 'administracion', col: 2, t: 'Programa el pago', ruta: 'pagos', g: 'pagos-de-la-semana', d: 'Los proveedores van con prioridad 4.' },
      { c: 'gerencia', col: 3, t: 'Aprueba', tipo: 'fin', ruta: 'pagos', g: 'pagos-de-la-semana', d: 'Pago por pago.' },
    ],
  },
  {
    codigo: 'A4', area: 'Administración', titulo: 'Asistencia, horas extra y planilla', req: ['ADM-07'],
    logra: ['Importación segura del huellero', 'Marcaciones esperadas según el cargo', 'Boletas en PDF'],
    pasos: [
      { c: 'administracion', col: 0, t: 'Importa el huellero', ruta: 'personal', g: 'asistencia', d: 'Conserva todo el historial.' },
      { c: 'produccion', col: 1, t: 'Aprueba permisos y extras', ruta: 'personal?tab=permisos', g: 'permisos-y-vacaciones', d: 'De la gente de planta.' },
      { c: 'gerencia', col: 1, t: 'Aprueba jefaturas', ruta: 'personal?tab=jefaturas-48-h', g: 'control-de-jefaturas', d: 'Horas y bonos.' },
      { c: 'administracion', col: 2, t: 'Pre-planilla', ruta: 'personal?tab=pre-planilla', g: 'pre-planilla', d: 'Los sueldos se pagan del 5 al 9 y entran solos a la planilla de pagos.' },
      { c: 'contadora', col: 3, t: 'Recibe para declarar', tipo: 'fin', ruta: 'contabilidad', g: 'que-trae-el-paquete', d: 'La planilla va dentro del paquete del mes.' },
    ],
  },
  {
    codigo: 'A5', area: 'Administración', titulo: 'Cierre contable e impuestos', req: ['ADM-08'],
    logra: ['Un paquete con todo el mes', 'Calendario tributario con avisos'],
    pasos: [
      { c: 'sistema', col: 0, t: 'Calendario tributario', tipo: 'auto', ruta: 'contabilidad', g: 'calendario-tributario', d: 'IGV, renta, EsSalud, ONP y fraccionamientos.' },
      { c: 'administracion', col: 1, t: 'Arma el paquete del mes', ruta: 'contabilidad', g: 'paquete', d: 'Ventas, compras escaneadas, planilla y estados de cuenta.' },
      { c: 'contadora', col: 2, t: 'Declara', ruta: 'contabilidad', g: 'que-trae-el-paquete', d: 'Sin volver a digitar.' },
      { c: 'administracion', col: 3, t: 'SUNAT pasa a la planilla', tipo: 'fin', ruta: 'pagos', g: 'pagos-de-la-semana', d: 'Con prioridad 1.' },
    ],
  },
  {
    codigo: 'A6', area: 'Administración', titulo: 'Contratación de personal', req: ['ADM-07'],
    logra: ['Lista de pasos de contratación', 'La persona entra a planilla con su fecha de ingreso'],
    pasos: [
      { c: 'produccion', col: 0, t: 'Solicita personal', ruta: 'personal?tab=contratacion', g: 'contratacion', d: 'Puesto y fecha.' },
      { c: 'gerencia', col: 1, t: 'Aprueba', tipo: 'decision', ruta: 'personal?tab=contratacion', g: 'contratacion', d: 'Con el sueldo.' },
      { c: 'administracion', col: 2, t: 'Contrato y altas', ruta: 'personal?tab=contratacion', g: 'contratacion', d: 'Cinco pasos con sus documentos.' },
      { c: 'contadora', col: 3, t: 'Alta en planilla', tipo: 'fin', ruta: 'contabilidad', g: 'que-trae-el-paquete', d: 'Lista para declarar.' },
    ],
  },
  {
    codigo: 'A7', area: 'Administración', titulo: 'Trámites bancarios y servicios', req: ['ADM-09'],
    logra: ['Expedientes con su vencimiento', 'Aviso de firma a Gerencia'],
    pasos: [
      { c: 'administracion', col: 0, t: 'Registra el trámite', ruta: 'tramites', g: 'vencimientos-y-expedientes', d: 'Alquiler, banco, servicios o cartas.' },
      { c: 'sistema', col: 1, t: 'Alerta de vencimiento', tipo: 'auto', ruta: 'tramites', g: 'vencimientos-y-expedientes', d: 'Siete días antes.' },
      { c: 'gerencia', col: 2, t: 'Firma', tipo: 'fin', ruta: 'tramites', g: 'por-firmar', d: 'La aprobación queda con usuario, fecha y hora.' },
    ],
  },
  {
    codigo: 'A8', area: 'Administración', titulo: 'Mapa maestro de administración', req: ['TEC-02', 'TEC-03', 'TEC-04'],
    logra: ['Todo en un servidor con respaldo diario', 'Perfiles, permisos y auditoría que no se puede alterar', 'Conexión preparada para SUNAT, correo y WhatsApp'],
    pasos: [
      { c: 'gerencia', col: 0, t: 'Define los perfiles', ruta: 'usuarios', g: 'usuarios', d: 'Cinco perfiles. Los operarios no necesitan cuenta.' },
      { c: 'sistema', col: 1, t: 'Registra cada acción', tipo: 'auto', ruta: 'usuarios?tab=auditoria', g: 'auditoria', d: 'Usuario, fecha y hora.' },
      { c: 'sistema', col: 2, t: 'Integraciones', tipo: 'fin', ruta: 'ajustes', g: 'integraciones', d: 'SUNAT, correo y WhatsApp.' },
    ],
  },
]
