import { createBrowserRouter } from "react-router-dom";
import MainLayout from "@/layouts/MainLayout";
import LoginPage from "@/pages/auth/LoginPage";
import RegisterPage from "@/pages/auth/RegisterPage";
import ForgotPasswordPage from "@/pages/auth/ForgotPasswordPage";
import ResetPasswordPage from "@/pages/auth/ResetPasswordPage";
import HomePage from "@/pages/HomePage";
import PricingPage from "@/pages/PricingPage";
import PrivateRoute from "@/components/auth/PrivateRoute";
import FeaturesPage from "@/pages/FeaturesPage";
import WorkspaceLayout from "@/layouts/WorkspaceLayout";
import { lazy, Suspense } from "react";

// 懒加载组件
const WorksPage = lazy(() => import("@/pages/workspace-new/WorksPage"));
const MaterialsPage = lazy(() => import("@/pages/workspace-new/MaterialsPage"));

// 用于包装懒加载路由的组件
const SuspenseWrapper = ({ children }: { children: React.ReactNode }) => (
  <Suspense fallback={<div className="p-4 text-center">加载中...</div>}>
    {children}
  </Suspense>
);

export const router = createBrowserRouter([
  {
    path: "/",
    element: <MainLayout />,
    children: [
      // 公开路由
      {
        path: "",
        element: <HomePage />,
      },
      {
        path: "pricing",
        element: <PricingPage />,
      },
      {
        path: "features",
        element: <FeaturesPage />,
      },
      // 创作相关路由（需要认证）
      {
        path: "workspace",
        element: (
          <PrivateRoute>
            <WorkspaceLayout />
          </PrivateRoute>
        ),
        children: [
          {
            path: "",
            element: (
              <SuspenseWrapper>
                <WorksPage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "works",
            element: (
              <SuspenseWrapper>
                <WorksPage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "materials",
            element: (
              <SuspenseWrapper>
                <MaterialsPage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "create",
            element: <div>创作中心</div>,
          },
        ],
      },
      {
        path: "editor/:novelId",
        element: (
          <PrivateRoute>
            {/* <EditorPage /> */}
            <div>EditorPage</div>
          </PrivateRoute>
        ),
      },
    ],
  },
  {
    path: "/auth",
    // element: <AuthLayout />,
    children: [
      {
        path: "login",
        element: <LoginPage />,
      },
      {
        path: "register",
        element: <RegisterPage />,
      },
      {
        path: "forgot-password",
        element: <ForgotPasswordPage />,
      },
      {
        path: "reset-password",
        element: <ResetPasswordPage />,
      },
    ],
  },
]);
