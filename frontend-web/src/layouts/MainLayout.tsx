import { Outlet } from "react-router-dom";
import { Box, Container, Typography, Link } from "@mui/material";

export default function MainLayout() {
  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "black", color: "white" }}>
      {/* 主内容区域，为HeaderBar留出空间 */}
      <Box component="main" sx={{ pt: "64px" }}>
        <Outlet />
      </Box>

      {/* Footer */}
      <Box
        component="footer"
        sx={{
          py: 4,
          mt: "auto",
          borderTop: "1px solid",
          borderColor: "grey.800",
        }}
      >
        <Container maxWidth="lg">
          <Typography variant="body2" color="grey.400" align="center">
            © 2024-2028 星图无疆{" "}
            <Link href="/privacy" color="inherit">
              隐私政策
            </Link>
            {" · "}
            <Link href="/terms" color="inherit">
              服务条款
            </Link>
            {" · "}
            <Link 
              href="https://beian.miit.gov.cn/"
              target="_blank"
              rel="noopener noreferrer"
              color="inherit"
            >
              蜀ICP备2024080778号-1
            </Link>
          </Typography>
        </Container>
      </Box>
    </Box>
  );
}