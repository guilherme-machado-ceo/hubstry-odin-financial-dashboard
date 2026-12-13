import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { Analytics } from '@vercel/analytics/react'
import './index.css'
import App from './App.tsx'
import * as Sentry from '@sentry/react'
import { initSentry } from './lib/sentry'
import { environmentFromHost, shouldLoadVercelAnalytics } from './lib/deploymentEnvironment'

initSentry()

const Fallback = () => (
  <div style={{ padding: 24, fontFamily: 'monospace', color: '#e0e0e0', background: '#050505', minHeight: '100vh' }}>
    ODIN: ocorreu um erro ao carregar esta seção. O problema foi registrado. Recarregue a página.
  </div>
)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Sentry.ErrorBoundary fallback={<Fallback />}>
        <App />
      </Sentry.ErrorBoundary>
      {shouldLoadVercelAnalytics(environmentFromHost(window.location.hostname)) && <Analytics />}
    </BrowserRouter>
  </StrictMode>,
)
