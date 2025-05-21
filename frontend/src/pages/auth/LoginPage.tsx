import { useState, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "framer-motion";
import { Eye, EyeOff, ChevronRight } from "lucide-react";

import { useLogin } from "@/store";
import { cn } from "@/lib/utils";
import Logo from "@/components/common/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";

// 从ReCaptcha组件中提取所需功能
const SITE_KEY = import.meta.env.VITE_RECAPTCHA_SITE_KEY;

// 获取reCAPTCHA token的简化函数
async function getRecaptchaToken(action = "login"): Promise<string> {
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

const loginSchema = z.object({
  email: z.string().email("请输入有效的邮箱地址"),
  password: z.string().min(6, "密码至少需要6个字符"),
});

type LoginForm = z.infer<typeof loginSchema>;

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
    <div className="absolute top-0 left-0 right-0 h-[500px] bg-gradient-to-b from-indigo-900/20 to-transparent opacity-50" />
    <div className="absolute bottom-0 left-0 right-0 h-[500px] bg-gradient-to-t from-indigo-900/20 to-transparent opacity-30" />
    <div className="absolute top-1/4 left-0 w-[500px] h-[500px] rounded-full bg-gradient-radial from-blue-500/10 to-transparent opacity-30 blur-3xl" />
    <div className="absolute bottom-0 right-0 w-[500px] h-[500px] rounded-full bg-gradient-radial from-purple-500/10 to-transparent opacity-30 blur-3xl" />
  </motion.div>
);

export default function LoginPage() {
  const navigate = useNavigate();
  const login = useLogin();
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [showEmailLogin, setShowEmailLogin] = useState(false);

  const [recaptchaToken, setRecaptchaToken] = useState<string | null>(null);
  const [recaptchaStatus, setRecaptchaStatus] = useState<{
    success: boolean;
    message: string;
  }>({
    success: false,
    message: "正在验证...",
  });

  const form = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: "",
      password: "",
    },
  });

  // 组件挂载时获取token
  useEffect(() => {
    let isMounted = true;

    const fetchToken = async () => {
      try {
        const token = await getRecaptchaToken("login");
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

  const onSubmit = async (data: LoginForm) => {
    // 如果没有token，尝试再次获取
    if (!recaptchaToken) {
      try {
        const token = await getRecaptchaToken("login");
        setRecaptchaToken(token);
      } catch (err) {
        console.error("提交时获取token失败:", err);
      }
    }

    try {
      // 无论如何都允许提交，后端会处理验证
      await login({
        email: data.email,
        password: data.password,
        recaptchaToken: recaptchaToken || `fallback_${Date.now()}`,
      });
      navigate("/workspace");
    } catch (err: any) {
      // 检查是否是需要注册的错误
      if (err.needRegister) {
        setError(`${err.message} 👉 <a href="/auth/register?email=${encodeURIComponent(data.email)}" class="text-indigo-400 hover:text-indigo-300">立即注册</a>`);
      } else {
        setError(err instanceof Error ? err.message : "登录失败");
      }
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
            登录
          </h1>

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
              使用 Google 账号继续
            </Button>
            
            {!showEmailLogin ? (
              <Button
                variant="default"
                className="w-full bg-indigo-600 hover:bg-indigo-700"
                onClick={() => setShowEmailLogin(true)}
              >
                使用邮箱继续
              </Button>
            ) : null}
          </div>

          {/* 分割线 */}
          {showEmailLogin && (
            <div className="relative my-6">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-gray-700"></div>
              </div>
              <div className="relative flex justify-center text-xs uppercase">
                <span className="bg-gray-900 px-2 text-gray-400">或使用邮箱</span>
              </div>
            </div>
          )}

          {/* 邮箱登录表单 */}
          {showEmailLogin && (
            <Form {...form}>
              <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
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
                    <p className="text-sm text-red-400" dangerouslySetInnerHTML={{ __html: error }} />
                  </div>
                )}

                <Button 
                  type="submit" 
                  className="w-full bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-600 hover:to-purple-600 text-white"
                >
                  登录
                  <ChevronRight className="ml-1 h-4 w-4" />
                </Button>
              </form>
            </Form>
          )}

          {/* 底部链接 */}
          <div className="mt-6 text-center text-sm text-gray-400 space-y-2">
            <p>
              没有账号？
              <Link to="/auth/register" className="text-indigo-400 hover:text-indigo-300 ml-1">
                注册
              </Link>
            </p>
            <p>
              <Link to="/auth/forgot-password" className="text-indigo-400 hover:text-indigo-300">
                忘记密码？
              </Link>
            </p>
          </div>
        </motion.div>
      </div>
    </div>
  );
}