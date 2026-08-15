import { useState } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "framer-motion";
import { 
  EyeOutlined, 
  EyeInvisibleOutlined, 
  UserOutlined,
  LockOutlined,
  MailOutlined
} from "@ant-design/icons";

import { useRegister } from "@/store";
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

const registerSchema = z.object({
  name: z.string().min(2, "用户名至少需要2个字符"),
  email: z.string().email("请输入有效的邮箱地址"),
  password: z.string().min(6, "密码至少需要6个字符"),
});

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const register = useRegister();
  
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // 从URL中获取email参数
  const queryParams = new URLSearchParams(location.search);
  const emailFromURL = queryParams.get("email") || "";

  const form = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      name: "",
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
        username: data.name,
      });
      setSuccess("注册成功！正在跳转...");
      setTimeout(() => {
        navigate("/workspace");
      }, 1000);
    } catch (err: any) {
      setError(err.message || "注册失败");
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
            <h1 className="text-2xl font-bold text-gray-800 mb-2">注册</h1>
            <p className="text-gray-600 text-sm">
              已有账户？
              <Link to="/auth/login" className="text-blue-500 hover:text-blue-600 ml-1">
                立即登录
              </Link>
            </p>
          </div>

          {/* 邮箱注册表单 */}
          <Form {...form}>
            <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
              {/* 用户名输入框 */}
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormControl>
                      <Input
                        placeholder="用户名"
                        className="h-12 border-gray-300 focus:border-blue-500 focus:ring-blue-500"
                        prefix={<UserOutlined className="w-5 h-5 text-gray-400" />}
                        {...field}
                      />
                    </FormControl>
                    <FormMessage className="text-red-500" />
                  </FormItem>
                )}
              />
              
              {/* 邮箱输入框 */}
              <FormField
                control={form.control}
                name="email"
                render={({ field }) => (
                  <FormItem>
                    <FormControl>
                      <Input
                        placeholder="邮箱地址"
                        className="h-12 border-gray-300 focus:border-blue-500 focus:ring-blue-500"
                        prefix={<MailOutlined className="w-5 h-5 text-gray-400" />}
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
                        placeholder="密码（至少6位）"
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

              {/* 成功/错误信息 */}
              {error && (
                <div className="rounded-md bg-red-50 border border-red-200 p-3">
                  <div className="text-sm text-red-600">{error}</div>
                </div>
              )}
              
              {success && (
                <div className="rounded-md bg-green-50 border border-green-200 p-3">
                  <p className="text-sm text-green-600">{success}</p>
                </div>
              )}

              {/* 注册按钮 */}
              <Button 
                type="submit" 
                className="w-full h-12 bg-orange-500 hover:bg-orange-600 text-white font-medium text-lg"
              >
                注册
              </Button>
            </form>
          </Form>

          {/* 底部提示 */}
          <div className="mt-6 text-center text-xs text-gray-500">
            注册即表示同意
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
