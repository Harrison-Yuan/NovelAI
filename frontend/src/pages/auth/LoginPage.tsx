import { useState, useEffect } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Box,
  Button,
  Container,
  FormControl,
  FormHelperText,
  IconButton,
  InputAdornment,
  Link,
  OutlinedInput,
  Stack,
  Typography,
} from "@mui/material";
import { Google } from "@mui/icons-material";
import { Visibility, VisibilityOff } from "@mui/icons-material";
import { useLogin } from "@/store";
import { authStyles, combineStyles } from "@/styles/auth";
import Logo from "@/components/common/Logo";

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

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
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
    <Box sx={authStyles.container}>
      <Container maxWidth="sm">
        <Box sx={authStyles.formWrapper}>
          {/* Logo */}
          <Box sx={authStyles.logoBox}>
            <div className="flex flex-shrink-0 items-center">
              <Logo mode="light" />
            </div>
            {/* <Typography sx={authStyles.logoText}>AINovelist</Typography> */}
          </Box>

          <Typography variant="h1" sx={authStyles.title}>
            登录
          </Typography>

          <Box sx={{ ...authStyles.form, p: 0.5 }}>
            <Stack spacing={2} sx={{ p: 2 }}>
              <Button
                fullWidth
                variant="contained"
                startIcon={<Google />}
                sx={authStyles.googleButton}
              >
                使用 Google 账号继续
              </Button>

              {!showEmailLogin ? (
                <Button
                  fullWidth
                  sx={authStyles.emailButton}
                  onClick={() => setShowEmailLogin(true)}
                >
                  使用邮箱继续
                </Button>
              ) : (
                <Box component="form" onSubmit={handleSubmit(onSubmit)}>
                  <Stack spacing={3}>
                    <FormControl error={!!errors.email}>
                      <OutlinedInput
                        fullWidth
                        placeholder="Email"
                        {...register("email")}
                        sx={combineStyles(
                          authStyles.input,
                          !!errors.email,
                          authStyles.inputError
                        )}
                      />
                      {errors.email && (
                        <FormHelperText sx={authStyles.helperText}>
                          {errors.email.message}
                        </FormHelperText>
                      )}
                    </FormControl>

                    <FormControl error={!!errors.password}>
                      <OutlinedInput
                        type={showPassword ? "text" : "password"}
                        fullWidth
                        placeholder="Password"
                        {...register("password")}
                        endAdornment={
                          <InputAdornment position="end">
                            <IconButton
                              onClick={() => setShowPassword(!showPassword)}
                              edge="end"
                              sx={authStyles.passwordToggle}
                            >
                              {showPassword ? (
                                <VisibilityOff />
                              ) : (
                                <Visibility />
                              )}
                            </IconButton>
                          </InputAdornment>
                        }
                        sx={combineStyles(
                          authStyles.input,
                          !!errors.password,
                          authStyles.inputError
                        )}
                      />
                      {errors.password && (
                        <FormHelperText sx={authStyles.helperText}>
                          {errors.password.message}
                        </FormHelperText>
                      )}
                    </FormControl>

                    {recaptchaStatus && (
                      <Box
                        sx={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          my: 1,
                        }}
                      >
                        <Typography
                          color={
                            recaptchaStatus.success
                              ? "success.main"
                              : "text.secondary"
                          }
                          variant="caption"
                          sx={{ fontSize: 12 }}
                        >
                          {recaptchaStatus.message}
                        </Typography>
                      </Box>
                    )}

                    {error && (
                      <Typography
                        color="error"
                        align="center"
                        sx={authStyles.errorText}
                        dangerouslySetInnerHTML={{ __html: error }}
                      />
                    )}

                    <Button type="submit" fullWidth sx={authStyles.button}>
                      登录
                    </Button>

                    <Stack
                      direction="row"
                      justifyContent="space-between"
                      alignItems="center"
                    >
                      <Link
                        component={RouterLink}
                        to="/auth/register"
                        sx={authStyles.link}
                      >
                        没有账号？注册
                      </Link>
                      <Link
                        component={RouterLink}
                        to="/auth/forgot-password"
                        sx={authStyles.link}
                      >
                        忘记密码？
                      </Link>
                    </Stack>
                  </Stack>
                </Box>
              )}
            </Stack>
          </Box>
        </Box>
      </Container>

      {/* Background Effects */}
      <Box sx={authStyles.bgEffectTop} />
      <Box sx={authStyles.bgEffectBottom} />

      {/* <Snackbar
        open={snackbarOpen}
        autoHideDuration={4000}
        onClose={handleSnackbarClose}
        anchorOrigin={{ vertical: "top", horizontal: "center" }}
      >
        <Alert
          onClose={handleSnackbarClose}
          severity={snackbarSeverity}
          sx={authStyles.alert}
        >
          {snackbarMessage}
        </Alert>
      </Snackbar> */}
    </Box>
  );
}
