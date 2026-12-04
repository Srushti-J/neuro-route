import { useCallback, useEffect, useRef, useState } from 'react'

export interface AsyncState<T> {
  data: T | null
  error: string | null
  loading: boolean
  reload: () => void
}

/** Fetch on mount / dep change, optional polling. Keeps last good data while refreshing. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = [], pollMs = 0): AsyncState<T> {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const alive = useRef(true)

  const run = useCallback(async () => {
    try {
      const d = await fnRef.current()
      if (alive.current) { setData(d); setError(null) }
    } catch (e) {
      if (alive.current) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (alive.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    alive.current = true
    setLoading(true)
    run()
    let t: number | undefined
    if (pollMs > 0) t = window.setInterval(run, pollMs)
    return () => { alive.current = false; if (t) window.clearInterval(t) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run, pollMs, ...deps])

  return { data, error, loading, reload: run }
}
