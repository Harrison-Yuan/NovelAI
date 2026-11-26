import { createBrowserRouter, Outlet } from "react-router-dom";
import MainLayout from "@/layouts/MainLayout";
import LoginPage from "@/pages/auth/LoginPage";
import RegisterPage from "@/pages/auth/RegisterPage";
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
      // 没有 forgot-password / reset-password 这两条路由：后端不存在任何密码重置通路
      // （`/users/*` 这整个前缀都不在路由表里），此前的页面是一个填了邮箱就告诉你
      // "邮件已发送"的**假表单**——找回密码这条路今天不存在，就不该有一个看起来能用的入口。
      // 这里原先还有一条 `callback/:provider`（第三方登录回调页）：它调的是
      // `/auth/oauth/login`，而后端没有 `/auth/oauth/*` 这组路由 ⇒ 页面永远停在"登录失败"，
      // 新用户那句"🎉 账号创建成功"是它**打算**说的话，不是它做得到做的事。
      // 真在跑的微信登录走的是官网登录框里的二维码 + 轮询（`/auth/wechat/*`，后端确实存在），
      // 它不需要这条路由。⇒ 撤页、撤路由，不留一条通向 404 的地址。
    ],
  },
]);
