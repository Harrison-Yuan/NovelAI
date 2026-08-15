import { useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Box,
  Button,
  FormControl,
  FormHelperText,
  OutlinedInput,
  Stack,
  Typography,
  Container,
  Snackbar,
  Alert,
  AlertColor,
  Link,
} from "@mui/material";
import { forgotPassword } from "@/api/auth";
import { authStyles } from "@/styles/auth";

const forgotPasswordSchema = z.object({
  email: z.string().email("请输入有效的邮箱地址"),
});

type ForgotPasswordForm = z.infer<typeof forgotPasswordSchema>;

export default function ForgotPasswordPage() {
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [error, setError] = useState("");
  const [snackbarOpen, setSnackbarOpen] = useState(false);
  const [snackbarMessage, setSnackbarMessage] = useState("");
  const [snackbarSeverity, setSnackbarSeverity] =
    useState<AlertColor>("success");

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
        setSnackbarMessage("重置密码验证码已发送，请查收邮件并按照提示操作。");
        setSnackbarSeverity("success");
        setSnackbarOpen(true);
      } else {
        setError(result.message || "发送重置密码邮件失败，请稍后重试");
        setSnackbarMessage(result.message || "发送重置密码邮件失败，请稍后重试");
        setSnackbarSeverity("error");
        setSnackbarOpen(true);
      }
    } catch (err: any) {
      setError(err.message || "发送重置密码邮件失败，请稍后重试");
      setSnackbarMessage(err.message || "发送重置密码邮件失败，请稍后重试");
      setSnackbarSeverity("error");
      setSnackbarOpen(true);
    }
  };

  const handleSnackbarClose = () => {
    setSnackbarOpen(false);
  };

  if (isSubmitted) {
    return (
      <Box sx={authStyles.container}>
        <Container maxWidth="sm">
          <Box sx={authStyles.formWrapper}>
            <Box sx={authStyles.logoBox}>
              <Typography sx={authStyles.logoText}>AINovel</Typography>
            </Box>

            <Typography variant="h1" sx={authStyles.title}>
              邮件已发送
            </Typography>

            <Box sx={authStyles.form}>
              <Stack spacing={3}>
                <Typography>
                  我们已向您的邮箱发送了重置密码的链接，请查收邮件并按照提示操作。
                </Typography>
                <Stack
                  direction="row"
                  spacing={2}
                  justifyContent="center"
                  sx={{ mt: 3 }}
                >
                  <Button
                    onClick={() => setIsSubmitted(false)}
                    sx={authStyles.button}
                  >
                    重新发送
                  </Button>
                  <Button
                    component={RouterLink}
                    to="/auth/login"
                    sx={authStyles.button}
                  >
                    返回登录
                  </Button>
                </Stack>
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
            <Typography sx={authStyles.logoText}>AINovel</Typography>
          </Box>

          <Typography variant="h1" sx={authStyles.title}>
            找回密码
          </Typography>

          <Box
            component="form"
            onSubmit={handleSubmit(onSubmit)}
            sx={authStyles.form}
          >
            <Stack spacing={4}>
              <Typography sx={authStyles.linkText}>
                请输入您的注册邮箱，我们将向您发送重置密码的链接。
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

              <FormControl error={!!errors.email}>
                <OutlinedInput
                  id="email"
                  type="email"
                  placeholder="邮箱地址"
                  {...register("email")}
                  sx={
                    errors.email
                      ? { ...authStyles.input, ...authStyles.inputError }
                      : authStyles.input
                  }
                />
                {errors.email && (
                  <FormHelperText sx={authStyles.helperText}>
                    {errors.email.message}
                  </FormHelperText>
                )}
              </FormControl>

              <Button
                type="submit"
                fullWidth
                disabled={isSubmitting}
                sx={authStyles.button}
              >
                {isSubmitting ? "发送中..." : "发送重置链接"}
              </Button>

              <Typography variant="body2" sx={authStyles.linkText}>
                记起密码了？{" "}
                <Link
                  component={RouterLink}
                  to="/auth/login"
                  sx={authStyles.link}
                >
                  立即登录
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
