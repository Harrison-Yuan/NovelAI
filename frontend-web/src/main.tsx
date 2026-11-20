import ReactDOM from 'react-dom/client'
import { HelmetProvider } from 'react-helmet-async'
import App from './App.tsx'
import './index.css'

// 根组件（设计统一走 tailwind tokens，无第三方主题 Provider）
// 移除StrictMode以防止开发环境中重复渲染和API调用
ReactDOM.createRoot(document.getElementById('root')!).render(
  <HelmetProvider>
    <App />
  </HelmetProvider>
)