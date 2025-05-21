import { createBrowserRouter, Outlet } from "react-router-dom";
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
import AuthLayout from "@/layouts/AuthLayout";
import PaymentPage from "@/pages/PaymentPage";
import PaymentCallbackPage from "@/pages/PaymentCallbackPage";
import HeaderBar from "@/layouts/HeaderBar";
import { lazy, Suspense } from "react";

// 导入作品创作页面组件
import { 
  InspirationPage,
  GenrePage,
  WorldbuildingPage 
} from "@/pages/workCreation";

// AI相关页面
const DeepSeekDemoPage = lazy(() => import("@/pages/ai/DeepSeekDemo"));

// 懒加载组件 - 工作区页面
const WorksPage = lazy(() => import("@/pages/workspace-new/WorksPage"));
const CreateWorkPage = lazy(() => import("@/pages/workspace-new/WorksPage/CreateWorkPage"));
// 使用WorldBuilderPage作为临时占位
const MaterialsPage = lazy(() => import("@/pages/world-builder")); 
const OutlinesPage = lazy(() => import("@/pages/world-builder")); 
const CharactersPage = lazy(() => import("@/pages/world-builder")); 
const WorldBuilderPage = lazy(() => import("@/pages/world-builder")); 

// 三大支柱页面组件
const NarrativeEnginePage = lazy(() => import("@/pages/workspace-new/narrative-engine/EmotionalValvePage")); 
const CharacterMatrixPage = lazy(() => import("@/pages/workspace-new/character-matrix/PersonalitySpectrumPage"));

// 用于包装懒加载路由的组件
const SuspenseWrapper = ({ children }: { children: React.ReactNode }) => (
  <Suspense fallback={<div className="p-4 text-center">加载中...</div>}>
    {children}
  </Suspense>
);

// 根布局组件，包含HeaderBar
const RootLayout = () => {
  return (
    <>
      <HeaderBar />
      <Outlet />
    </>
  );
};

export const router = createBrowserRouter([
  {
    path: "/",
    element: <RootLayout />,
    children: [
      {
        path: "",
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
          // 支付相关路由
          {
            path: "payment",
            children: [
              {
                path: "",
                element: <PaymentPage />,
              },
              {
                path: "callback",
                element: <PaymentCallbackPage />,
              },
              {
                path: "success",
                element: <PaymentCallbackPage />,
              },
              {
                path: "failed",
                element: <PaymentCallbackPage />,
              },
              {
                path: "processing",
                element: <PaymentCallbackPage />,
              },
            ],
          },
        ],
      },
      // 工作区路由
      {
        path: "workspace",
        element: (
          <PrivateRoute>
            <WorkspaceLayout />
          </PrivateRoute>
        ),
        children: [
          {
            index: true,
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
            path: "works/create",
            element: (
              <SuspenseWrapper>
                <CreateWorkPage />
              </SuspenseWrapper>
            ),
          },
          // 作品创作分步骤路由
          {
            path: "works/create/inspiration",
            element: <InspirationPage />,
          },
          {
            path: "works/create/genre",
            element: <GenrePage />,
          },
          {
            path: "works/create/worldbuilding",
            element: <WorldbuildingPage />,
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
            path: "outlines",
            element: (
              <SuspenseWrapper>
                <OutlinesPage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "characters",
            element: (
              <SuspenseWrapper>
                <CharactersPage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "worldbuilding",
            element: (
              <SuspenseWrapper>
                <WorldBuilderPage />
              </SuspenseWrapper>
            ),
          },
          // 三大支柱路由
          {
            path: "narrative-engine",
            element: (
              <SuspenseWrapper>
                <NarrativeEnginePage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "character-matrix",
            element: (
              <SuspenseWrapper>
                <CharacterMatrixPage />
              </SuspenseWrapper>
            ),
          },
          // AI工具路由
          {
            path: "ai/deepseek",
            element: (
              <SuspenseWrapper>
                <DeepSeekDemoPage />
              </SuspenseWrapper>
            ),
          },
          // 设置相关路由
          {
            path: "profile",
            element: <div>个人资料</div>,
          },
          {
            path: "api-keys",
            element: <div>API密钥</div>,
          },
          {
            path: "settings",
            element: <div>账号设置</div>,
          },
          // 帮助与支持相关路由
          {
            path: "docs",
            element: <div>文档</div>,
          },
          {
            path: "help",
            element: <div>帮助</div>,
          },
          {
            path: "forum",
            element: <div>论坛</div>,
          },
        ],
      },
      // 编辑器路由
      {
        path: "editor/:novelId",
        element: (
          <PrivateRoute>
            <div>编辑器页面</div>
          </PrivateRoute>
        ),
      },
      // 认证布局
      {
        path: "auth",
        element: <AuthLayout />,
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
    ],
  },
]);
