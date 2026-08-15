import { Box, Container, Grid, Typography } from "@mui/material";
import {
  AutoStories,
  Psychology,
  Create,
  Timeline,
  Analytics,
  Public as Globe,
  Description as FileText,
  MenuBook as BookOpen,
  Bolt as Zap,
} from "@mui/icons-material";

const features = [
  {
    icon: <Create sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "智能作品创建",
    description:
      "完整的作品创建流程，从类型选择、世界观构建到角色塑造，一站式完成小说创作前期准备。支持多种小说类型和写作风格，为您的创作提供专业指导。",
  },
  {
    icon: <Globe sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "世界观构建系统",
    description:
      "专业的世界观构建工具，帮助您创建完整的故事背景。包括环境设定、社会结构、规则体系、历史背景等要素，确保世界观的逻辑性和一致性。",
  },
  {
    icon: <Psychology sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "角色塑造系统",
    description:
      "七步角色塑造框架，从身份背景、痛苦与渴望、标签能力到行动冲突，全方位塑造立体角色。AI辅助生成角色特征，让每个角色都有独特的个性和成长轨迹。",
  },
  {
    icon: <Timeline sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "智能大纲规划",
    description:
      "支持多种叙事结构的大纲生成，包括三幕式、英雄之旅、起承转合等经典结构。可视化章节规划，智能分析情节发展，确保故事节奏和逻辑的合理性。",
  },
  {
    icon: <FileText sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "章节细纲生成",
    description:
      "基于元大纲自动生成详细的章节细纲，包括场景设定、人物出场、情节发展、冲突点等要素。支持场景级别的精细化规划，让创作更有条理。",
  },
  {
    icon: <BookOpen sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "AI内容生成",
    description:
      "基于章节细纲智能生成正文内容，支持多种写作风格和语言风格。AI助手可以根据角色特征生成符合人设的对话和行为，提高创作效率。",
  },
  {
    icon: <Zap sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "矛盾体系构建",
    description:
      "专业的冲突设计工具，帮助构建多层次的故事矛盾。包括主要冲突、次要矛盾、情感线索等，确保故事的戏剧张力和可读性。",
  },
  {
    icon: <AutoStories sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "作品管理中心",
    description:
      "完善的作品管理系统，支持多作品并行创作。实时保存创作进度，支持作品切换，让您可以同时管理多个创作项目，提高创作效率。",
  },
  {
    icon: <Analytics sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "逻辑检查工具",
    description:
      "智能检查故事逻辑的完整性和一致性，发现情节漏洞、角色行为不一致等问题。提供专业的修改建议，确保作品质量和可读性。",
  },
];

export default function FeaturesPage() {
  return (
    <Box sx={{ bgcolor: "black", color: "white", minHeight: "100vh" }}>
      <Container maxWidth="lg">
        {/* Hero Section */}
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
            强大的AI创作功能
          </Typography>
          <Typography
            sx={{
              fontSize: { xs: "16px", md: "18px" },
              color: "grey.400",
              maxWidth: "800px",
              mx: "auto",
              mb: 12,
              lineHeight: 1.5,
            }}
          >
            我们提供全方位的AI辅助创作工具，让您的创作过程更加轻松高效。
            从灵感激发到作品完善，每一个环节都有专业的功能支持。
          </Typography>
        </Box>

        {/* Features Grid */}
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
                    borderColor: "#2196F3",
                  },
                }}
              >
                <Box
                  sx={{
                    display: "inline-flex",
                    p: 1.5,
                    borderRadius: "12px",
                    backgroundColor: "rgba(33, 150, 243, 0.1)",
                    mb: 3,
                  }}
                >
                  {feature.icon}
                </Box>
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
