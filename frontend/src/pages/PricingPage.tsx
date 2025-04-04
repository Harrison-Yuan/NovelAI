import { Link as RouterLink } from "react-router-dom";
import {
  Box,
  Button,
  Container,
  Grid,
  Typography,
  Card,
  CardContent,
  CardHeader,
  List,
  ListItem,
  ListItemIcon,
  ListItemText,
  Switch,
  Stack,
} from "@mui/material";
import { Check as CheckIcon } from "@mui/icons-material";
import { useState } from "react";

const plans = [
  {
    title: "免费版",
    price: {
      monthly: 0,
      yearly: 0,
    },
    description: "适合个人尝试和轻度使用",
    features: [
      "每月5000字AI写作额度",
      "基础写作建议",
      "角色和场景生成",
      "云端存储3个项目",
      "社区支持",
    ],
    buttonText: "开始使用",
    buttonVariant: "outlined" as const,
  },
  {
    title: "专业版",
    price: {
      monthly: 49,
      yearly: 39,
    },
    description: "适合专业作家和创作团队",
    features: [
      "每月50000字AI写作额度",
      "高级写作建议和分析",
      "无限角色和场景生成",
      "云端存储无限项目",
      "优先技术支持",
      "高级编辑器功能",
      "团队协作功能",
      "版本管理",
    ],
    buttonText: "升级专业版",
    buttonVariant: "contained" as const,
    highlighted: true,
  },
  {
    title: "企业版",
    price: {
      monthly: 199,
      yearly: 159,
    },
    description: "适合出版社和大型创作团队",
    features: [
      "每月200000字AI写作额度",
      "企业级API访问",
      "自定义AI模型训练",
      "专属客户经理",
      "高级数据分析",
      "多团队管理",
      "自定义工作流",
      "SLA保障",
    ],
    buttonText: "联系我们",
    buttonVariant: "outlined" as const,
  },
];

