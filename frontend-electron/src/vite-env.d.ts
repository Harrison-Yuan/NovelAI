/// <reference types="vite/client" />

/**
 * 渲染进程真正读到的环境变量 —— 逐个对过：代码里有 `import.meta.env.X` 才写在这里。
 *
 * 曾有 VITE_WS_URL / VITE_APP_NAME / VITE_APP_VERSION / VITE_DEV_MODE 四条：
 * 全仓零读者（WS_URL 的读者是那条 WebSocket 通道，已随它一起删掉）。
 */
interface ImportMetaEnv {
  readonly VITE_API_BASE_URL: string
  readonly VITE_AUTH_API_BASE_URL: string
  readonly VITE_COMMUNITY_API_BASE_URL: string
  readonly VITE_WEB_BASE_URL: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

// Electron 那座桥的声明在 window.d.ts（唯一一份，形状镜像 preload.js）。
