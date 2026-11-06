import axios from "axios";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";
export const REFRESH_TOKEN_KEY = "phishdetect_refresh_token";
let refreshPromise: Promise<string> | null = null;
let sessionGeneration = 0;

declare module "axios" {
  interface AxiosRequestConfig {
    _sessionGeneration?: number;
    _retried?: boolean;
  }
}

// Invalidate pending work without deleting a new session saved by another tab.
export function invalidateSession() {
  sessionGeneration += 1;
  currentToken = null;
  refreshPromise = null;
}

export function clearSession() {
  invalidateSession();
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  window.dispatchEvent(new Event("phishdetect-session-ended"));
}

export function refreshSession(): Promise<string> {
  if (refreshPromise) return refreshPromise;
  const refresh_token = localStorage.getItem(REFRESH_TOKEN_KEY);
  if (!refresh_token) return Promise.reject(new Error("No session"));
  const generation = sessionGeneration;
  const pending = axios.post(`${BASE_URL}/api/auth/refresh`, { refresh_token }, { timeout: 15000 })
    .then(({ data }) => {
      if (generation !== sessionGeneration || localStorage.getItem(REFRESH_TOKEN_KEY) !== refresh_token) {
        throw new axios.CanceledError("Session changed");
      }
      setAuthToken(data.access_token);
      return data.access_token as string;
    }).finally(() => { if (refreshPromise === pending) refreshPromise = null; });
  refreshPromise = pending;
  return pending;
}

export const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 20000,
  headers: { "X-Client-Source": "web" },
});

// Access token lives in memory (set by AuthContext) rather than being read
// from localStorage on every request; this module just exposes a setter.
let currentToken: string | null = null;
export function setAuthToken(token: string | null) {
  currentToken = token;
}

apiClient.interceptors.request.use((config) => {
  if (config._sessionGeneration !== undefined && config._sessionGeneration !== sessionGeneration) {
    throw new axios.CanceledError("Session changed");
  }
  config._sessionGeneration = sessionGeneration;
  if (currentToken) {
    config.headers.Authorization = `Bearer ${currentToken}`;
  }
  return config;
});

apiClient.interceptors.response.use((response) => {
  if (response.config._sessionGeneration !== sessionGeneration) throw new axios.CanceledError("Session changed");
  return response;
}, async (error) => {
  const config = error.config;
  if (config?._sessionGeneration !== undefined && config._sessionGeneration !== sessionGeneration) {
    throw new axios.CanceledError("Session changed");
  }
  if (error.response?.status !== 401 || !config ||
      /\/auth\/(login|register|refresh|verify-email|resend-verification|forgot-password|reset-password|google\/(start|complete))/.test(config.url ?? "")) throw error;
  if (config._retried || !localStorage.getItem(REFRESH_TOKEN_KEY)) {
    clearSession();
    throw error;
  }
  config._retried = true;
  try {
    const token = await refreshSession();
    config.headers.Authorization = `Bearer ${token}`;
  } catch (refreshError) {
    if (config._sessionGeneration === sessionGeneration && axios.isAxiosError(refreshError) && refreshError.response?.status === 401) clearSession();
    throw refreshError;
  }
  return apiClient(config);
});
