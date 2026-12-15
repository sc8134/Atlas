import { NavLink, Outlet } from 'react-router-dom'

const links = [
  { to: 'status', label: 'Status' },
  { to: 'downloads', label: 'Downloads' },
  { to: 'settings', label: 'Settings' },
]

function navClass({ isActive }: { isActive: boolean }): string {
  const base = 'px-4 py-2 rounded-md text-sm font-medium transition-colors'
  return isActive
    ? `${base} bg-sky-600 text-white`
    : `${base} text-slate-300 hover:bg-slate-700 hover:text-white`
}

export default function Layout() {
  return (
    <div className="min-h-screen bg-slate-900 text-slate-100">
      <header className="bg-slate-800 border-b border-slate-700 px-6 py-3 flex items-center gap-6">
        <span className="text-xl font-semibold tracking-tight text-white">Atlas</span>
        <nav className="flex gap-2">
          {links.map((link) => (
            <NavLink key={link.to} to={link.to} className={navClass}>
              {link.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="max-w-5xl mx-auto px-6 py-8">
        <Outlet />
      </main>
    </div>
  )
}
