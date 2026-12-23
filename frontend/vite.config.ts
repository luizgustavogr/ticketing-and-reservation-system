import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: {
    // Para usar o servidor simulado: API_ALVO=http://localhost:8020
    proxy: { '/api': process.env.API_ALVO ?? 'http://localhost:8010' },
  },
})
