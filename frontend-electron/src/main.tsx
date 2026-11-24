import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import { OutlineCanvasWindow } from './OutlineCanvasWindow.tsx'
import { ToastContainer } from './components/ui/toast'
import { FeedbackHost } from './components/ui/feedback'
import { parseCanvasWindowRoute } from './lib/outlineCanvasRoute'
import './index.css'

/**
 * 一扇窗口挂哪棵树，在**加载那一次**读 hash 决定，之后不再改主意。
 *
 * 画布窗口（`#/outline-canvas?work=xxx`，由主进程装载）**不挂 `App`**：
 * 挂了就得到第二个工作台 —— 水合、正文 autosave、右侧面板、`window:set-work` 那些启动副作用
 * 会在这扇窗里再跑一遍，而"这本书归哪个窗口"会被问两次。
 * 分叉放在这一只文件里而不是 `App` 内部，是因为 `App` 里那些副作用是 hooks，
 * 没法在挂载之后再决定"这次不跑"（要挂满再早退，副作用早就跑过了）。
 */
const route = parseCanvasWindowRoute(window.location.hash)

// 🔥 开发期布局诊断：只在 DEV 下动态加载，生产包里不含这块代码。
// 守门：<main> / .ProseMirror 上出现会破坏滚动的 inline style 时立刻报错；
// 探针：卡住时在 Console 执行 layoutDiag() 直接出结论。
// ⚠️ 只挂在**编辑台**那一侧：画布窗口没有 `<main>`/`.ProseMirror`，
// 而它全场就只有一处 `transform`（那是画布的核心那一招，不是破坏滚动的脏 style）。
if (import.meta.env.DEV && !route.canvas) {
  void import('./utils/layoutDiag').then(({ startLayoutGuards, layoutDiag }) => {
    startLayoutGuards()
    window.layoutDiag = layoutDiag
  })
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    {route.canvas ? (
      // 画布是独立窗口，不挂 App —— 但 toast 与命令式弹窗都是窗口级的，必须在这边也挂一份：
      // 少了它们，这扇窗里的成功/失败提示与「确认替换骨架」都没有落点。
      <>
        <OutlineCanvasWindow workId={route.workId} templateId={route.templateId} />
        <ToastContainer />
        <FeedbackHost />
      </>
    ) : (
      <App />
    )}
  </React.StrictMode>
)
