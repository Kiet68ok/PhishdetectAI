import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { authApi, type RegistrationResponse } from "../api";
import { setAuthToken, refreshSession, clearSession, invalidateSession, REFRESH_TOKEN_KEY } from "../api/client";
import axios from "axios";
import { LoadingSpinner } from "../components/ui";
import type { User } from "../types";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<User>;
  completeGoogle: () => Promise<string>;
  register: (email: string, username: string, password: string, confirmPassword: string) => Promise<RegistrationResponse>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);


export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [restoreError, setRestoreError] = useState(false);
  const [restoreAttempt, setRestoreAttempt] = useState(0);

  // On first load, try to restore the session from the refresh token kept
  // in localStorage (access tokens themselves are memory-only and never
  // persisted). This is what makes a page reload NOT log the user out.
  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setRestoreError(false);
    const storedRefreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (!storedRefreshToken) {
      setIsLoading(false);
      return;
    }
    refreshSession()
      .then(async () => {
        const me = await authApi.me();
        if (active) setUser(me.data);
      })
      .catch((error) => {
        if (!active) return;
        setAuthToken(null);
        if (axios.isAxiosError(error) && error.response?.status === 401) clearSession();
        else setRestoreError(true);
      })
      .finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, [restoreAttempt]);

  useEffect(() => {
    const endSession = () => setUser(null);
    const syncSession = (event: StorageEvent) => {
      if (event.storageArea !== localStorage || (event.key !== REFRESH_TOKEN_KEY && event.key !== null)) return;
      invalidateSession();
      setUser(null);
      setRestoreError(false);
      setIsLoading(true);
      setRestoreAttempt(n => n + 1);
    };
    window.addEventListener("phishdetect-session-ended", endSession);
    window.addEventListener("storage", syncSession);
    return () => {
      window.removeEventListener("phishdetect-session-ended", endSession);
      window.removeEventListener("storage", syncSession);
    };
  }, []);

  async function login(email: string, password: string) {
    invalidateSession();
    const { data } = await authApi.login({ email: email.trim(), password });
    setAuthToken(data.access_token);
    localStorage.setItem(REFRESH_TOKEN_KEY, data.refresh_token);
    try {
      const me = await authApi.me();
      setUser(me.data);
      return me.data;
    } catch (error) {
      if (localStorage.getItem(REFRESH_TOKEN_KEY) === data.refresh_token) clearSession();
      throw error;
    }
  }

  async function register(email: string, username: string, password: string, confirmPassword: string) {
    const { data } = await authApi.register({ email: email.trim(), username: username.trim(), password, confirm_password: confirmPassword });
    return data;
  }

  async function completeGoogle() {
    const { data } = await authApi.googleComplete();
    if (data.linked) return "/profile";
    invalidateSession();
    setAuthToken(data.access_token);
    localStorage.setItem(REFRESH_TOKEN_KEY, data.refresh_token);
    try {
      const me = await authApi.me();
      setUser(me.data);
      return data.next === "/profile" ? "/profile" : "/";
    } catch (error) {
      if (localStorage.getItem(REFRESH_TOKEN_KEY) === data.refresh_token) clearSession();
      throw error;
    }
  }

  async function logout() {
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    try {
      if (refreshToken) await authApi.logout(refreshToken);
    } catch {
      // Clear the local session even when the server is unavailable.
    } finally {
      if (localStorage.getItem(REFRESH_TOKEN_KEY) === refreshToken) {
        clearSession();
        setUser(null);
      }
    }
  }

  return (
    <AuthContext.Provider value={{ user, isLoading, login, register, logout, completeGoogle }}>
      {isLoading ? <div className="min-h-screen flex items-center justify-center"><LoadingSpinner label="Đang khôi phục phiên đăng nhập..." /></div> : restoreError ? (
        <div className="min-h-screen flex items-center justify-center p-6"><div className="panel p-8 max-w-md space-y-4">
          <h1 className="text-xl font-bold">Không thể khôi phục phiên đăng nhập</h1>
          <p role="alert" className="text-ink-dim">Dịch vụ không thể tải thông tin tài khoản. Hãy thử lại khi dịch vụ khả dụng hoặc chủ động tiếp tục với tư cách khách.</p>
          <div className="flex flex-wrap gap-3"><button className="btn-primary" onClick={() => setRestoreAttempt(n => n + 1)}>Thử khôi phục phiên</button><button className="btn-secondary" onClick={() => { clearSession(); setRestoreError(false); }}>Tiếp tục với tư cách khách</button></div>
        </div></div>
      ) : children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
