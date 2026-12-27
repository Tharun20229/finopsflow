import { useEffect, useState } from 'react'
import Dashboard from './components/Dashboard.jsx'

const FILES = ['meta', 'daily', 'facts']

async function loadJson(name) {
  const response = await fetch(`${import.meta.env.BASE_URL}data/${name}.json`)
  if (!response.ok) throw new Error(`Could not load ${name}.json (${response.status})`)
  return response.json()
}

export default function App() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all(FILES.map(loadJson))
      .then(([meta, daily, facts]) => setData({ meta, daily, facts }))
      .catch((err) => setError(err.message))
  }, [])

  if (error) {
    return (
      <main className="page">
        <p role="alert" className="status">
          {error}. Run <code>python dashboard/export_data.py</code> from the project root.
        </p>
      </main>
    )
  }
  if (!data) {
    return <main className="page"><p className="status">Loading dashboard data…</p></main>
  }
  return <Dashboard data={data} />
}
