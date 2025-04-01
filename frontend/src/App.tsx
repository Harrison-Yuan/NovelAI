import { BrowserRouter } from "react-router-dom";
import { ThemeProvider } from "@mui/material/styles";
import CssBaseline from "@mui/material/CssBaseline";
import theme from "./theme";
import AppRoutes from "./routes";
import { Suspense } from "react";

export default function App() {
  return (
    <BrowserRouter>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        <Suspense
          fallback={
            <div className="flex items-center justify-center h-screen">
              加载中...
            </div>
          }
        >
          <AppRoutes />
        </Suspense>
      </ThemeProvider>
    </BrowserRouter>
  );
}
