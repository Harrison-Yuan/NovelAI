import { useState, useEffect } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "framer-motion";
import { 
  EyeOutlined, 
  EyeInvisibleOutlined, 
  RightOutlined, 
  WechatOutlined,
  QqOutlined,
  GithubOutlined,
  GoogleOutlined,
  UserOutlined,
  LockOutlined,
  MailOutlined
} from "@ant-design/icons";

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
import { 
  wechatLogin, 
  qqLogin, 
  THIRD_PARTY_PLATFORMS 
} from "@/api/auth";

const registerSchema = z.object({
  name: z.string().min(2, "用户名至少需要2个字符"),
  email: z.string().email("请输入有效的邮箱地址"),
  password: z.string().min(6, "密码至少需要6个字符"),
});

type RegisterForm = z.infer<typeof registerSchema>;

// 第三方登录图标配置
const THIRD_PARTY_ICONS = {
  wechat: {
    icon: WechatOutlined,
    color: "#07C160",
    name: "微信",
    bgColor: "bg-green-500",
    hoverColor: "hover:bg-green-600"
  },
  qq: {
    icon: QqOutlined,
    color: "#12B7F5", 
    name: "QQ",
    bgColor: "bg-blue-500",
    hoverColor: "hover:bg-blue-600"
  },
  github: {
    icon: GithubOutlined,
    color: "#333333",
    name: "GitHub",
    bgColor: "bg-gray-800",
    hoverColor: "hover:bg-gray-900"
  },
  google: {
    icon: GoogleOutlined,
    color: "#4285F4",
    name: "Google",
    bgColor: "bg-blue-600",
    hoverColor: "hover:bg-blue-700"
  }
};

// 第三方登录图标按钮组件
interface ThirdPartyIconProps {
  provider: keyof typeof THIRD_PARTY_ICONS;
  onClick: () => void;
  loading?: boolean;
  disabled?: boolean;
}

const ThirdPartyIcon = ({ provider, onClick, loading, disabled }: ThirdPartyIconProps) => {
  const config = THIRD_PARTY_ICONS[provider];
  const IconComponent = config.icon;

  return (
    <motion.button
      whileHover={{ scale: 1.05 }}
      whileTap={{ scale: 0.95 }}
      onClick={onClick}
      disabled={disabled || loading}
      className={cn(
        "w-12 h-12 rounded-full flex items-center justify-center text-white transition-all duration-200 shadow-lg",
        config.bgColor,
        config.hoverColor,
        "disabled:opacity-50 disabled:cursor-not-allowed disabled:transform-none"
      )}
      title={`使用${config.name}注册`}
    >
      {loading ? (
        <div className="w-5 h-5 animate-spin rounded-full border-2 border-white border-t-transparent" />
      ) : (
        <IconComponent className="w-6 h-6" />
      )}
    </motion.button>
  );
};

