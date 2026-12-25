import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { ThemeProvider } from '@/context/ThemeContext'
import { AuthProvider } from '@/context/AuthContext'
import { DemoDataProvider } from '@/context/DemoDataContext'
import { GuestModeProvider } from '@/context/GuestAuthContext'
import { LiveStreamProvider } from '@/context/LiveStreamContext'
import { App } from '@/App'
import '@/index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ThemeProvider>
      <AuthProvider>
        <DemoDataProvider>
          <GuestModeProvider>
            <LiveStreamProvider>
              <BrowserRouter>
                <App />
              </BrowserRouter>
            </LiveStreamProvider>
          </GuestModeProvider>
        </DemoDataProvider>
      </AuthProvider>
    </ThemeProvider>
  </React.StrictMode>,
)
