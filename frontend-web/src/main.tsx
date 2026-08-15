import React from 'react'
import ReactDOM from 'react-dom/client'
import { HelmetProvider } from 'react-helmet-async'
import ThemeProvider from './theme/ThemeProvider'
import App from './App.tsx'
import './index.css'

// 创建一个带有HelmetProvider和ThemeProvider的根组件
// 移除StrictMode以防止开发环境中重复渲染和API调用
ReactDOM.createRoot(document.getElementById('root')!).render(
  <HelmetProvider>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </HelmetProvider>
)