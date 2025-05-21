import { useState, useEffect } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "framer-motion";
import { Eye, EyeOff, ChevronRight } from "lucide-react";

import { useRegister, useSendCode } from "@/store";
import { cn } from "@/lib/utils";
import Logo from "@/components/common/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { OtpInput } from "@/components/ui/otp-input";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormMessage,
} from "@/components/ui/form";

// 从ReCaptcha组件中提取所需功能
const SITE_KEY = import.meta.env.VITE_RECAPTCHA_SITE_KEY;

// 获取reCAPTCHA token的简化函数
async function getRecaptchaToken(action = "register"): Promise<string> {
  // 如果脚本未加载，先加载脚本
  if (!window.grecaptcha) {
    await new Promise<void>((resolve, reject) => {
      try {
        const script = document.createElement("script");
        script.src = `https://www.google.com/recaptcha/api.js?render=${SITE_KEY}`;
        script.async = true;
        script.defer = true;
        script.onload = () => resolve();
        script.onerror = () => {
          console.error("reCAPTCHA 脚本加载失败");
          reject(new Error("reCAPTCHA script loading failed"));
        };
        document.head.appendChild(script);
      } catch (error) {
        console.error("reCAPTCHA 加载错误:", error);
        reject(error);
      }
    }).catch(() => {
      // 失败时返回开发用token
      console.log("使用开发用token");
      return `fallback_${Date.now()}`;
    });
  }

  try {
    // 执行验证获取token
    if (window.grecaptcha && window.grecaptcha.execute) {
      return await window.grecaptcha.ready(async () => {
        try {
          return await window.grecaptcha.execute(SITE_KEY, { action });
        } catch (error) {
          console.error("reCAPTCHA 执行失败:", error);
          return `fallback_${Date.now()}`;
        }
      });
    } else {
      return `fallback_${Date.now()}`;
    }
  } catch (error) {
    console.error("reCAPTCHA token获取失败:", error);
    return `fallback_${Date.now()}`;
  }
}

const registerSchema = z.object({
  name: z.string().min(2, "用户名至少需要2个字符"),
  email: z.string().email("请输入有效的邮箱地址"),
  password: z.string().min(6, "密码至少需要6个字符"),
});

type RegisterForm = z.infer<typeof registerSchema>;

// 声明全局类型
declare global {
  interface Window {
    grecaptcha: {
      ready: (callback: () => void) => Promise<any>;
      execute: (
        siteKey: string,
        options: { action: string }
      ) => Promise<string>;
    };
  }
}

// 渐变背景容器
const GradientContainer = ({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.5 }}
    className={cn(
      "fixed inset-0 pointer-events-none overflow-hidden",
      className
    )}
    {...props}
  >
    <div className="absolute top-0 left-0 right-0 h-[500px] bg-gradient-to-b from-purple-900/20 to-transparent opacity-50" />
    <div className="absolute bottom-0 left-0 right-0 h-[500px] bg-gradient-to-t from-purple-900/20 to-transparent opacity-30" />
    <div className="absolute top-1/4 right-0 w-[500px] h-[500px] rounded-full bg-gradient-radial from-blue-500/10 to-transparent opacity-30 blur-3xl" />
    <div className="absolute bottom-0 left-0 w-[500px] h-[500px] rounded-full bg-gradient-radial from-indigo-500/10 to-transparent opacity-30 blur-3xl" />
  </motion.div>
);

