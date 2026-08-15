import { createTheme } from '@mui/material/styles';

// 创建MUI主题
const theme = createTheme({
  palette: {
    mode: 'dark',
    primary: {
      main: '#6366F1', // indigo-600
    },
    secondary: {
      main: '#A855F7', // purple-500
    },
    background: {
      default: '#111827', // gray-900
      paper: '#1F2937', // gray-800
    },
    text: {
      primary: '#FFFFFF',
      secondary: '#D1D5DB', // gray-300
    },
  },
  components: {
    MuiAppBar: {
      defaultProps: {
        color: 'transparent',
      },
    },
  },
});

export default theme;