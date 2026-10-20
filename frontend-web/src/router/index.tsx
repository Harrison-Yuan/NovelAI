import { createBrowserRouter, Outlet } from "react-router-dom";
import MainLayout from "@/layouts/MainLayout";
import LoginPage from "@/pages/auth/LoginPage";
import RegisterPage from "@/pages/auth/RegisterPage";
import ForgotPasswordPage from "@/pages/auth/ForgotPasswordPage";
import ResetPasswordPage from "@/pages/auth/ResetPasswordPage";
import HomePage from "@/pages/HomePage";
import PricingPage from "@/pages/PricingPage";
import FeaturesPage from "@/pages/FeaturesPage";
import AuthLayout from "@/layouts/AuthLayout";
import PaymentPage from "@/pages/PaymentPage";
import PaymentCallbackPage from "@/pages/PaymentCallbackPage";
import DownloadPage from "@/pages/DownloadPage";
import PrivacyPage from "@/pages/PrivacyPage";
import TermsPage from "@/pages/TermsPage";
import HeaderBar from "@/layouts/HeaderBar";
import ThirdPartyCallbackPage from "@/pages/auth/ThirdPartyCallbackPage";
import DeviceAuthorizePage from "@/pages/auth/DeviceAuthorizePage";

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
          {
            path: "download",
            element: <DownloadPage />,
          },
          // 对外文本。注册页那句"同意 用户协议 和 隐私政策"承诺的是这两条路由——
          // 承诺连着的路由必须真存在，所以它们也进了门禁的对账（见 release_gate 的路由链接判据）。
          {
            path: "privacy",
            element: <PrivacyPage />,
          },
          {
            path: "terms",
            element: <TermsPage />,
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
  // 设备授权页（桌面端打开官网 /device?user_code=XXXX-XXXX）
  {
    path: "device",
    element: <DeviceAuthorizePage />,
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
