import { Outlet } from "react-router-dom";
import { Box, Container, Typography, Link } from "@mui/material";
import Navbar from "../components/layout/Navbar";

export default function MainLayout() {
  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "black", color: "white" }}>
      <Navbar />
      <Box component="main">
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
            © {new Date().getFullYear()} AI Novel. All rights reserved.{" "}
            <Link href="/privacy" color="inherit">
              隐私政策
            </Link>
            {" · "}
            <Link href="/terms" color="inherit">
              服务条款
            </Link>
          </Typography>
        </Container>
      </Box>
    </Box>
  );
}
