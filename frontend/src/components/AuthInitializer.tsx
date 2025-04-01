import { useEffect } from "react";
import { useInitAuth } from "@/store";

/**
 * 认证初始化组件，在应用加载时检查用户登录状态
 */
const AuthInitializer = () => {
  const initAuth = useInitAuth();

  useEffect(() => {
    initAuth();
  }, [initAuth]);

  return null;
};

export default AuthInitializer;
