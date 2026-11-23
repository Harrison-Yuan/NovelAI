import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  css: {
    modules: {
      localsConvention: 'camelCase',
    },
  },
  server: {
    // 官网开发端口固定 5188（不再用 Vite 默认的 5173）：桌面端登录对话框与后端 CORS
    // 都按这一个端口找官网，改了这里要同步 LoginDialog 的 WEB_BASE_URL 与 CORS 白名单。
    port: 5188,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        secure: false
      },
    },
  },
})
