import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from '../services/api'
import type { HealthInfo } from '../types/api'

interface Conn { connected: boolean | null; health: HealthInfo | null; error: string | null }
const Ctx = createContext<Conn>({ connected: null, health: null, error: null })

export function ConnectionProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<Conn>({ connected: null, health: null, error: null })
  useEffect(() => {
    let alive = true
    const ping = async () => {
      try {
        const h = await api.health()
        if (alive) setS({ connected: true, health: h, error: null })
      } catch (e) {
        if (alive) setS((p) => ({ ...p, connected: false, error: e instanceof Error ? e.message : String(e) }))
      }
    }
    ping()
    const t = window.setInterval(ping, 5000)
    return () => { alive = false; window.clearInterval(t) }
  }, [])
  return <Ctx.Provider value={s}>{children}</Ctx.Provider>
}
export const useConnection = () => useContext(Ctx)
