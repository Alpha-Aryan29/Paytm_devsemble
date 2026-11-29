import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
// host: true listens on all interfaces so a phone on the same Wi-Fi can open the storefront.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    strictPort: true,
  },
  // `npm run preview` serves the production build (used for the live demo: no dev-only noise).
  preview: {
    port: 4173,
    host: true,
    strictPort: true,
  },
})
