import { useEffect } from 'react'
import { useUi } from './ui'

const MARCA = 'valle-actualizado'
const version = () => fetch('/api/salud').then((r) => (r.ok ? r.json() : null)).then((d) => (d?.version as string) || null, () => null)

/** En la versión rápida, recarga la página cuando el programa descargó una mejora. En el servidor no hace nada. */
export function Actualizacion() {
  const { toast } = useUi()
  useEffect(() => {
    if (sessionStorage.getItem(MARCA)) {
      sessionStorage.removeItem(MARCA)
      toast('Sistema actualizado con la última mejora')
    }
    let inicial: string | null = null
    let reloj = 0
    const mirar = async () => {
      const v = await version()
      // Espera a que termines de escribir para no perder un formulario a medias.
      const ocupado = document.querySelector('dialog[open]') || document.activeElement?.matches('input, textarea, select')
      if (inicial && v && v !== inicial && !ocupado) {
        sessionStorage.setItem(MARCA, '1')
        return location.reload()
      }
      reloj = window.setTimeout(mirar, 3000)
    }
    version().then((v) => {
      if (!v) return
      inicial = v
      reloj = window.setTimeout(mirar, 3000)
    })
    return () => clearTimeout(reloj)
  }, [toast])
  return null
}