export default function RegisterPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const register = useRegister();
  const sendCode = useSendCode();
  
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [showVerificationStep, setShowVerificationStep] = useState(false);
  const [verificationCode, setVerificationCode] = useState("");
  const [verificationEmail, setVerificationEmail] = useState("");
  const [verificationName, setVerificationName] = useState("");
  const [verificationPassword, setVerificationPassword] = useState("");
  const [resendDisabled, setResendDisabled] = useState(false);
  const [resendCountdown, setResendCountdown] = useState(0);
  const [isThirdPartyLoading, setIsThirdPartyLoading] = useState<string | null>(null);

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

  // 倒计时效果
  useEffect(() => {
    let timer: NodeJS.Timeout;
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
    try {
      await sendCode({ email: verificationEmail, type: "register" });
      setSuccess("验证码已重新发送！");
      setError("");
      setResendDisabled(true);
      setResendCountdown(60);
    } catch (err: any) {
      // 新增：邮箱已注册特殊提示
      if (err.message && err.message.includes("已注册")) {
        setError("该邮箱已注册，请直接登录或更换邮箱");
      } else {
        setError(err.message || "发送验证码失败");
      }
    }
  };

  const onSubmit = async (data: RegisterForm) => {
    try {
      setError("");
      setSuccess("");
      
      // 发送验证码
      await sendCode({ email: data.email, type: "register" });
      
      // 保存表单数据，进入验证步骤
      setVerificationEmail(data.email);
      setVerificationName(data.name);
      setVerificationPassword(data.password);
      setShowVerificationStep(true);
      setSuccess("验证码已发送到您的邮箱！");
      setResendDisabled(true);
      setResendCountdown(60);
    } catch (err: any) {
      // 新增：邮箱已注册特殊提示
      if (err.message && err.message.includes("已注册")) {
        setError("该邮箱已注册，请直接登录或更换邮箱");
      } else {
        setError(err.message || "发送验证码失败");
      }
    }
  };

  const handleRegister = async () => {
    if (verificationCode.length !== 6) {
      setError("请输入6位验证码");
      return;
    }

    try {
      setError("");
      await register({
        email: verificationEmail,
        password: verificationPassword,
        username: verificationName, // 修正参数名
        code: verificationCode,
      });
      setSuccess("注册成功！正在跳转...");
      setTimeout(() => {
        navigate("/workspace");
      }, 1000);
    } catch (err: any) {
      setError(err.message || "注册失败");
    }
  };

  // 第三方注册处理函数
  const handleThirdPartyRegister = async (provider: string, loginFn: () => Promise<void>) => {
    try {
      setIsThirdPartyLoading(provider);
      setError("");
      
      await loginFn();
      
      // 注意：由于第三方登录会跳转，这里的代码通常不会执行
    } catch (err: any) {
      console.error(`${provider}注册失败:`, err);
      setError(err.message || `${provider}注册失败，请重试`);
    } finally {
      setIsThirdPartyLoading(null);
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

          {!showVerificationStep ? (
            <>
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

              {/* 第三方注册图标 - 已屏蔽 */}
              {/* <div className="flex justify-center space-x-4 mb-6">
                <ThirdPartyIcon
                  provider="wechat"
                  onClick={() => handleThirdPartyRegister('wechat', wechatLogin)}
                  loading={isThirdPartyLoading === 'wechat'}
                  disabled={isThirdPartyLoading !== null}
                />
                <ThirdPartyIcon
                  provider="qq"
                  onClick={() => handleThirdPartyRegister('qq', qqLogin)}
                  loading={isThirdPartyLoading === 'qq'}
                  disabled={isThirdPartyLoading !== null}
                />
                <div className="w-12 h-12 rounded-full bg-gray-300 flex items-center justify-center cursor-not-allowed" title="GitHub注册（即将开放）">
                  <Github className="w-6 h-6 text-gray-500" />
                </div>
                <div className="w-12 h-12 rounded-full bg-gray-300 flex items-center justify-center cursor-not-allowed" title="Google注册（即将开放）">
                  <Chrome className="w-6 h-6 text-gray-500" />
                </div>
                <div className="w-12 h-12 rounded-full bg-gray-200 flex items-center justify-center cursor-pointer hover:bg-gray-300 transition-colors" title="更多注册方式">
                  <span className="text-gray-600 font-bold">•••</span>
                </div>
              </div> */}

              {/* 分割线 - 已屏蔽 */}
              {/* <div className="relative my-6">
                <div className="absolute inset-0 flex items-center">
                  <div className="w-full border-t border-gray-300"></div>
                </div>
                <div className="relative flex justify-center text-sm">
                  <span className="px-2 bg-white text-gray-500">或使用邮箱注册</span>
                </div>
              </div> */}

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
                            placeholder="密码"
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
                    获取验证码
                  </Button>
                </form>
              </Form>
            </>
          ) : (
            /* 验证码步骤 */
            <>
              {/* 标题 */}
              <div className="text-center mb-8">
                <h1 className="text-2xl font-bold text-gray-800 mb-3">验证邮箱</h1>
                <p className="text-gray-600 text-sm leading-relaxed">
                  我们已向 <span className="text-blue-600 font-semibold">{verificationEmail}</span> 发送了验证码
                </p>
              </div>

              <div className="space-y-6">
                {/* 验证码输入 */}
                <div className="flex justify-center">
                  <OtpInput 
                    value={verificationCode}
                    onChange={setVerificationCode}
                    length={6}
                  />
                </div>

                {/* 成功/错误信息 */}
                {error && (
                  <div className="rounded-lg bg-red-50 border border-red-200 p-4">
                    <p className="text-sm text-red-600 font-medium">{error}</p>
                  </div>
                )}
                
                {success && (
                  <div className="rounded-lg bg-blue-50 border border-blue-200 p-4">
                    <p className="text-sm text-blue-700 font-medium">{success}</p>
                  </div>
                )}

                {/* 重发验证码 */}
                <div className="text-center">
                  <button
                    onClick={handleResendCode}
                    disabled={resendDisabled}
                    className={cn(
                      "text-sm text-blue-600 hover:text-blue-700 font-medium transition-colors",
                      resendDisabled && "opacity-50 cursor-not-allowed text-gray-400"
                    )}
                  >
                    {resendDisabled ? `重新发送 (${resendCountdown}s)` : "重新发送验证码"}
                  </button>
                </div>

                {/* 操作按钮 */}
                <div className="space-y-3">
                  <Button 
                    onClick={handleRegister}
                    disabled={verificationCode.length !== 6}
                    className="w-full h-12 bg-orange-500 hover:bg-orange-600 text-white font-medium text-lg disabled:opacity-50"
                  >
                    完成注册
                    <RightOutlined className="ml-1 h-4 w-4" />
                  </Button>
                  
                  <Button
                    variant="outline"
                    onClick={() => setShowVerificationStep(false)}
                    className="w-full h-12 border-gray-300 text-gray-700 hover:bg-gray-50 hover:border-gray-400 transition-colors"
                  >
                    返回修改信息
                  </Button>
                </div>
              </div>
            </>
          )}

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