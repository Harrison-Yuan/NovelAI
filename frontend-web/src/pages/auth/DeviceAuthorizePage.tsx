import { useEffect, useState } from "react";
import { useSearchParams, useNavigate, Link } from "react-router-dom";
import { motion } from "framer-motion";
import { getCurrentUser } from "@/api/auth";
import type { UserInfo } from "@/types/api";
import authFetchApi from "@/utils/authFetchClient";
import Logo from "@/components/common/Logo";
import { Button } from "@/components/ui/button";

/**
 * 设备授权页（网页登录 → 桌面应用授权）
 * 桌面端打开 {官网}/device?user_code=XXXX-XXXX
 * 已登录用户一键确认；未登录跳转官网登录页，登录后携带 redirect 回到本页授权
 */
export default function DeviceAuthorizePage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const userCode = (searchParams.get("user_code") || "").toUpperCase();

  const [user, setUser] = useState<UserInfo | null>(null);
  const [checking, setChecking] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  // 登录页地址（登录成功带回授权页）
  const loginUrl = `/auth/login?redirect=${encodeURIComponent(`/device?user_code=${userCode}`)}`;

  // 识别浏览器已有登录态；未登录跳转官网登录页
  useEffect(() => {
    const check = async () => {
      if (!localStorage.getItem("token")) {
        setChecking(false);
        navigate(loginUrl, { replace: true });
        return;
      }
      try {
        const res = await getCurrentUser();
        if (res.success && res.data) {
          setUser(res.data);
        } else {
          localStorage.removeItem("token");
          localStorage.removeItem("refresh_token");
          navigate(loginUrl, { replace: true });
        }
      } catch {
        localStorage.removeItem("token");
        localStorage.removeItem("refresh_token");
        navigate(loginUrl, { replace: true });
      } finally {
        setChecking(false);
      }
    };
    check();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const doAuthorize = async () => {
    setError("");
    const res = await authFetchApi.post("/auth/device/authorize", { user_code: userCode });
    if (!res.success) {
      throw new Error(res.message || "授权失败");
    }
    setDone(true);
    // 授权成功后默认跳转到官网首页（此时浏览器为登录状态）
    setTimeout(() => {
      navigate("/", { replace: true });
    }, 1500);
  };

  const handleAuthorize = async () => {
    setLoading(true);
    try {
      await doAuthorize();
    } catch (e: any) {
      setError(e.message || "授权失败");
    } finally {
      setLoading(false);
    }
  };

  const switchAccount = () => {
    localStorage.removeItem("token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
    setUser(null);
    navigate(loginUrl, { replace: true });
  };

  if (!userCode) {
    return (
      <AuthShell>
        <div className="text-center text-red-600 text-sm">缺少授权码，请从桌面应用重新发起登录</div>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      {/* 授权码 */}
      <div className="text-center mb-2">
        <div className="text-xs text-gray-500 mb-1">正在授权桌面应用</div>
        <div className="text-3xl font-bold tracking-[0.25em] text-gray-800 bg-gray-50 rounded-lg py-3">
          {userCode}
        </div>
      </div>

      {done ? (
        <div className="text-center py-6">
          <div className="text-5xl mb-3">✅</div>
          <div className="text-green-600 font-semibold text-lg mb-1">授权成功</div>
          <p className="text-gray-500 text-sm">请返回桌面应用，登录将自动完成</p>
          <p className="text-gray-400 text-xs mt-2">即将跳转官网首页...</p>
        </div>
      ) : checking ? (
        <div className="text-center py-8 text-gray-500">加载中...</div>
      ) : user ? (
        /* 已登录：一键授权 */
        <div className="space-y-4">
          <div className="flex items-center gap-3 p-3 border border-gray-200 rounded-lg">
            <div className="w-9 h-9 rounded-full bg-gradient-to-br from-blue-500 to-purple-500 text-white flex items-center justify-center font-semibold">
              {(user.name || user.email || "?").charAt(0).toUpperCase()}
            </div>
            <div className="flex-1 min-w-0">
              <div className="font-medium text-gray-800 truncate">{user.name || "用户"}</div>
              <div className="text-xs text-gray-500 truncate">{user.email}</div>
            </div>
          </div>
          {error && (
            <div className="rounded-md bg-red-50 border border-red-200 p-3">
              <p className="text-sm text-red-600">{error}</p>
            </div>
          )}
          <Button onClick={handleAuthorize} disabled={loading} className="w-full h-11 bg-blue-500 hover:bg-blue-600 text-white">
            {loading ? "授权中..." : "确认授权"}
          </Button>
          <Button variant="outline" onClick={switchAccount} className="w-full h-10">
            切换账号
          </Button>
        </div>
      ) : (
        /* 正在跳转登录页 */
        <div className="text-center py-8 text-gray-500">正在跳转登录...</div>
      )}

      <p className="text-center text-xs text-gray-400 mt-4">
        <Link to="/" className="hover:text-gray-600">返回官网首页</Link>
      </p>
    </AuthShell>
  );
}

function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center p-4">
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
        className="w-full max-w-md bg-white rounded-xl shadow-xl p-8 space-y-6"
      >
        <div className="flex justify-center">
          <Logo mode="dark" />
        </div>
        <h1 className="text-xl font-bold text-gray-800 text-center">授权桌面应用登录</h1>
        {children}
      </motion.div>
    </div>
  );
}
