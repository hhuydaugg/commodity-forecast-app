import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// `vite build --mode mau` dùng dữ liệu mẫu thay cho API, để xem giao diện khi không có phần lõi (Figma Make).
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  resolve: {
    alias: { '#api': fileURLToPath(new URL(mode === 'mau' ? './src/api.mau.js' : './src/api.js', import.meta.url)) },
  },
  build: { chunkSizeWarningLimit: 800 },
}))
