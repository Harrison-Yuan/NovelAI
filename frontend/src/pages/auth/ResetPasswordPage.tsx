import { useState } from "react";
import {
  useNavigate,
  useSearchParams,
  Link as RouterLink,
} from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Box,
  Button,
  FormControl,
  FormHelperText,
  IconButton,
  InputAdornment,
  OutlinedInput,
  Stack,
  Typography,
  Container,
  Snackbar,
  Alert,
  AlertColor,
  Link,
} from "@mui/material";
import { Visibility, VisibilityOff } from "@mui/icons-material";
import { resetPassword } from "@/api/auth";
import { authStyles } from "@/styles/auth";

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

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const email = searchParams.get("email") || "";
  const code = searchParams.get("code") || "";
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [snackbarOpen, setSnackbarOpen] = useState(false);
  const [snackbarMessage, setSnackbarMessage] = useState("");
  const [snackbarSeverity, setSnackbarSeverity] =
    useState<AlertColor>("success");

  const {
    register: registerField,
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
      const result = await resetPassword(email, code, data.password);

      if (result.success) {
        setSnackbarMessage("密码重置成功！请使用新密码登录");
        setSnackbarSeverity("success");
        setSnackbarOpen(true);

        // 延迟跳转到登录页面
        setTimeout(() => {
          navigate("/auth/login");
        }, 2000);
      } else {
        setError(result.message || "密码重置失败，请重试");
        setSnackbarMessage(result.message || "密码重置失败，请重试");
        setSnackbarSeverity("error");
        setSnackbarOpen(true);
      }
    } catch (err: any) {
      setError(err.message || "密码重置失败，请重试");
      setSnackbarMessage(err.message || "密码重置失败，请重试");
      setSnackbarSeverity("error");
      setSnackbarOpen(true);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSnackbarClose = () => {
    setSnackbarOpen(false);
  };

  if (!email || !code) {
    return (
      <Box sx={authStyles.container}>
        <Container maxWidth="sm">
          <Box sx={authStyles.formWrapper}>
            <Box sx={authStyles.logoBox}>
              <Typography sx={authStyles.logoText}>AINovelist</Typography>
            </Box>

            <Typography variant="h1" sx={authStyles.title}>
              无效的重置链接
            </Typography>

            <Box sx={authStyles.form}>
              <Stack spacing={3}>
                <Typography sx={authStyles.linkText}>
                  您使用的重置链接无效或已过期，请重新发起密码重置请求。
                </Typography>
                <Button
                  component={RouterLink}
                  to="/auth/forgot-password"
                  sx={authStyles.button}
                >
                  返回找回密码
                </Button>
              </Stack>
            </Box>
          </Box>
        </Container>

        <Box sx={authStyles.bgEffectTop} />
        <Box sx={authStyles.bgEffectBottom} />
      </Box>
    );
  }

  return (
    <Box sx={authStyles.container}>
      <Container maxWidth="sm">
        <Box sx={authStyles.formWrapper}>
          <Box sx={authStyles.logoBox}>
            <Typography sx={authStyles.logoText}>AINovelist</Typography>
          </Box>

          <Typography variant="h1" sx={authStyles.title}>
            重置密码
          </Typography>

          <Box
            component="form"
            onSubmit={handleSubmit(onSubmit)}
            sx={authStyles.form}
          >
            <Stack spacing={3}>
              <Typography sx={authStyles.linkText}>
                为账号 {email} 设置新密码
              </Typography>

              {error && (
                <Typography
                  color="error"
                  align="center"
                  sx={authStyles.errorText}
                >
                  {error}
                </Typography>
              )}

              <FormControl error={!!errors.password}>
                <OutlinedInput
                  type={showPassword ? "text" : "password"}
                  fullWidth
                  placeholder="新密码"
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
                  sx={
                    errors.password
                      ? { ...authStyles.input, ...authStyles.inputError }
                      : authStyles.input
                  }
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
                  placeholder="确认新密码"
                  {...registerField("confirmPassword")}
                  sx={
                    errors.confirmPassword
                      ? { ...authStyles.input, ...authStyles.inputError }
                      : authStyles.input
                  }
                />
                {errors.confirmPassword && (
                  <FormHelperText sx={authStyles.helperText}>
                    {errors.confirmPassword.message}
                  </FormHelperText>
                )}
              </FormControl>

              <Button
                type="submit"
                fullWidth
                disabled={isSubmitting}
                sx={authStyles.button}
              >
                {isSubmitting ? "处理中..." : "重置密码"}
              </Button>

              <Typography variant="body2" sx={authStyles.linkText}>
                返回{" "}
                <Link
                  component={RouterLink}
                  to="/auth/login"
                  sx={authStyles.link}
                >
                  登录
                </Link>
              </Typography>
            </Stack>
          </Box>
        </Box>
      </Container>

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
