import { useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Lock, Eye, EyeOff, CheckCircle2, AlertTriangle } from "lucide-react";

import { resetPassword } from "@/api/auth";
import AuthShell from "@/components/common/AuthShell";
import { Button } from "@/components/ui/button";

const resetSchema = z
  .object({
    password: z.string().min(6, "密码至少需要6个字符"),
    confirmPassword: z.string(),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "两次输入的密码不一致",
    path: ["confirmPassword"],
  });

type ResetForm = z.infer<typeof resetSchema>;

const inputClass =
  "w-full h-12 rounded-xl bg-surface-2 border border-line-2 pl-11 pr-11 text-sm text-ink-primary placeholder:text-ink-tertiary outline-none transition-colors duration-200 focus:border-brand-400 focus:ring-2 focus:ring-brand-400/20";

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const email = searchParams.get("email") || "";
  const code = searchParams.get("code") || "";
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ResetForm>({
    resolver: zodResolver(resetSchema),
  });

  const onSubmit = async (data: ResetForm) => {
    if (!email || !code) {
      setError("无效的重置链接，请重新请求");
      return;
    }

    try {
      setIsSubmitting(true);
      setError("");
      setSuccess("");
      const result = await resetPassword(email, code, data.password);

      if (result.success) {
        setSuccess("密码重置成功！正在跳转登录...");
        // 延迟跳转到登录页面
        setTimeout(() => {
          navigate("/auth/login");
        }, 1500);
      } else {
        setError(result.message || "密码重置失败，请重试");
      }
    } catch (err: any) {
      setError(err.message || "密码重置失败，请重试");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!email || !code) {
    return (
      <AuthShell title="无效的重置链接">
        <div className="flex flex-col items-center text-center">
          <AlertTriangle className="h-14 w-14 text-yellow-400 mb-5" />
          <p className="text-sm text-ink-secondary leading-relaxed mb-8">
            您使用的重置链接无效或已过期，请重新发起密码重置请求。
          </p>
          <Button
            variant="gradient"
            size="xl"
            className="w-full rounded-full"
            onClick={() => navigate("/auth/forgot-password")}
          >
            返回找回密码
          </Button>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="重置密码"
      subtitle={
        <>
          为账号{" "}
          <span className="text-ink-primary font-medium">{email}</span>{" "}
          设置新密码
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {error && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-3">
            <p className="text-sm text-red-400">{error}</p>
          </div>
        )}

        {success && (
          <div className="rounded-xl bg-green-500/10 border border-green-500/20 p-3">
            <p className="text-sm text-green-400">{success}</p>
          </div>
        )}

        {/* 新密码 */}
        <div>
          <div className="relative">
            <Lock className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-ink-tertiary pointer-events-none" />
            <input
              type={showPassword ? "text" : "password"}
              placeholder="新密码"
              className={inputClass}
              {...register("password")}
            />
            <button
              type="button"
              className="absolute right-4 top-1/2 -translate-y-1/2 text-ink-tertiary hover:text-ink-primary transition-colors duration-200"
              onClick={() => setShowPassword(!showPassword)}
            >
              {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          </div>
          {errors.password && (
            <p className="mt-1.5 text-xs text-red-400">{errors.password.message}</p>
          )}
        </div>

        {/* 确认新密码 */}
        <div>
          <div className="relative">
            <Lock className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-ink-tertiary pointer-events-none" />
            <input
              type={showPassword ? "text" : "password"}
              placeholder="确认新密码"
              className={inputClass}
              {...register("confirmPassword")}
            />
          </div>
          {errors.confirmPassword && (
            <p className="mt-1.5 text-xs text-red-400">{errors.confirmPassword.message}</p>
          )}
        </div>

        <Button
          type="submit"
          variant="gradient"
          size="xl"
          className="w-full rounded-full"
          disabled={isSubmitting}
        >
          {isSubmitting ? "处理中..." : "重置密码"}
        </Button>

        <Link
          to="/auth/login"
          className="flex items-center justify-center gap-1.5 text-sm text-ink-secondary hover:text-white transition-colors duration-200"
        >
          <CheckCircle2 className="h-4 w-4" />
          返回登录
        </Link>
      </form>
    </AuthShell>
  );
}
