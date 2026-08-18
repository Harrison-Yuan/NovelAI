import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      // 🔥 ProseMirror 核心以 peer 依赖形式存在于 .pnpm（tiptap 间接依赖），
      // 源码直接使用 prosemirror-state/view 需显式解析到实际包位置
      'prosemirror-state': path.resolve(
        __dirname,
        './node_modules/.pnpm/prosemirror-state@1.4.4/node_modules/prosemirror-state'
      ),
      'prosemirror-view': path.resolve(
        __dirname,
        './node_modules/.pnpm/prosemirror-view@1.41.3/node_modules/prosemirror-view'
      ),
    },
  },
  server: {
    port: 5888,
    strictPort: true,
  },
  base: './',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
  optimizeDeps: {
    include: ['qrcode'],
  },
})

