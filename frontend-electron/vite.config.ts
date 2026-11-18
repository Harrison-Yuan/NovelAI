import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      // 这里原先有两条 `'prosemirror-state' / 'prosemirror-view' → ./node_modules/.pnpm/<包>@<版本>/node_modules/<包>`
      // 的 alias。它把 **pnpm 的安装布局**（isolated）与**版本号**一起钉进了构建配置，
      // 而布局是 `frontend-electron/.npmrc` 的 `node-linker=hoisted` 说了算的：
      // hoisted 布局下 `node_modules/.pnpm/` 里只有 `lock.yaml`，那两个目录根本不存在。
      // ⇒ 改布局那天这两行必然断，而它坏的方式不是"少装一个包"，是拿一个目录路径去 fs.readFile，
      // 报出来的是 `[vite:load-fallback] Could not load …\.pnpm\prosemirror-state@1.4.4\node_modules\prosemirror-state
      // ENOENT` ——读起来像依赖坏了，实际是这两行手写路径没了产地（本机干净装一次即可复现，与平台无关）。
      // 正解在 package.json：源码 import 的包必须自己声明成直接依赖，三种布局都能解析，不必指路径。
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