export default function PricingPage() {
  const [yearly, setYearly] = useState(false);

  return (
    <Box sx={{ bgcolor: "black", color: "white", minHeight: "100vh" }}>
      {/* Header Section */}
      <Container maxWidth="lg">
        <Box
          sx={{
            pt: { xs: 12, md: 20 },
            pb: { xs: 8, md: 12 },
            textAlign: "center",
          }}
        >
          <Typography
            variant="h1"
            align="center"
            sx={{
              fontSize: { xs: "32px", sm: "36px", md: "40px" },
              fontWeight: 700,
              letterSpacing: "-0.02em",
              mb: 2,
              background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
              backgroundClip: "text",
              textFillColor: "transparent",
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
            }}
          >
            选择适合您的方案
          </Typography>
          <Typography
            variant="h5"
            sx={{
              fontSize: { xs: "16px", md: "18px" },
              color: "grey.400",
              maxWidth: "800px",
              mx: "auto",
              mb: 6,
              lineHeight: 1.5,
            }}
          >
            我们提供灵活的定价方案，满足不同创作者的需求。
            从个人创作到企业团队，总有一款适合您。
          </Typography>

          {/* Billing Toggle */}
          <Stack
            direction="row"
            spacing={2}
            alignItems="center"
            justifyContent="center"
            sx={{ mb: 8 }}
          >
            <Typography
              sx={{
                fontSize: "14px",
                fontWeight: 500,
                color: yearly ? "grey.400" : "white",
              }}
            >
              月付
            </Typography>
            <Switch
              checked={yearly}
              onChange={() => setYearly(!yearly)}
              sx={{
                "& .MuiSwitch-switchBase.Mui-checked": {
                  color: "#2196F3",
                },
                "& .MuiSwitch-switchBase.Mui-checked + .MuiSwitch-track": {
                  backgroundColor: "#2196F3",
                },
              }}
            />
            <Stack direction="row" spacing={1} alignItems="center">
              <Typography
                sx={{
                  fontSize: "14px",
                  fontWeight: 500,
                  color: yearly ? "white" : "grey.400",
                }}
              >
                年付
              </Typography>
              <Typography
                sx={{
                  fontSize: "12px",
                  px: 1,
                  py: 0.5,
                  borderRadius: 1,
                  background:
                    "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
                }}
              >
                省20%
              </Typography>
            </Stack>
          </Stack>
        </Box>

        {/* Pricing Cards */}
        <Grid container spacing={4} alignItems="flex-start">
          {plans.map((plan) => (
            <Grid key={plan.title} item xs={12} md={4}>
              <Card
                sx={{
                  height: "100%",
                  backgroundColor: "rgba(255, 255, 255, 0.02)",
                  backdropFilter: "blur(20px)",
                  border: "1px solid",
                  borderColor: plan.highlighted ? "#2196F3" : "grey.800",
                  borderRadius: "24px",
                  transition: "all 0.3s",
                  ...(plan.highlighted && {
                    transform: "scale(1.05)",
                  }),
                  "&:hover": {
                    backgroundColor: "rgba(255, 255, 255, 0.05)",
                    transform: plan.highlighted
                      ? "scale(1.05)"
                      : "translateY(-4px)",
                  },
                }}
              >
                <CardHeader
                  title={plan.title}
                  subheader={plan.description}
                  titleTypographyProps={{
                    align: "center",
                    color: "white",
                    fontSize: "24px",
                    fontWeight: 600,
                  }}
                  subheaderTypographyProps={{
                    align: "center",
                    color: "grey.400",
                    fontSize: "14px",
                  }}
                  sx={{
                    borderBottom: "1px solid",
                    borderColor: "grey.800",
                    backgroundColor: plan.highlighted
                      ? "rgba(33, 150, 243, 0.1)"
                      : "transparent",
                  }}
                />
                <CardContent>
                  <Box
                    sx={{
                      display: "flex",
                      justifyContent: "center",
                      alignItems: "baseline",
                      mb: 4,
                    }}
                  >
                    <Typography
                      component="h2"
                      sx={{
                        fontSize: { xs: "32px", md: "36px" },
                        fontWeight: 700,
                        color: "white",
                      }}
                    >
                      ¥{yearly ? plan.price.yearly : plan.price.monthly}
                    </Typography>
                    <Typography
                      sx={{
                        fontSize: "16px",
                        color: "grey.400",
                        ml: 1,
                      }}
                    >
                      /月
                    </Typography>
                  </Box>
                  <List sx={{ mb: 4 }}>
                    {plan.features.map((feature) => (
                      <ListItem key={feature} sx={{ py: 1, px: 0 }}>
                        <ListItemIcon sx={{ minWidth: 40 }}>
                          <CheckIcon sx={{ color: "#2196F3" }} />
                        </ListItemIcon>
                        <ListItemText
                          primary={feature}
                          primaryTypographyProps={{
                            color: "grey.300",
                            fontSize: "14px",
                          }}
                        />
                      </ListItem>
                    ))}
                  </List>
                  <Button
                    component={RouterLink}
                    to={
                      plan.buttonText === "开始使用"
                        ? "/auth/register"
                        : plan.buttonText === "联系我们"
                        ? "/contact"
                        : `/payment?plan=${plan.title === "专业版" ? "pro" : "enterprise"}&cycle=${yearly ? "yearly" : "monthly"}`
                    }
                    fullWidth
                    variant={plan.buttonVariant}
                    sx={{
                      fontSize: "15px",
                      fontWeight: 500,
                      py: 2,
                      borderRadius: "12px",
                      textTransform: "none",
                      ...(plan.buttonVariant === "contained" && {
                        background:
                          "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
                        "&:hover": {
                          background:
                            "linear-gradient(45deg, #1976D2 30%, #00B4E5 90%)",
                        },
                      }),
                      ...(plan.buttonVariant === "outlined" && {
                        borderColor: "grey.700",
                        color: "white",
                        "&:hover": {
                          borderColor: "grey.500",
                          backgroundColor: "rgba(255, 255, 255, 0.05)",
                        },
                      }),
                    }}
                  >
                    {plan.buttonText}
                  </Button>
                </CardContent>
              </Card>
            </Grid>
          ))}
        </Grid>

        {/* FAQ Section */}
        <Box
          sx={{
            py: { xs: 8, md: 12 },
            mt: 8,
            borderTop: "1px solid",
            borderColor: "grey.800",
          }}
        >
          <Typography
            variant="h2"
            align="center"
            sx={{
              fontSize: { xs: "28px", md: "32px" },
              fontWeight: 600,
              mb: 8,
              background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
              backgroundClip: "text",
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
            }}
          >
            常见问题
          </Typography>
          <Grid container spacing={4}>
            <Grid item xs={12} md={6}>
              <Typography
                variant="h6"
                sx={{
                  fontSize: "16px",
                  fontWeight: 600,
                  color: "white",
                  mb: 1,
                }}
              >
                如何选择合适的方案？
              </Typography>
              <Typography
                sx={{
                  fontSize: "14px",
                  color: "grey.400",
                }}
                paragraph
              >
                根据您的创作需求和使用频率选择。如果您是初次尝试，可以先使用免费版；对于经常创作的用户，推荐选择专业版以获得更多功能和配额。
              </Typography>
            </Grid>
            <Grid item xs={12} md={6}>
              <Typography variant="h6" color="white" gutterBottom>
                可以随时更改方案吗？
              </Typography>
              <Typography color="grey.400" paragraph>
                是的，您可以随时升级或降级您的方案。升级后立即生效，降级将在当前计费周期结束后生效。
              </Typography>
            </Grid>
            <Grid item xs={12} md={6}>
              <Typography variant="h6" color="white" gutterBottom>
                超出写作额度怎么办？
              </Typography>
              <Typography color="grey.400" paragraph>
                您可以选择购买额外的写作额度，或者等待下个月额度重置。我们也提供自定义企业方案，可以根据您的需求调整额度。
              </Typography>
            </Grid>
            <Grid item xs={12} md={6}>
              <Typography variant="h6" color="white" gutterBottom>
                如何获取发票？
              </Typography>
              <Typography color="grey.400" paragraph>
                专业版和企业版用户可以在账单页面申请开具发票。我们支持增值税专用发票和普通发票，一般在申请后3个工作日内开具。
              </Typography>
            </Grid>
          </Grid>
        </Box>
      </Container>

      {/* Background Gradient */}
      <Box
        sx={{
          position: "fixed",
          top: "0",
          left: "0",
          right: "0",
          bottom: "0",
          zIndex: -1,
          background:
            "radial-gradient(circle at 50% 0%, rgba(33, 150, 243, 0.15), transparent 50%)",
          pointerEvents: "none",
        }}
      />
    </Box>
  );
}
