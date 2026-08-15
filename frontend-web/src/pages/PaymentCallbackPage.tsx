import { useState, useEffect } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import {
  Container,
  Typography,
  Box,
  Paper,
  Button,
  CircularProgress,
} from "@mui/material";
import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutline";
import PendingOutlinedIcon from "@mui/icons-material/PendingOutlined";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import { getPaymentStatus, PaymentStatus as ApiPaymentStatus } from "../api/payment";

export default function PaymentCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [status, setStatus] = useState<"success" | "pending" | "failed" | "loading">("loading");
  const [orderId, setOrderId] = useState("");

  // 从URL中获取支付相关参数
  useEffect(() => {
    // 从URL参数中获取
    const outTradeNo = searchParams.get("out_trade_no") || "";
    if (outTradeNo) {
      setOrderId(outTradeNo);
      checkPaymentStatus(outTradeNo);
    } else {
      // 没有订单号参数，显示失败状态
      setStatus("failed");
    }
  }, [searchParams]);

  // 查询支付状态
  const checkPaymentStatus = async (outTradeNo: string) => {
    try {
      const paymentStatus = await getPaymentStatus(outTradeNo);
      
      // 根据返回的支付状态设置页面状态
      if (paymentStatus.status === ApiPaymentStatus.SUCCESS) {
        setStatus("success");
      } else if (paymentStatus.status === ApiPaymentStatus.PENDING) {
        setStatus("pending");
        // 若支付状态为处理中，则每5秒查询一次
        setTimeout(() => checkPaymentStatus(outTradeNo), 5000);
      } else {
        setStatus("failed");
      }
    } catch (err) {
      console.error("查询支付状态出错:", err);
      setStatus("failed");
    }
  };

  // 不同状态的显示内容
  const renderContent = () => {
    switch (status) {
      case "success":
        return (
          <>
            <CheckCircleOutlineIcon sx={{ fontSize: 64, color: "#52c41a", mb: 2 }} />
            <Typography variant="h4" gutterBottom sx={{ fontWeight: 600 }}>
              支付成功
            </Typography>
            <Typography variant="body1" color="text.secondary" sx={{ mb: 4 }}>
              您的订阅已经生效，现在可以享受全部高级功能了！
            </Typography>
            <Button
              variant="contained"
              size="large"
              onClick={() => navigate("/workspace-new/works")}
              sx={{
                px: 4,
                py: 1.5,
                background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
                boxShadow: "0 3px 5px 2px rgba(33, 203, 243, .3)",
                borderRadius: 2,
                fontSize: "16px",
                fontWeight: 500,
              }}
            >
              开始创作
            </Button>
          </>
        );
      
      case "pending":
        return (
          <>
            <PendingOutlinedIcon sx={{ fontSize: 64, color: "#faad14", mb: 2 }} />
            <Typography variant="h4" gutterBottom sx={{ fontWeight: 600 }}>
              支付处理中
            </Typography>
            <Typography variant="body1" color="text.secondary" sx={{ mb: 2 }}>
              我们正在确认您的支付状态，这可能需要一点时间...
            </Typography>
            <Box sx={{ display: "flex", justifyContent: "center", my: 3 }}>
              <CircularProgress size={24} sx={{ mr: 1 }} />
              <Typography variant="body2" color="text.secondary">
                正在查询支付结果
              </Typography>
            </Box>
            <Button
              variant="outlined"
              onClick={() => navigate("/pricing")}
              sx={{ mt: 2, borderRadius: 2 }}
            >
              返回定价页
            </Button>
          </>
        );
      
      case "failed":
        return (
          <>
            <ErrorOutlineIcon sx={{ fontSize: 64, color: "#ff4d4f", mb: 2 }} />
            <Typography variant="h4" gutterBottom sx={{ fontWeight: 600 }}>
              支付失败
            </Typography>
            <Typography variant="body1" color="text.secondary" sx={{ mb: 4 }}>
              很抱歉，支付过程中出现了问题。请重新尝试或联系客服获取帮助。
            </Typography>
            <Box sx={{ display: "flex", gap: 2 }}>
              <Button
                variant="contained"
                onClick={() => window.history.back()}
                sx={{
                  px: 3,
                  py: 1,
                  background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
                  boxShadow: "0 3px 5px 2px rgba(33, 203, 243, .3)",
                  borderRadius: 2,
                }}
              >
                重新支付
              </Button>
              <Button
                variant="outlined"
                onClick={() => navigate("/pricing")}
                sx={{ borderRadius: 2 }}
              >
                返回定价页
              </Button>
            </Box>
          </>
        );
      
      default:
        return (
          <Box sx={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
            <CircularProgress size={48} sx={{ mb: 3 }} />
            <Typography variant="body1" color="text.secondary">
              正在验证支付状态...
            </Typography>
          </Box>
        );
    }
  };

  return (
    <Box
      sx={{
        bgcolor: "black",
        color: "white",
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        alignItems: "center",
        py: 8,
      }}
    >
      <Container maxWidth="sm">
        <Paper
          sx={{
            p: { xs: 4, md: 6 },
            textAlign: "center",
            borderRadius: 3,
            backgroundColor: "rgba(255, 255, 255, 0.05)",
            backdropFilter: "blur(10px)",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
          }}
        >
          {renderContent()}
        </Paper>

        {/* 订单信息 */}
        {orderId && (status === "success" || status === "pending") && (
          <Box
            sx={{
              mt: 3,
              p: 2,
              borderRadius: 2,
              backgroundColor: "rgba(255, 255, 255, 0.02)",
              display: "flex",
              justifyContent: "center",
            }}
          >
            <Typography variant="body2" color="text.secondary">
              订单号: {orderId}
            </Typography>
          </Box>
        )}
      </Container>

      {/* 背景效果 */}
      <Box
        sx={{
          position: "fixed",
          top: "0",
          left: "0",
          right: "0",
          bottom: "0",
          zIndex: -1,
          background:
            status === "success"
              ? "radial-gradient(circle at 50% 0%, rgba(82, 196, 26, 0.15), transparent 50%)"
              : status === "pending"
              ? "radial-gradient(circle at 50% 0%, rgba(250, 173, 20, 0.15), transparent 50%)"
              : "radial-gradient(circle at 50% 0%, rgba(255, 77, 79, 0.15), transparent 50%)",
          pointerEvents: "none",
        }}
      />
    </Box>
  );
} 