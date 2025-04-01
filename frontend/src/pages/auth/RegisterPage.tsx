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
  Snackbar,
  Alert,
} from "@mui/material";
import { Visibility, VisibilityOff } from "@mui/icons-material";
import { useRegister, useSendCode } from "@/store";
import { authStyles, combineStyles } from "@/styles/auth";
import Logo from "@/components/common/Logo";
const registerSchema = z
  .object({
    email: z.string().email("请输入有效的邮箱地址"),
    password: z.string().min(6, "密码至少需要6个字符"),
    confirmPassword: z.string(),
    code: z.string().length(6, "验证码必须是6位数字"),
    username: z.string().min(2, "用户名至少需要2个字符").optional(),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "两次输入的密码不一致",
    path: ["confirmPassword"],
  });

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const navigate = useNavigate();
  const register = useRegister();
  const sendCode = useSendCode();
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const [snackbarOpen, setSnackbarOpen] = useState(false);
  const [snackbarMessage, setSnackbarMessage] = useState("");
  const [snackbarSeverity, setSnackbarSeverity] = useState<"success" | "error">(
    "success"
  );

  const {
    register: registerField,
    handleSubmit,
    formState: { errors },
    watch,
    setValue,
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      username: "",
    },
  });

  const email = watch("email");

  useEffect(() => {
    let timer: NodeJS.Timeout;
    if (countdown > 0) {
      timer = setTimeout(() => setCountdown(countdown - 1), 1000);
    }
    return () => {
      if (timer) clearTimeout(timer);
    };
  }, [countdown]);

  const handleSendVerificationCode = async () => {
    if (!email) {
      setSnackbarMessage("请先输入邮箱地址");
      setSnackbarSeverity("error");
      setSnackbarOpen(true);
      return;
    }

    try {
      setIsLoading(true);
      const data = await sendCode({
        email,
        type: "register",
      });
      console.log(data);
      if (data.success) {
        setSnackbarMessage(`验证码已发送到 ${email}，请查收`);
        setSnackbarSeverity("success");
        setSnackbarOpen(true);
        setCountdown(60);
      } else {
        setSnackbarMessage("验证码发送失败，请稍后重试");
        setSnackbarSeverity("error");
        setSnackbarOpen(true);
      }
    } catch (error: any) {
      console.error("验证码发送失败:", error);
      setSnackbarMessage(error.message || "验证码发送失败，请稍后重试");
      setSnackbarSeverity("error");
      setSnackbarOpen(true);
    } finally {
      setIsLoading(false);
    }
  };

  const handleRegisterSubmit = async (data: RegisterForm) => {
    try {
      setIsLoading(true);
      setError("");

      // 设置默认用户名（如果未提供）
      const username = data.username || data.email.split("@")[0];

      const success = await register({
        email: data.email,
        password: data.password,
        code: data.code,
        username: username,
      });

      if (success) {
        setSnackbarMessage("注册成功！正在跳转到登录页面...");
        setSnackbarSeverity("success");
        setSnackbarOpen(true);

        // 延迟跳转到登录页面
        setTimeout(() => {
          navigate("/auth/login");
        }, 1500);
      } else {
        setError("注册失败，请检查您的信息");
        setSnackbarMessage("注册失败，请检查您的信息");
        setSnackbarSeverity("error");
        setSnackbarOpen(true);
      }
    } catch (err: any) {
      console.error("注册失败:", err);
      setError(err.message || "注册失败，该邮箱可能已被注册");
      setSnackbarMessage(err.message || "注册失败，该邮箱可能已被注册");
      setSnackbarSeverity("error");
      setSnackbarOpen(true);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSnackbarClose = () => {
    setSnackbarOpen(false);
  };

  return (
    <Box sx={authStyles.container}>
      <Container maxWidth="sm">
        <Box sx={authStyles.formWrapper}>
          {/* Logo */}
          {/* <Box sx={authStyles.logoBox}>
            <Typography sx={authStyles.logoText}>AINovelist</Typography>
          </Box> */}
          <Box sx={authStyles.logoBox}>
            <div className="flex flex-shrink-0 items-center">
              <Logo mode="light" />
            </div>
            {/* <Typography sx={authStyles.logoText}>AINovelist</Typography> */}
          </Box>
          <Typography variant="h1" sx={authStyles.title}>
            创建账号
          </Typography>

          <Box
            component="form"
            onSubmit={handleSubmit(handleRegisterSubmit)}
            sx={authStyles.form}
          >
            <Stack spacing={3} mb={4}>
              <FormControl error={!!errors.email}>
                <OutlinedInput
                  fullWidth
                  placeholder="Email"
                  {...registerField("email")}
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
              <FormControl error={!!errors.username}>
                <OutlinedInput
                  fullWidth
                  placeholder="用户名"
                  {...registerField("username")}
                  sx={combineStyles(
                    authStyles.input,
                    !!errors.username,
                    authStyles.inputError
                  )}
                />
                {errors.username && (
                  <FormHelperText sx={authStyles.helperText}>
                    {errors.username.message}
                  </FormHelperText>
                )}
              </FormControl>

              <FormControl error={!!errors.password}>
                <OutlinedInput
                  type={showPassword ? "text" : "password"}
                  fullWidth
                  placeholder="密码"
                  {...registerField("password")}
                  endAdornment={
                    <InputAdornment position="end">
                      <IconButton
                        onClick={() => setShowPassword(!showPassword)}
                        edge="end"
                        sx={authStyles.passwordToggle}
                      >
                        {showPassword ? <VisibilityOff /> : <Visibility />}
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

              <FormControl error={!!errors.confirmPassword}>
                <OutlinedInput
                  type={showPassword ? "text" : "password"}
                  fullWidth
                  placeholder="确认密码"
                  {...registerField("confirmPassword")}
                  sx={combineStyles(
                    authStyles.input,
                    !!errors.confirmPassword,
                    authStyles.inputError
                  )}
                />
                {errors.confirmPassword && (
                  <FormHelperText sx={authStyles.helperText}>
                    {errors.confirmPassword.message}
                  </FormHelperText>
                )}
              </FormControl>

              <FormControl error={!!errors.code}>
                <Stack direction="row" spacing={1}>
                  <OutlinedInput
                    fullWidth
                    placeholder="验证码"
                    {...registerField("code")}
                    sx={
                      errors.code
                        ? { ...authStyles.input, ...authStyles.inputError }
                        : authStyles.input
                    }
                  />
                  <Button
                    disabled={countdown > 0 || isLoading}
                    onClick={handleSendVerificationCode}
                    sx={authStyles.codeButton}
                  >
                    {countdown > 0 ? `${countdown}秒后重发` : "发送验证码"}
                  </Button>
                </Stack>
                {errors.code && (
                  <FormHelperText sx={authStyles.helperText}>
                    {errors.code.message}
                  </FormHelperText>
                )}
              </FormControl>
            </Stack>

            <Button
              type="submit"
              fullWidth
              disabled={isLoading}
              sx={authStyles.button}
            >
              {isLoading ? "处理中..." : "注册"}
            </Button>

            {error && (
              <Typography
                color="error"
                align="center"
                sx={authStyles.errorText}
              >
                {error}
              </Typography>
            )}

            <Typography variant="body2" sx={authStyles.linkText}>
              已有账号？{" "}
              <Link
                component={RouterLink}
                to="/auth/login"
                sx={authStyles.link}
              >
                登录
              </Link>
            </Typography>
          </Box>
        </Box>
      </Container>

      {/* Background Effects */}
      <Box sx={authStyles.bgEffectTop} />
      <Box sx={authStyles.bgEffectBottom} />

      <Snackbar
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
      </Snackbar>
    </Box>
  );
}
