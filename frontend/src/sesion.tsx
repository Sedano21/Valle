import { createContext, useContext } from 'react'
import type { Fila } from './api'

export type Sesion = { yo: Fila; puede: (permiso: string) => boolean; solo: (rol: string) => boolean }
export const ContextoSesion = createContext<Sesion>(null!)
export const useSesion = () => useContext(ContextoSesion)
