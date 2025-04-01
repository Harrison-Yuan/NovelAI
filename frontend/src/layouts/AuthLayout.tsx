import React from "react";
import { Outlet } from "react-router-dom";
import { Box, Container, Typography, Stack } from "@mui/material";
import { styled } from "@mui/material/styles";

const GradientText = styled(Typography)`
  background: linear-gradient(90deg, #0ea5e9 0%, #6366f1 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  font-weight: 700;
`;

const FeatureItem = styled(Box)`
  display: flex;
  align-items: center;
  gap: 12px;
  &:before {
    content: "";
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #0ea5e9;
  }
`;

const AuthLayout: React.FC = () => {
  return (
    <Box className="min-h-screen bg-gray-50/30">
      <Container maxWidth="lg" className="py-8 md:py-12">
        <Box className="flex flex-col md:flex-row gap-12 items-center mt-8">
          {/* 左侧介绍区域 */}
          <Box className="flex-1 w-full md:w-1/2">
            <GradientText variant="h3" className="mb-6 flex items-center gap-3">
              <span role="img" aria-label="Novel Icon" className="text-4xl">
                📚
              </span>
              智能小说创作平台
            </GradientText>

            <Typography variant="h6" className="text-gray-600 mb-8">
              使用AI辅助写作，让创作更简单、更高效
            </Typography>

            <Stack spacing={3}>
              <FeatureItem>
                <Typography className="text-gray-600">
                  智能大纲生成，快速构建故事框架
                </Typography>
              </FeatureItem>
              <FeatureItem>
                <Typography className="text-gray-600">
                  AI辅助写作，突破创作瓶颈
                </Typography>
              </FeatureItem>
              <FeatureItem>
                <Typography className="text-gray-600">
                  多维度角色塑造，让人物更丰满
                </Typography>
              </FeatureItem>
              <FeatureItem>
                <Typography className="text-gray-600">
                  智能写作建议，提升创作质量
                </Typography>
              </FeatureItem>
            </Stack>
          </Box>

          {/* 右侧表单区域 */}
          <Box className="flex-1 w-full md:w-1/2">
            <Box className="bg-white rounded-xl shadow-xl p-8">
              <Outlet />
            </Box>
          </Box>
        </Box>
      </Container>
    </Box>
  );
};

export default AuthLayout;
