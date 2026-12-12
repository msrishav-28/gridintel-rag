import { useEffect, useState } from 'react'
import { Routes, Route } from 'react-router-dom'
import ErrorBoundary from './components/ErrorBoundary'
import Layout from './components/Layout'
import Home from './pages/Home'
import Chat from './pages/Chat'
import KnowledgeBase from './pages/KnowledgeBase'
import Settings from './pages/Settings'
import { api, accessTokenKey } from './lib/api'

function AppShell() {
  const [admin, setAdmin] = useState(false)
  useEffect(() => {
    let active = true
    void api.get<{ role: string }>('/me').then(({ data }) => {
      if (active) setAdmin(data.role === 'administrator')
    }).catch(() => {})
    return () => { active = false }
  }, [])
  return (
    <ErrorBoundary>
      <Layout>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/knowledge-base" element={<KnowledgeBase admin={admin} />} />
          <Route path="/settings" element={<Settings admin={admin} />} />
          <Route path="*" element={<Home />} />
        </Routes>
      </Layout>
    </ErrorBoundary>
  )
}

function App() {
  const [signedIn, setSignedIn] = useState(Boolean(sessionStorage.getItem(accessTokenKey)))
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    const reset = () => setSignedIn(false)
    window.addEventListener('gridintel-sign-out', reset)
    return () => window.removeEventListener('gridintel-sign-out', reset)
  }, [])
  if (signedIn) return <AppShell />
  return <main className="mx-auto mt-20 max-w-md p-6">
    <h1 className="mb-4 text-2xl font-bold">Sign in to SmartOps</h1>
    {error && <p role="alert">{error}</p>}
    <form onSubmit={async (event) => {
      event.preventDefault()
      if (!token.trim()) return
      sessionStorage.setItem(accessTokenKey, token.trim())
      try {
        const { data } = await api.get('/me')
        if (data?.role !== 'administrator' && data?.role !== 'reader') throw new Error('Invalid account response')
        setToken('')
        setError('')
        setSignedIn(true)
      } catch {
        sessionStorage.removeItem(accessTokenKey)
        setError('Could not sign in. Check your token and the server connection.')
      }
    }}>
      <label htmlFor="access-token">Personal access token</label>
      <input id="access-token" className="my-2 block w-full rounded border p-2" type="password"
        required value={token} onChange={(event) => setToken(event.target.value)} />
      <button className="rounded bg-primary px-4 py-2 text-white">Sign in</button>
    </form>
  </main>
}

export default App
