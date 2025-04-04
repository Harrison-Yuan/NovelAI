import { Routes, Route, Outlet } from "react-router-dom";
import WorkspaceLayout from "./layouts/WorkspaceLayout";
import { lazy, Suspense } from "react";
import MainLayout from "./layouts/MainLayout";
// 如果下面的导入不存在，您需要创建这些组件或根据实际情况修改
import HomePage from "./pages/HomePage";
import PricingPage from "./pages/PricingPage";
import FeaturesPage from "./pages/FeaturesPage";
import LoginPage from "./pages/auth/LoginPage";
import RegisterPage from "./pages/auth/RegisterPage";
import ForgotPasswordPage from "./pages/auth/ForgotPasswordPage";
import ResetPasswordPage from "./pages/auth/ResetPasswordPage";
import AuthLayout from "./layouts/AuthLayout";
import PaymentPage from "./pages/PaymentPage";
import PaymentCallbackPage from "./pages/PaymentCallbackPage";

// 懒加载工作台页面
const WorksPage = lazy(() => import("./pages/workspace-new/WorksPage"));
const MaterialsPage = lazy(() => import("./pages/workspace-new/MaterialsPage"));
const OutlinesPage = lazy(() => import("./pages/workspace-new/OutlinesPage"));
const CharactersPage = lazy(
  () => import("./pages/workspace-new/CharactersPage")
);
const WorldbuildingPage = lazy(
  () => import("./pages/workspace-new/WorldbuildingPage")
);

// 用于包装懒加载路由的组件
const SuspenseWrapper = ({ children }: { children: React.ReactNode }) => (
  <Suspense fallback={<div className="p-4 text-center">加载中...</div>}>
    {children}
  </Suspense>
);

// 简单的身份验证检查，可以根据您的实际身份验证逻辑修改
const PrivateRoute = ({ children }: { children: React.ReactNode }) => {
  const isAuthenticated = localStorage.getItem("token") !== null;
  if (!isAuthenticated) {
    // 可以添加重定向到登录页面
    return <LoginPage />;
  }
  return <>{children}</>;
};

export default function AppRoutes() {
  return (
    <Routes>
      {/* 主布局 - 包含首页和公共页面 */}
      <Route path="/" element={<MainLayout />}>
        <Route index element={<HomePage />} />
        <Route path="pricing" element={<PricingPage />} />
        <Route path="features" element={<FeaturesPage />} />
      </Route>

      {/* 支付相关路由 */}
      <Route path="/payment" element={<MainLayout />}>
        <Route path="" element={<PaymentPage />} />
        <Route path="callback" element={<PaymentCallbackPage />} />
        <Route path="success" element={<PaymentCallbackPage />} />
        <Route path="failed" element={<PaymentCallbackPage />} />
        <Route path="processing" element={<PaymentCallbackPage />} />
      </Route>

      {/* 工作台布局 - 使用新设计的工作台 */}
      <Route
        path="/workspace"
        element={
          <PrivateRoute>
            <WorkspaceLayout />
          </PrivateRoute>
        }
      >
        <Route
          index
          element={
            <SuspenseWrapper>
              <WorksPage />
            </SuspenseWrapper>
          }
        />

        {/* 内容管理相关路由 */}
        <Route
          path="works"
          element={
            <SuspenseWrapper>
              <WorksPage />
            </SuspenseWrapper>
          }
        />
        <Route
          path="materials"
          element={
            <SuspenseWrapper>
              <MaterialsPage />
            </SuspenseWrapper>
          }
        />
        <Route path="create" element={<div>创作中心</div>} />
        <Route path="analytics" element={<div>统计分析</div>} />

        {/* 创作工具相关路由 */}
        <Route
          path="outlines"
          element={
            <SuspenseWrapper>
              <OutlinesPage />
            </SuspenseWrapper>
          }
        />
        <Route
          path="characters"
          element={
            <SuspenseWrapper>
              <CharactersPage />
            </SuspenseWrapper>
          }
        />
        <Route
          path="worldbuilding"
          element={
            <SuspenseWrapper>
              <WorldbuildingPage />
            </SuspenseWrapper>
          }
        />
        <Route path="genres" element={<div>体裁分类</div>} />
        <Route path="ai-generate" element={<div>AI生成</div>} />
        <Route path="history" element={<div>版本历史</div>} />

        {/* 设置相关路由 */}
        <Route path="profile" element={<div>个人资料</div>} />
        <Route path="api-keys" element={<div>API密钥</div>} />
        <Route path="settings" element={<div>账号设置</div>} />

        {/* 帮助与支持相关路由 */}
        <Route path="docs" element={<div>文档</div>} />
        <Route path="help" element={<div>帮助</div>} />
        <Route path="forum" element={<div>论坛</div>} />
      </Route>

      {/* 编辑器路由 */}
      <Route
        path="/editor/:novelId"
        element={
          <PrivateRoute>
            <div>编辑器页面</div>
          </PrivateRoute>
        }
      />

      {/* 认证布局 */}
      <Route path="/auth" element={<AuthLayout />}>
        <Route path="login" element={<LoginPage />} />
        <Route path="register" element={<RegisterPage />} />
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
      </Route>
    </Routes>
  );
}
