import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: { chunkSizeWarningLimit: 900 }, // the charting library is large; this is expected
  test: { environment: 'jsdom', globals: true },
})
