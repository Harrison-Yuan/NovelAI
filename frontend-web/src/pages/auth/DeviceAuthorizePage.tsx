import { useEffect, useState } from "react";
import { useSearchParams, useNavigate, Link } from "react-router-dom";
import { motion } from "framer-motion";
import { CheckCircle2, Loader2, ShieldCheck } from "lucide-react";
import { getCurrentUser } from "@/api/auth";
import type { UserInfo } from "@/types/api";
import authFetchApi from "@/utils/authFetchClient";
import AuthShell from "@/components/common/AuthShell";
import { Button } from "@/components/ui/button";
import { scaleIn, fadeUp } from "@/lib/motion";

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
      <AuthShell title="授权桌面应用登录">
        <p className="text-center text-sm text-red-400">
          缺少授权码，请从桌面应用重新发起登录
        </p>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="授权桌面应用登录">
      {/* 授权码 */}
      <div className="text-center mb-6">
        <div className="flex items-center justify-center gap-1.5 text-xs text-ink-secondary mb-2">
          <ShieldCheck className="h-4 w-4 text-brand-400" />
          正在授权桌面应用
        </div>
        <div className="inline-block text-2xl font-semibold tracking-[0.25em] text-ink-primary bg-surface-2 border border-line-2 rounded-xl px-8 py-3">
          {userCode}
        </div>
      </div>

      {done ? (
        <motion.div initial="hidden" animate="visible" variants={scaleIn} className="text-center py-4">
          <CheckCircle2 className="h-14 w-14 text-green-400 mx-auto mb-4" />
          <div className="text-lg font-semibold text-ink-primary mb-1">授权成功</div>
          <p className="text-sm text-ink-secondary">请返回桌面应用，登录将自动完成</p>
          <p className="text-xs text-ink-tertiary mt-2">即将跳转官网首页...</p>
        </motion.div>
      ) : checking ? (
        <div className="flex items-center justify-center gap-2 py-8 text-ink-secondary text-sm">
          <Loader2 className="h-5 w-5 animate-spin" />
          加载中...
        </div>
      ) : user ? (
        /* 已登录：一键授权 */
        <motion.div initial="hidden" animate="visible" variants={fadeUp} custom={0} className="space-y-4">
          <div className="flex items-center gap-3 p-3 border border-line-1 bg-surface-2 rounded-xl">
            <div className="w-10 h-10 rounded-full bg-brand-gradient text-white flex items-center justify-center font-semibold flex-shrink-0">
              {(user.name || user.email || "?").charAt(0).toUpperCase()}
            </div>
            <div className="flex-1 min-w-0">
              <div className="font-medium text-ink-primary truncate">{user.name || "用户"}</div>
              <div className="text-xs text-ink-secondary truncate">{user.email}</div>
            </div>
          </div>
          {error && (
            <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-3">
              <p className="text-sm text-red-400">{error}</p>
            </div>
          )}
          <Button
            onClick={handleAuthorize}
            disabled={loading}
            variant="gradient"
            size="xl"
            className="w-full rounded-full"
          >
            {loading ? "授权中..." : "确认授权"}
          </Button>
          <Button
            variant="outline"
            size="lg"
            onClick={switchAccount}
            className="w-full rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white"
          >
            切换账号
          </Button>
        </motion.div>
      ) : (
        /* 正在跳转登录页 */
        <div className="text-center py-8 text-ink-secondary text-sm">正在跳转登录...</div>
      )}

      <p className="text-center text-xs text-ink-tertiary mt-4">
        <Link to="/" className="hover:text-white transition-colors duration-200">
          返回官网首页
        </Link>
      </p>
    </AuthShell>
  );
}
