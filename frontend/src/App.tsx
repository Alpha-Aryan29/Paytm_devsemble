import { Routes, Route, Navigate } from 'react-router-dom'
import MerchantApp from './pages/MerchantApp'
import PublicStorefront from './pages/PublicStorefront'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<MerchantApp />} />
      <Route path="/merchant" element={<MerchantApp />} />
      <Route path="/c/:slug" element={<PublicStorefront />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
