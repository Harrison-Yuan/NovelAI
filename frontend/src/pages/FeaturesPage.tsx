import { Box, Container, Grid, Typography } from "@mui/material";
import {
  AutoStories,
  Psychology,
  Create,
  Lightbulb,
  Timeline,
  DataObject,
  Diversity3,
  Analytics,
  CloudSync,
} from "@mui/icons-material";

const features = [
  {
    icon: <Create sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "智能写作助手",
    description:
      "基于GPT-4的AI写作助手，为您提供专业的写作建议，帮助您突破创作瓶颈，优化文字表达。支持角色对话生成、场景描写、情节展开等多种写作场景。",
  },
  {
    icon: <Psychology sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "角色塑造系统",
    description:
      "深度分析角色性格特征，生成合理的人物对话和行为模式。帮助您创建丰富立体的角色，包括性格特点、行为习惯、说话方式等多维度塑造。",
  },
  {
    icon: <Timeline sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "情节规划工具",
    description:
      "智能分析故事结构，提供情节发展建议。可视化故事线索，帮助您构建完整的故事框架，确保情节的连贯性和吸引力。",
  },
  {
    icon: <Lightbulb sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "灵感激发",
    description:
      "基于您的创作主题，智能推荐相关的创意点子、故事素材和写作灵感。帮助您开拓思路，激发创作灵感。",
  },
  {
    icon: <DataObject sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "智能校对",
    description:
      "自动检查文字错误、语法问题和表达不当。提供专业的修改建议，确保作品质量。支持中文和英文的智能纠错和优化建议。",
  },
  {
    icon: <Diversity3 sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "协作创作",
    description:
      "支持多人协作创作，实时同步编辑内容。完善的权限管理系统，让团队创作更加高效。包含评论、批注等互动功能。",
  },
  {
    icon: <Analytics sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "数据分析",
    description:
      "深入分析您的创作数据，包括写作时长、字数统计、修改频率等。通过数据洞察，帮助您了解自己的创作习惯，提高创作效率。",
  },
  {
    icon: <AutoStories sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "作品管理",
    description:
      "专业的作品管理系统，支持多作品同时创作。包含章节管理、版本控制、备份恢复等功能，让您的创作过程更有条理。",
  },
  {
    icon: <CloudSync sx={{ fontSize: 40, color: "#2196F3" }} />,
    title: "云端同步",
    description:
      "自动云端备份，多设备同步。随时随地继续创作，无需担心数据丢失。支持离线编辑，网络恢复后自动同步。",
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
