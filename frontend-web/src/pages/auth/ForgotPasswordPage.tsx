import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Mail, ArrowLeft, CheckCircle2 } from "lucide-react";

import { forgotPassword } from "@/api/auth";
import AuthShell from "@/components/common/AuthShell";
import { Button } from "@/components/ui/button";

const forgotPasswordSchema = z.object({
  email: z.string().email("请输入有效的邮箱地址"),
});

type ForgotPasswordForm = z.infer<typeof forgotPasswordSchema>;

const inputClass =
  "w-full h-12 rounded-xl bg-surface-2 border border-line-2 pl-11 text-sm text-ink-primary placeholder:text-ink-tertiary outline-none transition-colors duration-200 focus:border-brand-400 focus:ring-2 focus:ring-brand-400/20";

export default function ForgotPasswordPage() {
  const navigate = useNavigate();
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [error, setError] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotPasswordForm>({
    resolver: zodResolver(forgotPasswordSchema),
  });

  const onSubmit = async (data: ForgotPasswordForm) => {
    try {
      setError("");
      const result = await forgotPassword(data.email);

      if (result.success) {
        setIsSubmitted(true);
      } else {
        setError(result.message || "发送重置密码邮件失败，请稍后重试");
      }
    } catch (err: any) {
      setError(err.message || "发送重置密码邮件失败，请稍后重试");
    }
  };

  if (isSubmitted) {
    return (
      <AuthShell title="邮件已发送">
        <div className="flex flex-col items-center text-center">
          <CheckCircle2 className="h-14 w-14 text-green-400 mb-5" />
          <p className="text-sm text-ink-secondary leading-relaxed mb-8">
            我们已向您的邮箱发送了重置密码的链接，请查收邮件并按照提示操作。
          </p>
          <div className="flex flex-col w-full gap-3">
            <Button
              type="button"
              variant="gradient"
              size="xl"
              className="w-full rounded-full"
              onClick={() => setIsSubmitted(false)}
            >
              重新发送
            </Button>
            <Button
              type="button"
              variant="outline"
              size="xl"
              className="w-full rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white"
              onClick={() => navigate("/auth/login")}
            >
              返回登录
            </Button>
          </div>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="找回密码"
      subtitle={
        <>
          请输入您的注册邮箱，我们将向您发送重置密码的链接。
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {error && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-3">
            <p className="text-sm text-red-400">{error}</p>
          </div>
        )}

        {/* 邮箱输入框 */}
        <div>
          <div className="relative">
            <Mail className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-ink-tertiary pointer-events-none" />
            <input
              type="email"
              placeholder="邮箱地址"
              className={inputClass}
              {...register("email")}
            />
          </div>
          {errors.email && (
            <p className="mt-1.5 text-xs text-red-400">{errors.email.message}</p>
          )}
        </div>

        <Button
          type="submit"
          variant="gradient"
          size="xl"
          className="w-full rounded-full"
          disabled={isSubmitting}
        >
          {isSubmitting ? "发送中..." : "发送重置链接"}
        </Button>

        <Link
          to="/auth/login"
          className="flex items-center justify-center gap-1.5 text-sm text-ink-secondary hover:text-white transition-colors duration-200"
        >
          <ArrowLeft className="h-4 w-4" />
          返回登录
        </Link>
      </form>
    </AuthShell>
  );
}
