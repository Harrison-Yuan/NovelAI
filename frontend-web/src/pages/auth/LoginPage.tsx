import { useState, useEffect } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "framer-motion";
import { 
  EyeOutlined, 
  EyeInvisibleOutlined, 
  UserOutlined,
  LockOutlined
} from "@ant-design/icons";

import { useLogin } from "@/store";
import Logo from "@/components/common/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormMessage,
} from "@/components/ui/form";

const loginSchema = z.object({
  email: z.string().email("请输入有效的邮箱地址"),
  password: z.string().min(6, "密码至少需要6个字符"),
});

type LoginForm = z.infer<typeof loginSchema>;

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
      const redirectTo = searchParams.get('redirect') || '/workspace';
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

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
          className="bg-white rounded-lg shadow-xl p-8"
        >
          {/* Logo */}
          <div className="flex justify-center mb-6">
            <Logo mode="dark" />
          </div>

          {/* 标题 */}
          <div className="text-center mb-8">
            <h1 className="text-2xl font-bold text-gray-800 mb-2">登录</h1>
            <p className="text-gray-600 text-sm">
              没有账户？
              <Link
                to={`/auth/register${searchParams.get("redirect") ? `?redirect=${encodeURIComponent(searchParams.get("redirect")!)}` : ""}`}
                className="text-blue-500 hover:text-blue-600 ml-1"
              >
                点此注册
              </Link>
            </p>
          </div>

          {/* 登录表单 */}
          <Form {...form}>
            <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
              {/* 邮箱输入框 */}
              <FormField
                control={form.control}
                name="email"
                render={({ field }) => (
                  <FormItem>
                    <FormControl>
                      <Input
                        placeholder="手机/邮箱/个人空间地址"
                        className="h-12 border-gray-300 focus:border-blue-500 focus:ring-blue-500"
                        prefix={<UserOutlined className="w-5 h-5 text-gray-400" />}
                        {...field}
                      />
                    </FormControl>
                    <FormMessage className="text-red-500" />
                  </FormItem>
                )}
              />
              
              {/* 密码输入框 */}
              <FormField
                control={form.control}
                name="password"
                render={({ field }) => (
                  <FormItem>
                    <FormControl>
                      <Input
                        type={showPassword ? "text" : "password"}
                        placeholder="请输入密码"
                        className="h-12 border-gray-300 focus:border-blue-500 focus:ring-blue-500"
                        prefix={<LockOutlined className="w-5 h-5 text-gray-400" />}
                        suffix={
                          <button
                            type="button"
                            className="text-gray-400 hover:text-gray-600"
                            onClick={() => setShowPassword(!showPassword)}
                          >
                            {showPassword ? (
                              <EyeInvisibleOutlined className="h-5 w-5" />
                            ) : (
                              <EyeOutlined className="h-5 w-5" />
                            )}
                          </button>
                        }
                        {...field}
                      />
                    </FormControl>
                    <FormMessage className="text-red-500" />
                  </FormItem>
                )}
              />

              {/* 记住我和忘记密码 */}
              <div className="flex items-center justify-between">
                <label className="flex items-center">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                  />
                  <span className="ml-2 text-sm text-gray-600">记住我</span>
                </label>
                <Link
                  to="/auth/forgot-password"
                  className="text-sm text-blue-500 hover:text-blue-600"
                >
                  忘记密码？
                </Link>
              </div>

              {/* 错误信息 */}
              {error && (
                <div className="rounded-md bg-red-50 border border-red-200 p-3">
                  <p className="text-sm text-red-600" dangerouslySetInnerHTML={{ __html: error }} />
                </div>
              )}

              {/* 登录按钮 */}
              <Button 
                type="submit" 
                className="w-full h-12 bg-orange-500 hover:bg-orange-600 text-white font-medium text-lg"
              >
                登录
              </Button>
            </form>
          </Form>

          {/* 底部提示 */}
          <div className="mt-6 text-center text-xs text-gray-500">
            登录即表示同意
            <Link to="/terms" className="text-blue-500 hover:text-blue-600 mx-1">
              用户协议
            </Link>
            和
            <Link to="/privacy" className="text-blue-500 hover:text-blue-600 mx-1">
              隐私政策
            </Link>
          </div>
        </motion.div>
      </div>
    </div>
  );
}