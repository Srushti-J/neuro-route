import { Route, Routes } from 'react-router-dom'
import Shell from './layouts/Shell'
import { ConnectionProvider } from './hooks/useConnection'
import { CurrentProvider } from './hooks/useCurrent'
import Overview from './pages/Overview'
import Playground from './pages/Playground'
import LiveGraph from './pages/LiveGraph'
import Models from './pages/Models'
import Routing from './pages/Routing'
import Benchmark from './pages/Benchmark'
import Optimization from './pages/Optimization'

export default function App() {
  return (
    <ConnectionProvider>
      <CurrentProvider>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Overview />} />
            <Route path="playground" element={<Playground />} />
            <Route path="graph" element={<LiveGraph />} />
            <Route path="routing" element={<Routing />} />
            <Route path="models" element={<Models />} />
            <Route path="benchmark" element={<Benchmark />} />
            <Route path="optimization" element={<Optimization />} />
            <Route path="*" element={<div className="p-10 text-mute">Page not found.</div>} />
          </Route>
        </Routes>
      </CurrentProvider>
    </ConnectionProvider>
  )
}
