import { useEffect, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { motion } from "framer-motion";
import { UserOutlined, MailOutlined, LockOutlined } from "@ant-design/icons";
import { getCurrentUser, login, register } from "@/api/auth";
import type { UserInfo } from "@/types/api";
import authFetchApi from "@/utils/authFetchClient";
import Logo from "@/components/common/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

type AuthForm = "login" | "register";

/**
 * 设备授权页（网页登录 → 桌面应用授权）
 * 桌面端打开 {官网}/device?user_code=XXXX-XXXX
 * 已登录用户一键确认；未登录先登录/注册再授权
 */
export default function DeviceAuthorizePage() {
  const [searchParams] = useSearchParams();
  const userCode = (searchParams.get("user_code") || "").toUpperCase();

  const [user, setUser] = useState<UserInfo | null>(null);
  const [checking, setChecking] = useState(true);

  const [form, setForm] = useState<AuthForm>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  // 识别浏览器已有登录态
  useEffect(() => {
    const check = async () => {
      if (!localStorage.getItem("token")) {
        setChecking(false);
        return;
      }
      try {
        const res = await getCurrentUser();
        if (res.success && res.data) {
          setUser(res.data);
        } else {
          localStorage.removeItem("token");
          localStorage.removeItem("refresh_token");
        }
      } catch {
        localStorage.removeItem("token");
        localStorage.removeItem("refresh_token");
      } finally {
        setChecking(false);
      }
    };
    check();
  }, []);

  const doAuthorize = async () => {
    setError("");
    const res = await authFetchApi.post("/auth/device/authorize", { user_code: userCode });
    if (!res.success) {
      throw new Error(res.message || "授权失败");
    }
    setDone(true);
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

  const handleLogin = async () => {
    if (!email || !password) {
      setError("请输入邮箱和密码");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await login(email, password);
      if (!res.success) throw new Error(res.message || "登录失败");
      await doAuthorize();
    } catch (e: any) {
      setError(e.message || "登录失败");
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async () => {
    if (!email || !password || !name) {
      setError("请填写邮箱、用户名和密码");
      return;
    }
    if (password.length < 6) {
      setError("密码至少需要 6 个字符");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await register(email, password, name);
      if (!res.success) throw new Error(res.message || "注册失败");
      await doAuthorize();
    } catch (e: any) {
      setError(e.message || "注册失败");
    } finally {
      setLoading(false);
    }
  };

  const switchAccount = () => {
    localStorage.removeItem("token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
    setUser(null);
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
          <Button onClick={handleAuthorize} disabled={loading} className="w-full h-11 bg-blue-500 hover:bg-blue-600 text-white">
            {loading ? "授权中..." : "确认授权"}
          </Button>
          <Button variant="outline" onClick={switchAccount} className="w-full h-10">
            切换账号
          </Button>
        </div>
      ) : (
        /* 未登录：登录/注册 */
        <div className="space-y-4">
          <div className="flex gap-2">
            {(["login", "register"] as AuthForm[]).map((f) => (
              <button
                key={f}
                onClick={() => { setForm(f); setError(""); }}
                className={cn(
                  "flex-1 py-2 rounded-md text-sm font-medium transition-colors",
                  form === f ? "bg-blue-50 text-blue-600" : "text-gray-500 hover:bg-gray-50"
                )}
              >
                {f === "login" ? "登录" : "注册"}
              </button>
            ))}
          </div>

          {form === "register" && (
            <Input
              placeholder="用户名"
              prefix={<UserOutlined className="text-gray-400" />}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          )}
          <Input
            type="email"
            placeholder="邮箱地址"
            prefix={<MailOutlined className="text-gray-400" />}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Input
            type="password"
            placeholder="密码"
            prefix={<LockOutlined className="text-gray-400" />}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />

          {error && (
            <div className="rounded-md bg-red-50 border border-red-200 p-3">
              <p className="text-sm text-red-600">{error}</p>
            </div>
          )}

          <Button
            onClick={form === "login" ? handleLogin : handleRegister}
            disabled={loading}
            className="w-full h-11 bg-blue-500 hover:bg-blue-600 text-white"
          >
            {loading ? "处理中..." : form === "login" ? "登录并授权" : "注册并授权"}
          </Button>
        </div>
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
