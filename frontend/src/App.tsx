import { RouterProvider } from "react-router-dom";
import { router } from "./router";
import { useEffect } from "react";
import { useInitAuth } from "./store";
import "./index.css";

export default function App() {
  // 初始化认证状态
  const initAuth = useInitAuth();
  
  useEffect(() => {
    console.log("App初始化: 正在检查认证状态...");
    initAuth()
      .then(() => console.log("认证状态已初始化"))
      .catch(err => console.error("初始化认证状态失败:", err));
  }, [initAuth]);

  return <RouterProvider router={router} />;
}