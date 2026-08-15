import React from "react";
import { Outlet } from "react-router-dom";
import { Box} from "@mui/material";


const AuthLayout: React.FC = () => {
  return (
    <Box className="min-h-screen bg-gray-50/30"> {/* 添加顶部padding，为HeaderBar留出空间 */}
      <Outlet />
    </Box>
  );
};

export default AuthLayout;
