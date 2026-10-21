import { useAtom, useAtomValue, useSetAtom } from 'jotai';
import {
  userAtom,
  loadingAtom,
  errorAtom,
  isAuthenticatedAtom,
  initAuth,
  login,
  register,
  logout
} from './authStore';
import { atom } from 'jotai';

// Auth hooks
export const useAuthState = () => ({
  user: useAtomValue(userAtom),
  loading: useAtomValue(loadingAtom),
  error: useAtomValue(errorAtom),
  isAuthenticated: useAtomValue(isAuthenticatedAtom)
});

export const useInitAuth = () => useSetAtom(initAuth);
export const useLogin = () => useSetAtom(login);
export const useRegister = () => useSetAtom(register);
export const useLogout = () => useSetAtom(logout);
// useResetPassword 这条钩子随 `resetPass` 一起删了（它零调用，往下打的是不存在的 `/users/*`）。

// 导出直接使用atoms的hooks
export const useUser = () => useAtom(userAtom);
export const useLoading = () => useAtom(loadingAtom);
export const useError = () => useAtom(errorAtom);

export const languageAtom = atom<'zh' | 'en'>('zh'); 