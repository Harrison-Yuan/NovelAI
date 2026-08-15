import { useState, useEffect } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Mail, Lock, Eye, EyeOff } from "lucide-react";

import { useLogin } from "@/store";
import AuthShell from "@/components/common/AuthShell";
import { Button } from "@/components/ui/button";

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
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [rememberMe, setRememberMe] = useState(() => {
    return localStorage.getItem('remember_me') === 'true';
  });

  const form = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: localStorage.getItem('remember_email') || "",
      password: "",
    },
  });

  // 处理记住我功能
  useEffect(() => {
    if (rememberMe) {
      localStorage.setItem('remember_me', 'true');
    } else {
      localStorage.removeItem('remember_me');
      localStorage.removeItem('remember_email');
    }
  }, [rememberMe]);

  // 监听表单变化，保存邮箱
  useEffect(() => {
    const subscription = form.watch((value) => {
      if (rememberMe && value.email) {
        localStorage.setItem('remember_email', value.email);
      }
    });
    return () => subscription.unsubscribe();
  }, [form, rememberMe]);

  const onSubmit = async (data: LoginForm) => {
    try {
      setError("");
      await login({ email: data.email, password: data.password });

      // 登录成功，跳转到指定页面
      const redirectTo = searchParams.get('redirect') || '/';
      navigate(redirectTo, { replace: true });
    } catch (err: any) {
      console.error('Login error:', err);
      if (err.response?.data?.detail) {
        setError(err.response.data.detail);
      } else if (err.message) {
        setError(err.message);
      } else {
        setError("登录失败，请检查网络连接后重试");
      }
    }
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
              {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          </div>
          {form.formState.errors.password && (
            <p className="mt-1.5 text-xs text-red-400">
              {form.formState.errors.password.message}
            </p>
          )}
        </div>

        {/* 记住我和忘记密码 */}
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
          <Link
            to="/auth/forgot-password"
            className="text-sm text-brand-400 hover:text-brand-300 transition-colors duration-200"
          >
            忘记密码？
          </Link>
        </div>

        {/* 错误信息 */}
        {error && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-3">
            <p className="text-sm text-red-400" dangerouslySetInnerHTML={{ __html: error }} />
          </div>
        )}

        {/* 登录按钮 */}
        <Button type="submit" variant="gradient" size="xl" className="w-full rounded-full">
          登录
        </Button>
      </form>

      {/* 底部提示 */}
      <p className="mt-6 text-center text-xs text-ink-tertiary">
        登录即表示同意
        <Link to="/terms" className="text-ink-secondary hover:text-white mx-1 transition-colors duration-200">
          用户协议
        </Link>
        和
        <Link to="/privacy" className="text-ink-secondary hover:text-white mx-1 transition-colors duration-200">
          隐私政策
        </Link>
      </p>
    </AuthShell>
  );
}
