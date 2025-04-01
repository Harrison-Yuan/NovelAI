import { useState, useEffect } from "react";
import { Link as RouterLink, useLocation } from "react-router-dom";
import {
  AppBar,
  Box,
  Button,
  Container,
  IconButton,
  Link,
  Stack,
  Toolbar,
  useScrollTrigger,
  Drawer,
  List,
  ListItem,
  ListItemButton,
  ListItemText,
} from "@mui/material";
import { Menu as MenuIcon, Close as CloseIcon } from "@mui/icons-material";
import { useAuthState, useLogout } from "../../store";
import Logo from "@/components/common/Logo";

const navigation = [
  { name: "开始创作", path: "/start" },
  { name: "功能", path: "/features" },
  { name: "定价", path: "/pricing" },
];

export default function Navbar() {
  const { pathname } = useLocation();
  const { user, isAuthenticated } = useAuthState();
  const logout = useLogout();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isScrolled, setIsScrolled] = useState(false);

  const scrollTrigger = useScrollTrigger({
    disableHysteresis: true,
    threshold: 50,
  });

  useEffect(() => {
    const handleScroll = () => {
      setIsScrolled(window.scrollY > 50);
    };

    window.addEventListener("scroll", handleScroll);
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  const handleDrawerToggle = () => {
    setMobileOpen(!mobileOpen);
  };

  const handleLogout = async () => {
    try {
      await logout();
      // 可以在这里添加登出成功的提示或跳转
    } catch (error) {
      console.error("登出失败", error);
    }
  };

  const drawer = (
    <Box sx={{ width: "100vw", height: "100vh", bgcolor: "black" }}>
      <Box
        sx={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          p: 2,
        }}
      >
        <RouterLink to="/">
          {/* <div className="flex flex-shrink-0 items-center">
            <Logo mode="light" />
          </div> */}
          <div className="text-2xl font-bold bg-gradient-to-r from-indigo-400 to-purple-300 bg-clip-text text-transparent">
            <Logo mode="dark" />
          </div>
        </RouterLink>
        <IconButton onClick={handleDrawerToggle} sx={{ color: "white" }}>
          <CloseIcon />
        </IconButton>
      </Box>
      <List sx={{ pt: 2 }}>
        {navigation.map((item) => (
          <ListItem key={item.name} disablePadding>
            <ListItemButton
              component={RouterLink}
              to={item.path}
              selected={pathname === item.path}
              onClick={handleDrawerToggle}
              sx={{
                py: 2,
                color: "white",
                "&.Mui-selected": {
                  bgcolor: "rgba(255, 255, 255, 0.05)",
                },
              }}
            >
              <ListItemText
                primary={item.name}
                primaryTypographyProps={{
                  fontSize: "1.125rem",
                  fontWeight: pathname === item.path ? 600 : 400,
                }}
              />
            </ListItemButton>
          </ListItem>
        ))}
      </List>
    </Box>
  );

  return (
    <>
      <AppBar
        position="fixed"
        elevation={0}
        sx={{
          background: isScrolled ? "rgba(0, 0, 0, 0.8)" : "transparent",
          backdropFilter: isScrolled ? "blur(20px)" : "none",
          borderBottom: isScrolled ? "1px solid" : "none",
          borderColor: "grey.800",
          transition: "all 0.3s",
        }}
      >
        <Container maxWidth="lg">
          <Toolbar
            sx={{
              height: { xs: 64, md: 80 },
              transition: "height 0.3s",
            }}
          >
            <RouterLink to="/">
              {/* <img
                src="/logo.svg"
                alt="Logo"
                style={{ height: "32px", width: "auto" }}
              /> */}
              <div className="flex flex-shrink-0 items-center">
                <Logo mode="light" />
              </div>
            </RouterLink>

            {/* Desktop Navigation */}
            <Stack
              direction="row"
              spacing={1}
              alignItems="center"
              sx={{
                ml: 8,
                display: { xs: "none", md: "flex" },
              }}
            >
              {navigation.map((item) => (
                <Link
                  key={item.name}
                  component={RouterLink}
                  to={item.path}
                  sx={{
                    px: 2,
                    py: 1,
                    color: pathname === item.path ? "white" : "grey.400",
                    fontSize: "0.875rem",
                    fontWeight: pathname === item.path ? 600 : 400,
                    textDecoration: "none",
                    transition: "all 0.2s",
                    borderRadius: 1,
                    "&:hover": {
                      color: "white",
                      bgcolor: "rgba(255, 255, 255, 0.05)",
                    },
                  }}
                >
                  {item.name}
                </Link>
              ))}
            </Stack>

            {/* Right Buttons */}
            <Stack
              direction="row"
              spacing={2}
              sx={{
                ml: "auto",
                display: { xs: "none", md: "flex" },
              }}
            >
              {user ? (
                <>
                  <Button
                    component={RouterLink}
                    to="/workspace"
                    variant="contained"
                    sx={{
                      px: 3,
                      py: 1,
                      bgcolor: "white",
                      color: "black",
                      "&:hover": {
                        bgcolor: "grey.100",
                      },
                    }}
                  >
                    工作台
                  </Button>
                  <Button
                    onClick={handleLogout}
                    sx={{
                      color: "white",
                      "&:hover": {
                        bgcolor: "rgba(255, 255, 255, 0.05)",
                      },
                    }}
                  >
                    登出
                  </Button>
                </>
              ) : (
                <>
                  <Button
                    component={RouterLink}
                    to="/auth/login"
                    sx={{
                      color: "white",
                      "&:hover": {
                        bgcolor: "rgba(255, 255, 255, 0.05)",
                      },
                    }}
                  >
                    登录
                  </Button>
                  <Button
                    component={RouterLink}
                    to="/auth/register"
                    variant="contained"
                    sx={{
                      px: 3,
                      py: 1,
                      background:
                        "linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)",
                      "&:hover": {
                        background:
                          "linear-gradient(45deg, #1976D2 30%, #00B4E5 90%)",
                      },
                    }}
                  >
                    注册
                  </Button>
                </>
              )}
            </Stack>

            {/* Mobile Menu Button */}
            <IconButton
              color="inherit"
              aria-label="open drawer"
              edge="end"
              onClick={handleDrawerToggle}
              sx={{
                ml: "auto",
                display: { md: "none" },
              }}
            >
              <MenuIcon />
            </IconButton>
          </Toolbar>
        </Container>
      </AppBar>

      {/* Mobile Drawer */}
      <Drawer
        anchor="right"
        open={mobileOpen}
        onClose={handleDrawerToggle}
        ModalProps={{
          keepMounted: true,
        }}
        PaperProps={{
          sx: {
            width: "100%",
            bgcolor: "black",
          },
        }}
      >
        {drawer}
      </Drawer>

      {/* Toolbar Spacer */}
      <Toolbar
        sx={{
          height: { xs: 64, md: 80 },
          transition: "height 0.3s",
        }}
      />
    </>
  );
}
