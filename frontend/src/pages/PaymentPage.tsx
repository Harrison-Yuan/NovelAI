import { useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import {
  Container,
  Typography,
  Box,
  Grid,
  Paper,
  Button,
  Divider,
  Alert,
  Stack,
  CircularProgress,
} from "@mui/material";
import { styled } from "@mui/material/styles";
import { AlipayCircleOutlined, WechatOutlined } from "@ant-design/icons";
import { createPayment, PaymentMethod, BillingCycle, SubscriptionPlan } from "../api/payment";

const PaymentMethodButton = styled(Button)(({ theme }) => ({
  padding: theme.spacing(2),
  borderRadius: theme.spacing(1),
  display: "flex",
  flexDirection: "column",
  alignItems: "center",
  justifyContent: "center",
  height: "120px",
  transition: "all 0.3s",
  "&:hover": {
    transform: "translateY(-4px)",
    boxShadow: theme.shadows[4],
  },
}));

const AlipayIcon = styled(AlipayCircleOutlined)({
  fontSize: "2.5rem",
  color: "#1677FF",
});

const WechatIcon = styled(WechatOutlined)({
  fontSize: "2.5rem",
  color: "#07C160",
});

export default function PaymentPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectedMethod, setSelectedMethod] = useState("");

  // Get parameters from URL
  const plan = searchParams.get("plan") || "pro";
  const cycle = searchParams.get("cycle") || "monthly";
  const amount = searchParams.get("amount") || getPlanPrice(plan, cycle);

  function getPlanPrice(planType: string, billingCycle: string): string {
    const prices = {
      pro: {
        monthly: "49",
        yearly: "468", // 39 * 12 = 468
      },
      enterprise: {
        monthly: "199",
        yearly: "1908", // 159 * 12 = 1908
      },
    };

    return prices[planType as keyof typeof prices]?.[billingCycle as keyof typeof prices["pro"]] || "0";
  }

  async function handlePayment(method: string) {
    setSelectedMethod(method);
    setLoading(true);
    setError("");

    try {
      // Get the window URL origin for the return URL
      const returnUrl = window.location.origin + "/payment/callback";

      // 使用API客户端创建支付
      const paymentData = await createPayment({
        payment_method: method as PaymentMethod,
        amount: parseFloat(amount),
        return_url: returnUrl,
        billing_cycle: cycle as BillingCycle,
        plan: plan as SubscriptionPlan,
      });
      
      if (paymentData.payment_url) {
        // Redirect to the payment URL
        window.location.href = paymentData.payment_url;
      } else {
        setError("无法获取支付链接，请稍后再试");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "支付过程中出现错误");
    } finally {
      setLoading(false);
    }
  }

  return (
    <Box sx={{ bgcolor: "black", color: "white", minHeight: "100vh", py: 8 }}>
      <Container maxWidth="md">
        <Box sx={{ mb: 6, textAlign: "center" }}>
          <Typography
            variant="h2"
            sx={{
              fontSize: { xs: "28px", md: "36px" },
              fontWeight: 700,
              mb: 2,
              background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
              backgroundClip: "text",
              textFillColor: "transparent",
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
            }}
          >
            完成您的订阅
          </Typography>
          <Typography
            variant="body1"
            sx={{ color: "grey.400", maxWidth: "600px", mx: "auto" }}
          >
            选择您喜欢的支付方式完成订阅，支付成功后您将立即获得对应套餐的所有功能。
          </Typography>
        </Box>

        <Grid container spacing={4}>
          {/* Plan Summary */}
          <Grid item xs={12} md={5}>
            <Paper
              sx={{
                p: 4,
                backgroundColor: "rgba(255, 255, 255, 0.05)",
                borderRadius: 3,
              }}
            >
              <Typography
                variant="h6"
                sx={{ mb: 3, color: "white", fontWeight: 600 }}
              >
                订阅详情
              </Typography>
              <Stack spacing={2}>
                <Box
                  sx={{
                    display: "flex",
                    justifyContent: "space-between",
                  }}
                >
                  <Typography variant="body2" sx={{ color: "grey.400" }}>
                    套餐类型
                  </Typography>
                  <Typography variant="body2" sx={{ color: "white" }}>
                    {plan === "pro" ? "专业版" : "企业版"}
                  </Typography>
                </Box>
                <Box
                  sx={{
                    display: "flex",
                    justifyContent: "space-between",
                  }}
                >
                  <Typography variant="body2" sx={{ color: "grey.400" }}>
                    计费周期
                  </Typography>
                  <Typography variant="body2" sx={{ color: "white" }}>
                    {cycle === "monthly" ? "月付" : "年付"}
                  </Typography>
                </Box>
                <Divider sx={{ bgcolor: "grey.800" }} />
                <Box
                  sx={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <Typography
                    variant="body1"
                    sx={{ fontWeight: 600, color: "white" }}
                  >
                    总计
                  </Typography>
                  <Box sx={{ textAlign: "right" }}>
                    <Typography
                      variant="h5"
                      sx={{ color: "#2196F3", fontWeight: 700 }}
                    >
                      ¥{amount}
                    </Typography>
                    <Typography
                      variant="caption"
                      sx={{ color: "grey.500", display: "block" }}
                    >
                      {cycle === "monthly" ? "每月" : "每年"}
                    </Typography>
                  </Box>
                </Box>
              </Stack>
            </Paper>
          </Grid>

          {/* Payment Methods */}
          <Grid item xs={12} md={7}>
            <Paper
              sx={{
                p: 4,
                backgroundColor: "rgba(255, 255, 255, 0.05)",
                borderRadius: 3,
              }}
            >
              <Typography
                variant="h6"
                sx={{ mb: 3, color: "white", fontWeight: 600 }}
              >
                选择支付方式
              </Typography>

              {error && (
                <Alert severity="error" sx={{ mb: 3 }}>
                  {error}
                </Alert>
              )}

              <Grid container spacing={2}>
                <Grid item xs={12} sm={6}>
                  <PaymentMethodButton
                    fullWidth
                    variant={
                      selectedMethod === "alipay" ? "contained" : "outlined"
                    }
                    onClick={() => handlePayment("alipay")}
                    disabled={loading}
                    sx={{
                      borderColor: "#1677FF",
                      ...(selectedMethod === "alipay" && {
                        bgcolor: "rgba(22, 119, 255, 0.1)",
                      }),
                    }}
                  >
                    <AlipayIcon />
                    <Typography
                      variant="body1"
                      sx={{ mt: 1, fontWeight: 500 }}
                    >
                      支付宝
                    </Typography>
                  </PaymentMethodButton>
                </Grid>
                <Grid item xs={12} sm={6}>
                  <PaymentMethodButton
                    fullWidth
                    variant={
                      selectedMethod === "wechat" ? "contained" : "outlined"
                    }
                    onClick={() => handlePayment("wechat")}
                    disabled={loading}
                    sx={{
                      borderColor: "#07C160",
                      ...(selectedMethod === "wechat" && {
                        bgcolor: "rgba(7, 193, 96, 0.1)",
                      }),
                    }}
                  >
                    <WechatIcon />
                    <Typography
                      variant="body1"
                      sx={{ mt: 1, fontWeight: 500 }}
                    >
                      微信支付
                    </Typography>
                  </PaymentMethodButton>
                </Grid>
              </Grid>

              {loading && (
                <Box
                  sx={{
                    display: "flex",
                    justifyContent: "center",
                    mt: 4,
                  }}
                >
                  <CircularProgress size={32} />
                </Box>
              )}

              <Box sx={{ mt: 4 }}>
                <Typography
                  variant="caption"
                  sx={{ color: "grey.500", display: "block", textAlign: "center" }}
                >
                  点击支付按钮后，您将跳转到相应的支付页面完成支付
                </Typography>
              </Box>
            </Paper>
          </Grid>
        </Grid>
      </Container>
    </Box>
  );
} 