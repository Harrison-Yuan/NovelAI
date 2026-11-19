import { useState, useEffect } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Mail, Lock, Eye, EyeOff } from "lucide-react";
import { useSetAtom } from "jotai";

import { useLogin } from "@/store";
import { userAtom } from "@/store/authStore";
import AuthShell from "@/components/common/AuthShell";
import { Button } from "@/components/ui/button";
import { WeChatLoginDialog } from "@/components/auth/WeChatLoginDialog";
import type { UserInfo } from "@/types/api";

const loginSchema = z.object({
  email: z.string().email("请输入有效的邮箱地址"),
  password: z.string().min(6, "密码至少需要6个字符"),
});

type LoginForm = z.infer<typeof loginSchema>;

const inputClass =
  "w-full h-12 rounded-xl bg-surface-2 border border-line-2 pl-11 pr-11 text-sm text-ink-primary placeholder:text-ink-tertiary outline-none transition-colors duration-200 focus:border-brand-400 focus:ring-2 focus:ring-brand-400/20";

export default function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const login = useLogin();
  const setUser = useSetAtom(userAtom);
  const [showPassword, setShowPassword] = useState(false);
  const [showWechat, setShowWechat] = useState(false);
  const [error, setError] = useState("");
  const [rememberMe, setRememberMe] = useState(() => {
    return localStorage.getItem("remember_me") === "true";
  });

  const form = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: localStorage.getItem("remember_email") || "",
      password: "",
    },
  });

  // 处理记住我功能
  useEffect(() => {
    if (rememberMe) {
      localStorage.setItem("remember_me", "true");
    } else {
      localStorage.removeItem("remember_me");
      localStorage.removeItem("remember_email");
    }
  }, [rememberMe]);

  // 监听表单变化，保存邮箱
  useEffect(() => {
    const subscription = form.watch((value) => {
      if (rememberMe && value.email) {
        localStorage.setItem("remember_email", value.email);
      }
    });
    return () => subscription.unsubscribe();
  }, [form, rememberMe]);

  const onSubmit = async (data: LoginForm) => {
    try {
      setError("");
      await login({ email: data.email, password: data.password });

      // 登录成功，跳转到指定页面
      const redirectTo = searchParams.get("redirect") || "/";
      navigate(redirectTo, { replace: true });
    } catch (err: any) {
      console.error("Login error:", err);
      if (err.response?.data?.detail) {
        setError(err.response.data.detail);
      } else if (err.message) {
        setError(err.message);
      } else {
        setError("登录失败，请检查网络连接后重试");
      }
    }
  };

  // 微信扫码登录成功
  const handleWechatSuccess = (user: UserInfo) => {
    setShowWechat(false);
    setUser(user);
    const redirectTo = searchParams.get("redirect") || "/";
    navigate(redirectTo, { replace: true });
  };

  const redirectQuery = searchParams.get("redirect")
    ? `?redirect=${encodeURIComponent(searchParams.get("redirect")!)}`
    : "";

  return (
    <AuthShell
      title="登录"
      subtitle={
        <>
          没有账户？
          <Link
            to={`/auth/register${redirectQuery}`}
            className="text-brand-400 hover:text-brand-300 ml-1 transition-colors duration-200"
          >
            点此注册
          </Link>
        </>
      }
    >
      <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
        {/* 邮箱输入框 */}
        <div>
          <div className="relative">
            <Mail className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-ink-tertiary pointer-events-none" />
            <input
              type="email"
              placeholder="邮箱地址"
              className={inputClass}
              {...form.register("email")}
            />
          </div>
          {form.formState.errors.email && (
            <p className="mt-1.5 text-xs text-red-400">
              {form.formState.errors.email.message}
            </p>
          )}
        </div>

        {/* 密码输入框 */}
        <div>
          <div className="relative">
            <Lock className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-ink-tertiary pointer-events-none" />
            <input
              type={showPassword ? "text" : "password"}
              placeholder="请输入密码"
              className={inputClass}
              {...form.register("password")}
            />
            <button
              type="button"
              className="absolute right-4 top-1/2 -translate-y-1/2 text-ink-tertiary hover:text-ink-primary transition-colors duration-200"
              onClick={() => setShowPassword(!showPassword)}
            >
              {showPassword ? (
                <EyeOff className="h-5 w-5" />
              ) : (
                <Eye className="h-5 w-5" />
              )}
            </button>
          </div>
          {form.formState.errors.password && (
            <p className="mt-1.5 text-xs text-red-400">
              {form.formState.errors.password.message}
            </p>
          )}
        </div>

        {/* 记住我 + 找回密码的实话 */}
        <div className="flex items-center justify-between">
          <label className="flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              className="w-4 h-4 rounded border-line-3 bg-surface-2 text-brand-400 focus:ring-brand-400/30"
            />
            <span className="ml-2 text-sm text-ink-secondary">记住我</span>
          </label>
          {/*
           * 这里原先是「忘记密码？」那个链接：点进去是一个**假表单**——填了邮箱就显示
           * "已向您邮箱发送重置链接"，而服务端根本没有发信能力，`/users/*` 这整组路由也不存在。
           * 撤掉入口之后不留任何"看起来能点"的东西，只留一句实话：它不是承诺，是**告知现状**——
           * 比一个静默失败的表单便宜，也比让人自己猜"是不是我邮箱打错了"诚实。
           * ⚠️ 这段注释每行都以 `*` 开头是必要的：门禁的站内链接判据只跳"整行注释"，
           *    而它认的前缀里，JSX 块注释的续行是 `*`（不是 `{/*`）。写成裸文字就会把
           *    这段历史判成一个点得出去的死链接（假红）——判据管的是会被执行的东西。
           */}
          <span className="text-sm text-ink-tertiary">
            当前版本不支持找回密码
          </span>
        </div>

        {/* 错误信息 */}
        {error && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-3">
            <p
              className="text-sm text-red-400"
              dangerouslySetInnerHTML={{ __html: error }}
            />
          </div>
        )}

        {/* 登录按钮 */}
        <Button
          type="submit"
          variant="gradient"
          size="xl"
          className="w-full rounded-full"
        >
          登录
        </Button>
      </form>

      {/* 微信扫码登录 */}
      <div className="mt-6 flex items-center gap-3">
        <div className="h-px flex-1 bg-line-1" />
        <span className="text-xs text-ink-tertiary">其他登录方式</span>
        <div className="h-px flex-1 bg-line-1" />
      </div>
      <Button
        type="button"
        variant="outline"
        size="xl"
        onClick={() => setShowWechat(true)}
        className="mt-4 w-full rounded-full border-line-2 text-ink-primary hover:bg-surface-2 hover:text-ink-primary"
      >
        <svg
          viewBox="0 0 24 24"
          className="mr-2 h-5 w-5"
          fill="#07C160"
          aria-hidden="true"
        >
          <path d="M8.691 2.188C3.891 2.188 0 5.476 0 9.53c0 2.212 1.17 4.203 3.002 5.55a.59.59 0 0 1 .213.665l-.39 1.48c-.019.07-.048.141-.048.213 0 .163.13.295.29.295a.326.326 0 0 0 .167-.054l1.903-1.114a.864.864 0 0 1 .717-.098 10.16 10.16 0 0 0 2.837.403c.276 0 .543-.027.811-.05a6.127 6.127 0 0 1-.24-1.704c0-3.572 3.354-6.47 7.49-6.47.322 0 .638.026.949.055C17.552 4.906 13.506 2.188 8.691 2.188zm-2.63 4.826c.562 0 1.018.462 1.018 1.032 0 .57-.456 1.032-1.018 1.032-.563 0-1.019-.462-1.019-1.032 0-.57.456-1.032 1.019-1.032zm6.281 0c.563 0 1.019.462 1.019 1.032 0 .57-.456 1.032-1.019 1.032-.562 0-1.018-.462-1.018-1.032 0-.57.456-1.032 1.018-1.032zM23.99 14.869c0-3.126-3.056-5.661-6.827-5.661-3.77 0-6.826 2.535-6.826 5.661 0 3.127 3.056 5.662 6.826 5.662a7.89 7.89 0 0 0 2.408-.37.72.72 0 0 1 .597.083l1.619.948a.28.28 0 0 0 .362-.04.285.285 0 0 0 .066-.197l-.003-.048-.334-1.243a.504.504 0 0 1 .187-.562A5.4 5.4 0 0 0 23.99 14.87zm-9.225-.966c-.464 0-.84-.38-.84-.85 0-.468.376-.849.84-.849.464 0 .84.381.84.85 0 .469-.376.849-.84.849zm4.797 0c-.464 0-.84-.38-.84-.85 0-.468.376-.849.84-.849.464 0 .84.381.84.85 0 .469-.376.849-.84.849z" />
        </svg>
        微信扫码登录
      </Button>

      {/* Google 登录（预留国际账号入口，暂不开放） */}
      <Button
        type="button"
        variant="outline"
        size="xl"
        disabled
        className="mt-3 w-full cursor-not-allowed rounded-full border-line-2 text-ink-tertiary"
      >
        <svg viewBox="0 0 24 24" className="mr-2 h-4 w-4" aria-hidden="true">
          <path
            fill="#4285F4"
            d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1z"
          />
          <path
            fill="#34A853"
            d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
          />
          <path
            fill="#FBBC05"
            d="M5.84 14.1c-.22-.66-.35-1.36-.35-2.1s.13-1.44.35-2.1V7.06H2.18A10.97 10.97 0 0 0 1 12c0 1.77.43 3.45 1.18 4.94l3.66-2.84z"
          />
          <path
            fill="#EA4335"
            d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
          />
        </svg>
        Google 登录（即将上线）
      </Button>

      {/* 微信扫码登录对话框 */}
      <WeChatLoginDialog
        open={showWechat}
        onOpenChange={setShowWechat}
        onSuccess={handleWechatSuccess}
      />

      {/* 底部提示 */}
      <p className="mt-6 text-center text-xs text-ink-tertiary">
        登录即表示同意
        <Link
          to="/terms"
          className="text-ink-secondary hover:text-white mx-1 transition-colors duration-200"
        >
          用户协议
        </Link>
        和
        <Link
          to="/privacy"
          className="text-ink-secondary hover:text-white mx-1 transition-colors duration-200"
        >
          隐私政策
        </Link>
      </p>
    </AuthShell>
  );
}
