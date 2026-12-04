import { createContext, useContext, useState, type ReactNode } from 'react'

/** Shares the "current" request id between Playground, Live Graph and Routing pages. */
interface Cur { id: string | null; setId: (id: string | null) => void }
const Ctx = createContext<Cur>({ id: null, setId: () => {} })

export function CurrentProvider({ children }: { children: ReactNode }) {
  const [id, setId] = useState<string | null>(null)
  return <Ctx.Provider value={{ id, setId }}>{children}</Ctx.Provider>
}
export const useCurrent = () => useContext(Ctx)
