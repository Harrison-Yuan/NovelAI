import { useAtom, useAtomValue, useSetAtom } from 'jotai';
import {
  userAtom,
  loadingAtom,
  errorAtom,
  isAuthenticatedAtom,
  initAuth,
  login,
  register,
  logout,
  sendCode,
  resetPass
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
export const useSendCode = () => useSetAtom(sendCode);
export const useResetPassword = () => useSetAtom(resetPass);

// 导出直接使用atoms的hooks
export const useUser = () => useAtom(userAtom);
export const useLoading = () => useAtom(loadingAtom);
export const useError = () => useAtom(errorAtom);

export const languageAtom = atom<'zh' | 'en'>('zh');

// Work config store exports
export * from './workConfigStore'; 