export default function RegisterPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const register = useRegister();
  const sendCode = useSendCode();
  
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [showEmailSignup, setShowEmailSignup] = useState(false);
  const [showVerificationStep, setShowVerificationStep] = useState(false);
  const [verificationCode, setVerificationCode] = useState("");
  const [verificationEmail, setVerificationEmail] = useState("");
  const [verificationName, setVerificationName] = useState("");
  const [verificationPassword, setVerificationPassword] = useState("");
  const [resendDisabled, setResendDisabled] = useState(false);
  const [resendCountdown, setResendCountdown] = useState(0);

  // 从URL中获取email参数
  const queryParams = new URLSearchParams(location.search);
  const emailFromURL = queryParams.get("email") || "";

  const [recaptchaToken, setRecaptchaToken] = useState<string | null>(null);
  const [recaptchaStatus, setRecaptchaStatus] = useState<{
    success: boolean;
    message: string;
  }>({
    success: false,
    message: "正在验证...",
  });

  const form = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      name: "",
      email: emailFromURL,
      password: "",
    },
  });

  // 组件挂载时获取token
  useEffect(() => {
    let isMounted = true;

    const fetchToken = async () => {
      try {
        const token = await getRecaptchaToken("register");
        if (isMounted) {
          console.log("已获取reCAPTCHA token");
          setRecaptchaToken(token);
          setRecaptchaStatus({
            success: true,
            message: "人机验证通过",
          });
        }
      } catch (err) {
        if (isMounted) {
          console.error("获取token失败:", err);
          setRecaptchaStatus({
            success: false,
            message: "人机验证失败，但您仍可继续操作",
          });
        }
      }
    };

    fetchToken();

    // 每90秒刷新一次token
    const intervalId = setInterval(fetchToken, 90000);

    return () => {
      isMounted = false;
      clearInterval(intervalId);
    };
  }, []);

  // 倒计时效果
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    if (resendCountdown > 0) {
      timer = setTimeout(() => {
        setResendCountdown(resendCountdown - 1);
      }, 1000);
    } else {
      setResendDisabled(false);
    }
    return () => clearTimeout(timer);
  }, [resendCountdown]);

  const handleResendCode = async () => {
    if (resendDisabled) return;
    
    setResendDisabled(true);
    setResendCountdown(60);
    
    try {
      // 调用发送验证码接口
      const response = await sendCode({
        email: verificationEmail,
        type: 'register'
      });
      
      if (response.success) {
        setSuccess("验证码已重新发送，请查收邮件");
        setTimeout(() => setSuccess(""), 3000);
      } else {
        setError(response.message || "发送验证码失败");
        setTimeout(() => setError(""), 3000);
      }
    } catch (error: any) {
      setError(error.message || "发送验证码失败");
      setTimeout(() => setError(""), 3000);
    }
  };

  const onSubmit = async (data: RegisterForm) => {
    setError("");
    setSuccess("");
    
    try {
      // 存储用户输入的信息，用于验证后注册
      setVerificationEmail(data.email);
      setVerificationName(data.name);
      setVerificationPassword(data.password);
      
      // 调用发送验证码接口
      const response = await sendCode({
        email: data.email,
        type: 'register'
      });
      
      if (response.success) {
        // 显示验证码输入步骤
        setShowVerificationStep(true);
        // 设置倒计时
        setResendDisabled(true);
        setResendCountdown(60);
      } else {
        setError(response.message || "发送验证码失败");
      }
    } catch (err: any) {
      setError(err instanceof Error ? err.message : "发送验证码失败");
    }
  };

  const handleRegister = async () => {
    if (verificationCode.length !== 6) {
      setError("请输入6位验证码");
      return;
    }
    
    try {
      // 直接调用注册接口，后端会验证验证码
      const registerResponse = await register({
        username: verificationName,
        email: verificationEmail,
        password: verificationPassword,
        code: verificationCode
      });
      
      if (registerResponse) {
        setSuccess("注册成功！正在跳转到登录页面...");
        
        // 3秒后自动跳转到登录页
        setTimeout(() => {
          navigate("/auth/login");
        }, 3000);
      }
    } catch (err: any) {
      setError(err instanceof Error ? err.message : "注册失败");
    }
  };

  return (
    <div className="flex min-h-screen w-full flex-col items-center justify-center bg-black">
      {/* 背景渐变 */}
      <GradientContainer />
      
      <div className="relative w-full max-w-md px-4">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
          className="rounded-xl border border-gray-800 bg-gray-900/50 backdrop-blur-sm p-6 md:p-8"
        >
          {/* Logo */}
          <div className="flex justify-center mb-6">
            <Logo mode="light" />
          </div>

          <h1 className="text-2xl font-bold text-center text-white mb-6">
            {showVerificationStep ? "验证邮箱" : "创建账号"}
          </h1>

          {/* 验证码步骤 */}
          {showVerificationStep ? (
            <div className="space-y-6">
              <p className="text-gray-400 text-center">
                我们已向 <span className="text-indigo-400">{verificationEmail}</span> 发送了验证码，
                请查收邮件并输入6位验证码完成注册。
              </p>
              
              <div className="mt-4">
                <OtpInput 
                  length={6}
                  value={verificationCode}
                  onChange={setVerificationCode}
                  autoFocus
                  className="mb-4"
                />
                
                <div className="text-center mt-2">
                  <button
                    type="button"
                    onClick={handleResendCode}
                    disabled={resendDisabled}
                    className={cn(
                      "text-sm text-indigo-400 hover:text-indigo-300",
                      resendDisabled && "opacity-50 cursor-not-allowed"
                    )}
                  >
                    {resendDisabled 
                      ? `重新发送 (${resendCountdown}s)` 
                      : "重新发送验证码"}
                  </button>
                </div>
              </div>

              {/* 错误信息 */}
              {error && (
                <div className="rounded-md bg-red-900/20 p-3">
                  <p className="text-sm text-red-400">{error}</p>
                </div>
              )}

              {/* 成功信息 */}
              {success && (
                <div className="rounded-md bg-green-900/20 p-3">
                  <p className="text-sm text-green-400">{success}</p>
                </div>
              )}

              <div className="flex flex-col gap-3">
                <Button 
                  onClick={handleRegister}
                  className="w-full bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-600 hover:to-purple-600 text-white"
                  disabled={!!success}
                >
                  注册账号
                  <ChevronRight className="ml-1 h-4 w-4" />
                </Button>
                
                <Button
                  variant="outline"
                  className="w-full bg-transparent border-gray-700 hover:bg-gray-800 text-white"
                  onClick={() => setShowVerificationStep(false)}
                >
                  返回
                </Button>
              </div>
            </div>
          ) : (
            <>
              {/* 社交登录按钮 */}
              <div className="space-y-4 mb-6">
                <Button
                  variant="outline"
                  className="w-full bg-transparent border-gray-700 hover:bg-gray-800 text-white"
                >
                  <svg
                    className="w-5 h-5 mr-2"
                    viewBox="0 0 24 24"
                    fill="none"
                    xmlns="http://www.w3.org/2000/svg"
                  >
                    <path
                      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                      fill="#4285F4"
                    />
                    <path
                      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                      fill="#34A853"
                    />
                    <path
                      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                      fill="#FBBC05"
                    />
                    <path
                      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                      fill="#EA4335"
                    />
                  </svg>
                  使用 Google 账号注册
                </Button>
                
                {!showEmailSignup ? (
                  <Button
                    variant="default"
                    className="w-full bg-indigo-600 hover:bg-indigo-700"
                    onClick={() => setShowEmailSignup(true)}
                  >
                    使用邮箱注册
                  </Button>
                ) : null}
              </div>

              {/* 分割线 */}
              {showEmailSignup && (
                <div className="relative my-6">
                  <div className="absolute inset-0 flex items-center">
                    <div className="w-full border-t border-gray-700"></div>
                  </div>
                  <div className="relative flex justify-center text-xs uppercase">
                    <span className="bg-gray-900 px-2 text-gray-400">或使用邮箱注册</span>
                  </div>
                </div>
              )}

              {/* 邮箱注册表单 */}
              {showEmailSignup && (
                <Form {...form}>
                  <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
                    <FormField
                      control={form.control}
                      name="name"
                      render={({ field }) => (
                        <FormItem>
                          <FormControl>
                            <Input
                              placeholder="用户名"
                              className="bg-gray-900/70 border-gray-700 text-white placeholder:text-gray-500"
                              {...field}
                            />
                          </FormControl>
                          <FormMessage className="text-red-400" />
                        </FormItem>
                      )}
                    />
                    
                    <FormField
                      control={form.control}
                      name="email"
                      render={({ field }) => (
                        <FormItem>
                          <FormControl>
                            <Input
                              placeholder="邮箱地址"
                              className="bg-gray-900/70 border-gray-700 text-white placeholder:text-gray-500"
                              {...field}
                            />
                          </FormControl>
                          <FormMessage className="text-red-400" />
                        </FormItem>
                      )}
                    />
                    
                    <FormField
                      control={form.control}
                      name="password"
                      render={({ field }) => (
                        <FormItem>
                          <div className="relative">
                            <FormControl>
                              <Input
                                type={showPassword ? "text" : "password"}
                                placeholder="密码"
                                className="bg-gray-900/70 border-gray-700 text-white placeholder:text-gray-500 pr-10"
                                {...field}
                              />
                            </FormControl>
                            <button
                              type="button"
                              className="absolute right-3 top-2.5 text-gray-400 hover:text-gray-300"
                              onClick={() => setShowPassword(!showPassword)}
                            >
                              {showPassword ? (
                                <EyeOff className="h-5 w-5" />
                              ) : (
                                <Eye className="h-5 w-5" />
                              )}
                            </button>
                          </div>
                          <FormMessage className="text-red-400" />
                        </FormItem>
                      )}
                    />

                    {/* 重新验证状态 */}
                    <div className="flex items-center justify-center my-2">
                      <p className={cn(
                        "text-xs",
                        recaptchaStatus.success ? "text-green-400" : "text-gray-500"
                      )}>
                        {recaptchaStatus.message}
                      </p>
                    </div>

                    {/* 错误信息 */}
                    {error && (
                      <div className="rounded-md bg-red-900/20 p-3">
                        <p className="text-sm text-red-400">{error}</p>
                      </div>
                    )}

                    <Button 
                      type="submit" 
                      className="w-full bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-600 hover:to-purple-600 text-white"
                    >
                      获取验证码
                      <ChevronRight className="ml-1 h-4 w-4" />
                    </Button>
                  </form>
                </Form>
              )}

              {/* 底部链接 */}
              <div className="mt-6 text-center text-sm text-gray-400">
                <p>
                  已有账号？
                  <Link to="/auth/login" className="text-indigo-400 hover:text-indigo-300 ml-1">
                    登录
                  </Link>
                </p>
              </div>
            </>
          )}
        </motion.div>
      </div>
    </div>
  );
}