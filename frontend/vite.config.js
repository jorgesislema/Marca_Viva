import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// El frontend habla con el backend por /api (proxy en desarrollo).
// La base la toma del entorno; por defecto apunta al servidor local.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.MARCAVIVA_API || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
