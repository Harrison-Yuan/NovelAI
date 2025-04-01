import React from "react";
import { Link as RouterLink } from "react-router-dom";
import {
  Box,
  Container,
  Typography,
  Button,
  Grid,
  Stack,
  useTheme,
} from "@mui/material";
import { styled } from "@mui/material/styles";
import {
  AutoStories as AutoStoriesIcon,
  Psychology as PsychologyIcon,
  Speed as SpeedIcon,
  Brush as BrushIcon,
  Create,
} from "@mui/icons-material";

const GradientText = styled(Typography)`
  background: linear-gradient(90deg, #0ea5e9 0%, #6366f1 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  font-weight: 800;
`;

const GradientBox = styled(Box)`
  position: absolute;
  width: 800px;
  height: 800px;
  border-radius: 50%;
  background: radial-gradient(
    circle,
    rgba(14, 165, 233, 0.15) 0%,
    rgba(99, 102, 241, 0.15) 100%
  );
  filter: blur(100px);
  z-index: 0;
`;

const FeatureCard = styled(Box)`
  background: rgba(255, 255, 255, 0.05);
  backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 16px;
  padding: 24px;
  transition: all 0.3s ease;
  cursor: pointer;
  &:hover {
    transform: translateY(-4px);
    background: rgba(255, 255, 255, 0.1);
  }
`;

const features = [
  {
    icon: <Create sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "智能写作助手",
    description:
      "基于先进的AI技术，为您提供专业的写作建议和灵感启发，让创作过程更加流畅。",
  },
  {
    icon: <PsychologyIcon sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "角色塑造",
    description:
      "深度分析角色性格，生成合理的人物对话和行为，让故事中的每个角色都栩栩如生。",
  },
  {
    icon: <AutoStoriesIcon sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "情节规划",
    description:
      "智能分析故事结构，提供情节发展建议，帮助您构建引人入胜的故事线。",
  },
];

const HomePage = () => {
  const theme = useTheme();

  return (
    <Box sx={{ bgcolor: "black", color: "white", minHeight: "100vh" }}>
      {/* Hero Section */}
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
            sx={{
              fontSize: { xs: "32px", sm: "36px", md: "40px" },
              fontWeight: 700,
              letterSpacing: "-0.02em",
              mb: 3,
              background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
              backgroundClip: "text",
              textFillColor: "transparent",
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
            }}
          >
            让AI为您的创作赋能
          </Typography>
          <Typography
            sx={{
              fontSize: { xs: "16px", md: "18px" },
              color: "grey.400",
              maxWidth: "800px",
              mx: "auto",
              mb: 6,
              lineHeight: 1.5,
            }}
          >
            专业的AI小说创作平台，为您提供智能写作助手、角色塑造、情节规划等功能，
            让您的创作之路更加轻松愉快。
          </Typography>
          <Stack
            direction={{ xs: "column", sm: "row" }}
            spacing={2}
            justifyContent="center"
            sx={{ mb: 8 }}
          >
            <Button
              component={RouterLink}
              to="/auth/register"
              variant="contained"
              sx={{
                fontSize: "15px",
                fontWeight: 500,
                py: 2,
                px: 4,
                borderRadius: "12px",
                background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
                "&:hover": {
                  background:
                    "linear-gradient(45deg, #1976D2 30%, #00B4E5 90%)",
                },
              }}
            >
              开始创作
            </Button>
            <Button
              component={RouterLink}
              to="/pricing"
              variant="outlined"
              sx={{
                fontSize: "15px",
                fontWeight: 500,
                py: 2,
                px: 4,
                borderRadius: "12px",
                borderColor: "grey.700",
                color: "white",
                "&:hover": {
                  borderColor: "grey.500",
                  backgroundColor: "rgba(255, 255, 255, 0.05)",
                },
              }}
            >
              查看价格
            </Button>
          </Stack>
        </Box>

        {/* Features Section */}
        <Box sx={{ py: { xs: 8, md: 12 } }}>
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
            核心功能
          </Typography>
          <Grid container spacing={4}>
            {features.map((feature) => (
              <Grid key={feature.title} item xs={12} md={4}>
                <Box
                  sx={{
                    height: "100%",
                    p: 4,
                    backgroundColor: "rgba(255, 255, 255, 0.02)",
                    backdropFilter: "blur(20px)",
                    border: "1px solid",
                    borderColor: "grey.800",
                    borderRadius: "24px",
                    transition: "all 0.3s",
                    "&:hover": {
                      backgroundColor: "rgba(255, 255, 255, 0.05)",
                      transform: "translateY(-4px)",
                    },
                  }}
                >
                  <Box sx={{ mb: 2 }}>{feature.icon}</Box>
                  <Typography
                    variant="h3"
                    sx={{
                      fontSize: "24px",
                      fontWeight: 600,
                      mb: 2,
                      color: "white",
                    }}
                  >
                    {feature.title}
                  </Typography>
                  <Typography
                    sx={{
                      fontSize: "14px",
                      color: "grey.400",
                      lineHeight: 1.5,
                    }}
                  >
                    {feature.description}
                  </Typography>
                </Box>
              </Grid>
            ))}
          </Grid>
        </Box>

        {/* CTA Section */}
        <Box
          sx={{
            py: { xs: 8, md: 12 },
            textAlign: "center",
            borderTop: "1px solid",
            borderColor: "grey.800",
          }}
        >
          <Typography
            variant="h2"
            sx={{
              fontSize: { xs: "28px", md: "32px" },
              fontWeight: 600,
              mb: 3,
              background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
              backgroundClip: "text",
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
            }}
          >
            开启您的创作之旅
          </Typography>
          <Typography
            sx={{
              fontSize: { xs: "16px", md: "18px" },
              color: "grey.400",
              maxWidth: "600px",
              mx: "auto",
              mb: 6,
              lineHeight: 1.5,
            }}
          >
            立即注册，体验AI辅助创作的魅力
          </Typography>
          <Button
            component={RouterLink}
            to="/auth/register"
            variant="contained"
            sx={{
              fontSize: "15px",
              fontWeight: 500,
              py: 2,
              px: 6,
              borderRadius: "12px",
              background: "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
              "&:hover": {
                background: "linear-gradient(45deg, #1976D2 30%, #00B4E5 90%)",
              },
            }}
          >
            免费注册
          </Button>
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
};

export default HomePage;
