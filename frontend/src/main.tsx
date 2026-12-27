import '@fontsource-variable/dm-sans'
import '@fontsource-variable/outfit'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { Actualizacion } from './actualizacion'
import { App } from './App'
import './estilo.css'
import { ProveedorUi } from './ui'

createRoot(document.getElementById('raiz')!).render(
  <StrictMode>
    <BrowserRouter>
      <ProveedorUi>
        <Actualizacion />
        <App />
      </ProveedorUi>
    </BrowserRouter>
  </StrictMode>,
)

if (import.meta.env.PROD && 'serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js')
