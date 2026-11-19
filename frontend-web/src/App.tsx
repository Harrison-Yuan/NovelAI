import { RouterProvider } from "react-router-dom";
import { router } from "./router";
import { useEffect } from "react";
import { useInitAuth } from "./store";
import { ErrorBoundary } from "./components/common";
import "./index.css";

export default function App() {
  // 初始化认证状态
  const initAuth = useInitAuth();
  
  useEffect(() => {
    // 初始化认证状态
    initAuth()
      .then(() => {
        // 认证状态初始化成功
      })
      .catch(err => console.error("初始化认证状态失败:", err));

    // 监听401未授权事件
    const handleUnauthorized = (event: CustomEvent) => {
      const { returnUrl } = event.detail;
      // 使用window.location.replace进行跳转，确保能够正确跳转到登录页
      const encodedReturnUrl = encodeURIComponent(returnUrl);
      window.location.replace(`/auth/login?redirect=${encodedReturnUrl}`);
    };

    // 添加事件监听器
    window.addEventListener('auth:unauthorized', handleUnauthorized as EventListener);

    // 清理函数
    return () => {
      window.removeEventListener('auth:unauthorized', handleUnauthorized as EventListener);
    };
  }, [initAuth]);

  // 全局错误处理函数
  const handleGlobalError = (error: Error, errorInfo: any) => {
    
    
    // 记录到本地存储以便调试
    try {
      const errorLog = {
        error: error.message,
        stack: error.stack,
        componentStack: errorInfo.componentStack,
        timestamp: new Date().toISOString(),
        url: window.location.href,
        userAgent: navigator.userAgent
      };
      
      // 保存最近的错误日志
      const savedErrors = JSON.parse(localStorage.getItem('app_errors') || '[]');
      savedErrors.unshift(errorLog);
      
      // 只保留最近10条错误
      if (savedErrors.length > 10) {
        savedErrors.splice(10);
      }
      
      localStorage.setItem('app_errors', JSON.stringify(savedErrors));
    } catch (logError) {
      console.error('保存错误日志失败:', logError);
    }
  };

  return (
    <ErrorBoundary onError={handleGlobalError}>
      <RouterProvider router={router} />
    </ErrorBoundary>
  );
}