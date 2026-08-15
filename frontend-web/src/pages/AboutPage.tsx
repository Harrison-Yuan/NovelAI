import { Link as RouterLink } from "react-router-dom";
import {
  Box,
  Button,
  Container,
  Grid,
  Typography,
  useTheme,
  Card,
  CardContent,
  Avatar,
} from "@mui/material";
import {
  Lightbulb as LightbulbIcon,
  Psychology as PsychologyIcon,
  Security as SecurityIcon,
  Diversity3 as Diversity3Icon,
} from "@mui/icons-material";

const values = [
  {
    icon: <LightbulbIcon sx={{ fontSize: 40 }} />,
    title: "创新",
    description:
      "我们不断探索AI技术的前沿，将最新的研究成果应用到产品中，为创作者提供更智能、更高效的写作工具。",
  },
  {
    icon: <PsychologyIcon sx={{ fontSize: 40 }} />,
    title: "专业",
    description:
      "我们的团队由AI专家和文学创作者组成，深入理解创作过程中的需求和痛点，提供专业的解决方案。",
  },
  {
    icon: <SecurityIcon sx={{ fontSize: 40 }} />,
    title: "安全",
    description:
      "我们重视用户数据的安全和隐私，采用业界领先的加密技术和安全措施，确保您的创作成果得到妥善保护。",
  },
  {
    icon: <Diversity3Icon sx={{ fontSize: 40 }} />,
    title: "共创",
    description:
      "我们相信通过AI和人类的协作，能够激发更多创作灵感，创造出更优秀的作品。我们致力于构建一个充满活力的创作社区。",
  },
];

const team = [
  {
    name: "张明",
    title: "创始人 & CEO",
    avatar: "/images/team/zhang-ming.jpg",
    description:
      "前Google AI研究员，拥有10年以上的AI技术研发经验。致力于将AI技术应用于创意写作领域。",
  },
  {
    name: "李华",
    title: "首席技术官",
    avatar: "/images/team/li-hua.jpg",
    description:
      "斯坦福大学计算机科学博士，专注于自然语言处理和机器学习领域，曾主导多个大型AI项目的研发。",
  },
  {
    name: "王芳",
    title: "产品总监",
    avatar: "/images/team/wang-fang.jpg",
    description:
      "资深产品经理，有着丰富的用户体验设计经验。曾在多家知名互联网公司担任产品负责人。",
  },
  {
    name: "陈杰",
    title: "内容总监",
    avatar: "/images/team/chen-jie.jpg",
    description:
      "著名作家，出版过多部畅销小说。对AI辅助创作有着深入的研究和实践经验。",
  },
];

export default function AboutPage() {
  const theme = useTheme();

  return (
    <Box>
      {/* Header Section */}
      <Box
        sx={{
          background: `linear-gradient(45deg, ${theme.palette.primary.main} 30%, ${theme.palette.primary.light} 90%)`,
          color: "white",
          pt: { xs: 8, md: 12 },
          pb: { xs: 8, md: 12 },
        }}
      >
        <Container maxWidth="lg">
          <Typography
            variant="h2"
            align="center"
            sx={{
              fontWeight: 700,
              mb: 4,
            }}
          >
            关于我们
          </Typography>
          <Typography
            variant="h5"
            align="center"
            sx={{
              mb: 4,
              opacity: 0.8,
              maxWidth: 800,
              mx: "auto",
            }}
          >
            我们是一群热爱创作的科技极客， 致力于用AI技术改变创作的方式，
            让每个人都能轻松创作出优秀的作品。
          </Typography>
        </Container>
      </Box>

      {/* Values Section */}
      <Container maxWidth="lg" sx={{ py: { xs: 8, md: 12 } }}>
        <Typography
          variant="h3"
          align="center"
          sx={{
            fontWeight: 700,
            mb: 8,
          }}
        >
          我们的价值观
        </Typography>
        <Grid container spacing={4}>
          {values.map((value) => (
            <Grid key={value.title} item xs={12} sm={6} md={3}>
              <Card
                sx={{
                  height: "100%",
                  display: "flex",
                  flexDirection: "column",
                  transition: "all 0.3s",
                  "&:hover": {
                    transform: "translateY(-4px)",
                    boxShadow: 3,
                  },
                }}
              >
                <CardContent>
                  <Box
                    sx={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      width: 80,
                      height: 80,
                      borderRadius: "50%",
                      backgroundColor: "primary.light",
                      color: "primary.main",
                      mb: 2,
                    }}
                  >
                    {value.icon}
                  </Box>
                  <Typography variant="h5" component="h2" gutterBottom>
                    {value.title}
                  </Typography>
                  <Typography variant="body1" color="text.secondary">
                    {value.description}
                  </Typography>
                </CardContent>
              </Card>
            </Grid>
          ))}
        </Grid>
      </Container>

      {/* Team Section */}
      <Box sx={{ backgroundColor: "grey.100", py: { xs: 8, md: 12 } }}>
        <Container maxWidth="lg">
          <Typography
            variant="h3"
            align="center"
            sx={{
              fontWeight: 700,
              mb: 8,
            }}
          >
            核心团队
          </Typography>
          <Grid container spacing={4}>
            {team.map((member) => (
              <Grid key={member.name} item xs={12} sm={6} md={3}>
                <Card
                  sx={{
                    height: "100%",
                    display: "flex",
                    flexDirection: "column",
                    transition: "all 0.3s",
                    "&:hover": {
                      transform: "translateY(-4px)",
                      boxShadow: 3,
                    },
                  }}
                >
                  <CardContent>
                    <Box
                      sx={{
                        display: "flex",
                        flexDirection: "column",
                        alignItems: "center",
                        mb: 2,
                      }}
                    >
                      <Avatar
                        src={member.avatar}
                        sx={{
                          width: 120,
                          height: 120,
                          mb: 2,
                        }}
                      />
                      <Typography variant="h6" align="center" gutterBottom>
                        {member.name}
                      </Typography>
                      <Typography
                        variant="subtitle1"
                        color="primary"
                        align="center"
                        gutterBottom
                      >
                        {member.title}
                      </Typography>
                    </Box>
                    <Typography
                      variant="body2"
                      color="text.secondary"
                      align="center"
                    >
                      {member.description}
                    </Typography>
                  </CardContent>
                </Card>
              </Grid>
            ))}
          </Grid>
        </Container>
      </Box>

      {/* Contact Section */}
      <Container maxWidth="md" sx={{ py: { xs: 8, md: 12 } }}>
        <Box textAlign="center">
          <Typography variant="h3" gutterBottom fontWeight={700}>
            联系我们
          </Typography>
          <Typography
            variant="h6"
            color="text.secondary"
            paragraph
            sx={{ mb: 4 }}
          >
            如果您有任何问题或建议，欢迎随时与我们联系。 我们期待听到您的声音！
          </Typography>
          <Button
            component={RouterLink}
            to="/contact"
            variant="contained"
            color="primary"
            size="large"
            sx={{ px: 6 }}
          >
            联系我们
          </Button>
        </Box>
      </Container>
    </Box>
  );
}
