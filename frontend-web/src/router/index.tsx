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
  WorldbuildingPage 
} from "@/pages/workspace/workCreation";
import BasicConfigPage from '@/pages/workspace/workCreation/basic/BasicConfigPage';
import ThemeConfigPage from '@/pages/workspace/workCreation/theme/ThemeConfigPage';

import OutlineConfigPage from "@/pages/workspace/workCreation/outline/OutlineConfigPage";
import CharacterBuildingPage from "@/pages/workspace/workCreation/characters/CharacterBuildingPage";
import ConflictSystemPage from "@/pages/workspace/workCreation/conflicts/ConflictSystemPage";
import LogicCheckPage from "@/pages/workspace/workCreation/logic-check/LogicCheckPage";
import OptionalConfigPage from "@/pages/workspace/workCreation/optional-config/OptionalConfigPage";

// 导入内容生成页面
const ContentGenerationPage = lazy(() => import('@/pages/workspace/workCreation/content/ContentGenerationPage'));
const ChapterSummaryPage = lazy(() => import('@/pages/workspace/workCreation/summary/ChapterSummaryPage'));
const DetailedOutlinePage = lazy(() => import('@/pages/workspace/workCreation/detailed-outline/DetailedOutlinePage'));

// AI相关页面
const DeepSeekDemoPage = lazy(() => import("@/pages/workspace/ai/DeepSeekDemo"));

// 组件演示页面
const MessageDemo = lazy(() => import("@/pages/demo/MessageDemo"));
const WorldbuildingPromptDemo = lazy(() => import("@/pages/demo/WorldbuildingPromptDemo"));
const CharacterBuildingDemo = lazy(() => import("@/pages/demo/CharacterBuildingDemo"));
const WorkCreationMenuDemo = lazy(() => import("@/pages/workspace/works/WorkCreationMenuDemo"));
const MarkdownEditorDemo = lazy(() => import("@/pages/workspace/demo/MarkdownEditorDemo"));
const StreamingInputDemo = lazy(() => import("@/pages/workspace/demo/StreamingInputDemo"));
import ThirdPartyCallbackPage from "@/pages/auth/ThirdPartyCallbackPage";
import DeviceAuthorizePage from "@/pages/auth/DeviceAuthorizePage";

// 懒加载组件 - 工作区页面
const WorksPage = lazy(() => import("@/pages/workspace/works"));
const CreateWorkPage = lazy(() => import("@/pages/workspace/works/CreateWorkPage"));
const MaterialsPage = lazy(() => import("@/pages/workspace/materials"));
const WorldBuilderPage = lazy(() => import("@/pages/workspace/workCreation/worldbuilding/WorldbuildingPage"));

// 临时占位组件，等待实际页面开发
const PlaceholderPage = () => (
  <div className="p-8 text-center">
    <h1 className="text-2xl font-bold text-gray-900 mb-4">页面开发中</h1>
    <p className="text-gray-600">该功能正在开发中，敬请期待。</p>
  </div>
); 

// 工作台页面组件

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
    ],
  },
  // 工作区路由 - 独立布局，不包含HeaderBar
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
            element: <BasicConfigPage />,
          },

          {
            path: "works/create",
            element: <BasicConfigPage />,
          },
          // 作品创作分步骤路由
          {
            path: "works/create/basic",
            element: <BasicConfigPage />,
          },
          {
            path: "works/create/theme",
            element: <ThemeConfigPage />,
          },
          {
            path: "works/create/characters",
            element: <CharacterBuildingPage />,
          },
          {
            path: "works/create/conflicts",
            element: <ConflictSystemPage />,
          },
          {
            path: "works/create/outline",
            element: <OutlineConfigPage />,
          },
          {
            path: "works/create/summary",
            element: (
              <SuspenseWrapper>
                <ChapterSummaryPage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "works/create/detailed-outline",
            element: (
              <SuspenseWrapper>
                <DetailedOutlinePage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "works/create/content",
            element: (
              <SuspenseWrapper>
                <ContentGenerationPage />
              </SuspenseWrapper>
            ),
          },
          {
            path: "works/create/worldbuilding",
            element: <WorldbuildingPage />,
          },
          {
            path: "works/create/logic-check",
            element: <LogicCheckPage />,
          },
          {
            path: "works/create/optional-config",
            element: <OptionalConfigPage />,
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
            element: <PlaceholderPage />,
          },
          {
            path: "characters",
            element: <PlaceholderPage />,
          },
          {
            path: "worldbuilding",
            element: (
              <SuspenseWrapper>
                <WorldBuilderPage />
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
          // 组件演示路由
          {
            path: "demo/message",
            element: (
              <SuspenseWrapper>
                <MessageDemo />
              </SuspenseWrapper>
            ),
          },
          {
            path: "demo/worldbuilding-prompt",
            element: (
              <SuspenseWrapper>
                <WorldbuildingPromptDemo />
              </SuspenseWrapper>
            ),
          },

          {
            path: "demo/character-building",
            element: (
              <SuspenseWrapper>
                <CharacterBuildingDemo />
              </SuspenseWrapper>
            ),
          },





          {
            path: "demo/work-creation-menu",
            element: (
              <SuspenseWrapper>
                <WorkCreationMenuDemo />
              </SuspenseWrapper>
            ),
          },
          {
            path: "demo/markdown-editor",
            element: (
              <SuspenseWrapper>
                <MarkdownEditorDemo />
              </SuspenseWrapper>
            ),
          },
          {
            path: "demo/streaming-input",
            element: (
              <SuspenseWrapper>
                <StreamingInputDemo />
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
  // 设备授权页（桌面端打开官网 /device?user_code=XXXX-XXXX）
  {
    path: "device",
    element: <DeviceAuthorizePage />,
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
      // 第三方登录回调路由
      {
        path: "callback/:provider",
        element: <ThirdPartyCallbackPage />,
      },
    ],
  },
]);
