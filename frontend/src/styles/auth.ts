import { SxProps, Theme } from '@mui/material/styles';

// 为输入组件错误状态创建样式
const inputErrorStyle = {
  borderColor: "#ff4d4f",
  '&:hover': {
    borderColor: "#ff7875",
  },
  '&.Mui-focused': {
    borderColor: "#ff7875",
  },
} as const;

export const authStyles = {
  container: {
    minHeight: "100vh",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    position: "relative",
    overflow: "hidden",
    background: "linear-gradient(180deg, #000033 0%, #000066 100%)",
  } as SxProps<Theme>,
  
  formWrapper: {
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    textAlign: "center",
    position: "relative",
    zIndex: 1,
  } as SxProps<Theme>,
  
  logoBox: {
    mb: 4,
    p: 1,
    borderRadius: 2,
    background: "rgba(255, 255, 255, 0.1)",
    backdropFilter: "blur(10px)",
  } as SxProps<Theme>,
  
  logoText: {
    fontSize: "16px",
    color: "white",
    fontWeight: 600,
  } as SxProps<Theme>,
  
  title: {
    fontSize: { xs: "32px", sm: "40px" },
    fontWeight: 600,
    color: "white",
    mb: 6,
  } as SxProps<Theme>,
  
  form: {
    width: "100%",
    maxWidth: 400,
    p: 3,
    borderRadius: 3,
    background: "rgba(255, 255, 255, 0.03)",
    backdropFilter: "blur(10px)",
  } as SxProps<Theme>,
  
  input: {
    height: "56px",
    bgcolor: "rgba(255, 255, 255, 0.05)",
    borderRadius: "12px",
    border: "1px solid",
    borderColor: "rgba(255, 255, 255, 0.1)",
    "& .MuiOutlinedInput-notchedOutline": {
      border: "none",
    },
    "&:hover": {
      borderColor: "rgba(255, 255, 255, 0.3)",
    },
    "&.Mui-focused": {
      borderColor: "primary.main",
    },
    "& input": {
      color: "white",
      fontSize: "16px",
      "&::placeholder": {
        color: "rgba(255, 255, 255, 0.5)",
        opacity: 1,
      },
    },
  } as SxProps<Theme>,
  
  // 作为常量定义，这样直接引用不会有类型错误
  inputError: inputErrorStyle,
  
  helperText: {
    color: "#ff4d4f",
    fontSize: "14px",
    mt: 1,
  } as SxProps<Theme>,
  
  passwordToggle: { 
    color: "rgba(255, 255, 255, 0.5)" 
  } as SxProps<Theme>,
  
  button: {
    height: "56px",
    bgcolor: "rgba(255, 255, 255, 0.1)",
    color: "white",
    textTransform: "none",
    fontSize: "16px",
    fontWeight: 500,
    borderRadius: "12px",
    '&:hover': {
      bgcolor: "rgba(255, 255, 255, 0.2)",
    },
    '&.Mui-disabled': {
      color: "rgba(255, 255, 255, 0.3)",
    },
  } as SxProps<Theme>,
  
  codeButton: {
    minWidth: "120px",
    height: "56px",
    bgcolor: "rgba(255, 255, 255, 0.1)",
    color: "white",
    textTransform: "none",
    fontSize: "14px",
    fontWeight: 500,
    borderRadius: "12px",
    '&:hover': {
      bgcolor: "rgba(255, 255, 255, 0.2)",
    },
    '&.Mui-disabled': {
      color: "rgba(255, 255, 255, 0.3)",
    },
  } as SxProps<Theme>,
  
  errorText: { 
    fontSize: "14px",
    my: 2,
  } as SxProps<Theme>,
  
  linkText: {
    color: "rgba(255, 255, 255, 0.5)",
    textAlign: "center",
    fontSize: "14px",
    mt: 2,
  } as SxProps<Theme>,
  
  link: {
    color: "#2196F3",
    textDecoration: "none",
    "&:hover": {
      textDecoration: "underline",
    },
  } as SxProps<Theme>,
  
  bgEffectTop: {
    position: "fixed",
    top: "10%",
    left: "50%",
    transform: "translateX(-50%)",
    width: "140%",
    height: "300px",
    background: "linear-gradient(to right, #2196F3, #7e57c2)",
    opacity: 0.5,
    borderRadius: "50%",
    filter: "blur(100px)",
    pointerEvents: "none",
  } as SxProps<Theme>,
  
  bgEffectBottom: {
    position: "fixed",
    bottom: "10%",
    left: "50%",
    transform: "translateX(-50%)",
    width: "140%",
    height: "300px",
    background: "linear-gradient(to right, #2196F3, #00bcd4)",
    opacity: 0.5,
    borderRadius: "50%",
    filter: "blur(100px)",
    pointerEvents: "none",
  } as SxProps<Theme>,
  
  alert: { 
    width: "100%" 
  } as SxProps<Theme>,
  
  googleButton: {
    py: 1.5,
    bgcolor: "#4285f4",
    color: "white",
    textTransform: "none",
    fontSize: "15px",
    fontWeight: 500,
    borderRadius: "12px",
    "&:hover": {
      bgcolor: "#3367d6",
    },
  } as SxProps<Theme>,
  
  emailButton: {
    py: 1.5,
    bgcolor: "rgba(255, 255, 255, 0.1)",
    color: "white",
    textTransform: "none",
    fontSize: "15px",
    fontWeight: 500,
    borderRadius: "12px",
    "&:hover": {
      bgcolor: "rgba(255, 255, 255, 0.15)",
    },
  } as SxProps<Theme>,
  
  backButton: {
    color: "rgba(255, 255, 255, 0.5)",
    textTransform: "none",
    fontSize: "14px",
    "&:hover": {
      color: "white",
      background: "none",
    },
  } as SxProps<Theme>,
}; 

// 提供一个辅助函数来合并样式，避免类型错误
export const combineStyles = (base: SxProps<Theme>, error: boolean, errorStyle: SxProps<Theme>): SxProps<Theme> => {
  return error ? { ...base, ...errorStyle } as SxProps<Theme> : base;
}; 