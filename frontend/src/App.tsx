import { MotionConfig } from 'motion/react'
import { Navigate, Route, Routes } from 'react-router-dom'
import CustomerMarket from './pages/CustomerMarket'
import ShopkeeperPortal from './pages/ShopkeeperPortal'
import SuperAdminPortal from './pages/SuperAdminPortal'

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <Routes>
        <Route path="/" element={<CustomerMarket />} />
        <Route path="/shopkeeper" element={<ShopkeeperPortal />} />
        <Route path="/admin" element={<SuperAdminPortal />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </MotionConfig>
  )
}
