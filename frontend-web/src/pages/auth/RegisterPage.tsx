import { useState } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Mail, Lock, Eye, EyeOff } from "lucide-react";

import { useRegister } from "@/store";
import AuthShell from "@/components/common/AuthShell";
import { Button } from "@/components/ui/button";

const registerSchema = z.object({
  email: z.string().email("请输入有效的邮箱地址"),
  password: z.string().min(6, "密码至少需要6个字符"),
});

type RegisterForm = z.infer<typeof registerSchema>;

const inputClass =
  "w-full h-12 rounded-xl bg-surface-2 border border-line-2 pl-11 pr-11 text-sm text-ink-primary placeholder:text-ink-tertiary outline-none transition-colors duration-200 focus:border-brand-400 focus:ring-2 focus:ring-brand-400/20";

export default function RegisterPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const register = useRegister();

  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // 从URL中获取email与redirect参数
  const queryParams = new URLSearchParams(location.search);
  const emailFromURL = queryParams.get("email") || "";
  const redirectTo = queryParams.get("redirect") || "/";

  const form = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      email: emailFromURL,
      password: "",
    },
  });

  const onSubmit = async (data: RegisterForm) => {
    try {
      setError("");
      setSuccess("");
      await register({
        email: data.email,
        password: data.password,
      });
      setSuccess("注册成功！正在跳转...");
      setTimeout(() => {
        navigate(redirectTo, { replace: true });
      }, 1000);
    } catch (err: any) {
      setError(err.message || "注册失败");
    }
  };

  const loginRedirect =
    redirectTo !== "/" ? `?redirect=${encodeURIComponent(redirectTo)}` : "";

  return (
    <AuthShell
      title="注册"
      subtitle={
        <>
          已有账户？
          <Link
            to={`/auth/login${loginRedirect}`}
            className="text-brand-400 hover:text-brand-300 ml-1 transition-colors duration-200"
          >
            立即登录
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
              placeholder="密码（至少6位）"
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

        {/* 成功/错误信息 */}
        {error && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-3">
            <div className="text-sm text-red-400">{error}</div>
          </div>
        )}

        {success && (
          <div className="rounded-xl bg-green-500/10 border border-green-500/20 p-3">
            <p className="text-sm text-green-400">{success}</p>
          </div>
        )}

        {/* 注册按钮 */}
        <Button type="submit" variant="gradient" size="xl" className="w-full rounded-full">
          注册
        </Button>
      </form>

      {/* 底部提示 */}
      <p className="mt-6 text-center text-xs text-ink-tertiary">
        注册即表示同意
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
