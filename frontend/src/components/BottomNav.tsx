import { Link, useLocation } from 'react-router-dom'
import { motion } from 'motion/react'
import { SPRING_CRISP } from './FluidUI'

const NAV_ITEMS = [
  { to: '/', match: 'home', icon: '🏠', label: 'Home' },
  { to: '/?view=categories', match: 'categories', icon: '🧺', label: 'Categories' },
  { to: '/shopkeeper', match: 'shopkeeper', icon: '🏪', label: 'Shopkeeper' },
  { to: '/admin', match: 'admin', icon: '🛡️', label: 'Super Admin' },
] as const

export default function BottomNav({ maxWidthClass = 'max-w-[460px]' }: { maxWidthClass?: string }) {
  const loc = useLocation()
  const isCategories = loc.pathname === '/' && new URLSearchParams(loc.search).get('view') === 'categories'

  const activeKey =
    loc.pathname.startsWith('/admin')
      ? 'admin'
      : loc.pathname.startsWith('/shopkeeper')
        ? 'shopkeeper'
        : isCategories
          ? 'categories'
          : 'home'

  return (
    <nav
      aria-label="App navigation"
      className={`fixed bottom-0 left-1/2 -translate-x-1/2 w-full ${maxWidthClass} z-40 glass-bottom-nav pb-[env(safe-area-inset-bottom)]`}
    >
      <div className="grid grid-cols-4 px-2 py-1.5">
        {NAV_ITEMS.map((item) => {
          const active = activeKey === item.match
          return (
            <Link
              key={item.match}
              to={item.to}
              className="relative tactile flex flex-col items-center justify-center py-1.5 rounded-xl text-center"
            >
              {active && (
                <motion.span
                  layoutId="mobile-bottom-pill"
                  transition={SPRING_CRISP}
                  className="absolute inset-x-1.5 inset-y-0.5 bg-[#E8F8FD] border border-[#00BAF2]/60 rounded-xl shadow-xs"
                />
              )}
              <span className="relative z-10 text-lg leading-none">{item.icon}</span>
              <span
                className={`relative z-10 text-[10px] mt-1 font-black ${
                  active ? 'text-[#002970]' : 'text-slate-500'
                }`}
              >
                {item.label}
              </span>
            </Link>
          )
        })}
      </div>
    </nav>
  )
}
