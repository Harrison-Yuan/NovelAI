import { create } from "zustand";

interface LoginCredentials {
  email: string;
  password: string;
  recaptchaToken: string;
}

interface AuthState {
  token: string | null;
  error: string | null;
  login: (credentials: LoginCredentials) => Promise<void>;
  logout: () => void;
  setError: (error: string | null) => void;
}

export const useAuth = create<AuthState>((set) => ({
  token: localStorage.getItem("token"),
  error: null,
  login: async (credentials: LoginCredentials) => {
    try {
      const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || '';
      const response = await fetch(`${apiBaseUrl}/api/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include",
        body: JSON.stringify(credentials),
      });

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "登录失败");
      }

      const data = await response.json();
      localStorage.setItem("token", data.access_token);
      set({ token: data.access_token, error: null });
    } catch (error: unknown) {
      set({ error: error instanceof Error ? error.message : "登录失败" });
      throw error;
    }
  },
  logout: () => {
    localStorage.removeItem("token");
    set({ token: null });
  },
  setError: (error: string | null) => set({ error }),
})); 