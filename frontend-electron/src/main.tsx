import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import './index.css'

// 🔥 开发期布局诊断：只在 DEV 下动态加载，生产包里不含这块代码。
// 守门：<main> / .ProseMirror 上出现会破坏滚动的 inline style 时立刻报错；
// 探针：卡住时在 Console 执行 layoutDiag() 直接出结论。
if (import.meta.env.DEV) {
  void import('./utils/layoutDiag').then(({ startLayoutGuards, layoutDiag }) => {
    startLayoutGuards()
    window.layoutDiag = layoutDiag
  })
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)

