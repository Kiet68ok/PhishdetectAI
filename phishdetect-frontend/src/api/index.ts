import { apiClient } from "./client";
import type {
  AdminScanDetail,
  AdminStats,
  AuditLogItem,
  FeedbackItem,
  FeedbackStatus,
  FeedbackType,
  GuestScanView,
  ScanHistoryPage,
  ScanResult,
  ShapExplanation,
  User,
  C3Model,
  EmailEngine,
  URLEngine,
} from "../types";

// ---- Auth (app/api/routes/auth.py) -------------------------------------

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_hours: number;
}

/** Matches RegistrationOut from app/api/routes/auth.py. */
export interface RegistrationResponse extends User {
  delivery_status: "sent" | "failed";
  resend_after_seconds: number;
}

export interface VerificationMessage {
  message: string;
  resend_after_seconds?: number;
}

export interface ResendVerificationResponse {
  message: string;
  resend_after_seconds: number;
}

export const authApi = {
  googleStatus: () => apiClient.get<{ enabled: boolean }>("/api/auth/google/status"),
  googleStart: () => apiClient.post<{ authorization_url: string }>("/api/auth/google/start", { next: "/" }, { withCredentials: true }),
  googleLink: (current_password: string) => apiClient.post<{ authorization_url: string }>("/api/auth/google/link/start", { current_password }, { withCredentials: true }),
  googleLinked: () => apiClient.get<{ linked: boolean; enabled: boolean; has_password: boolean }>("/api/auth/google/linked"),
  googleComplete: () => apiClient.post<LoginResponse & { linked: boolean; next: string }>("/api/auth/google/complete", {}, { withCredentials: true }),

  forgotPassword: (email: string) => apiClient.post<{ message: string; retry_after_seconds: number }>(
    "/api/auth/forgot-password", { email }),

  resetPassword: (data: { token: string; new_password: string; confirm_password: string }) =>
    apiClient.post("/api/auth/reset-password", data),

  register: (data: { email: string; username: string; password: string; confirm_password: string }) =>
    apiClient.post<RegistrationResponse>("/api/auth/register", data),

  verifyEmail: (token: string) =>
    apiClient.post<VerificationMessage>("/api/auth/verify-email", { token }),

  resendVerification: (email: string) =>
    apiClient.post<ResendVerificationResponse>(
      "/api/auth/resend-verification", { email }),

  login: (data: { email: string; password: string }) =>
    apiClient.post<LoginResponse>("/api/auth/login", data),

  logout: (refresh_token: string) => apiClient.post("/api/auth/logout", { refresh_token }),

  refresh: (refresh_token: string) => apiClient.post<LoginResponse>("/api/auth/refresh", { refresh_token }),

  me: () => apiClient.get<User>("/api/auth/me"),

  changePassword: (data: { current_password: string; new_password: string; keep_refresh_token?: string }) =>
    apiClient.put("/api/auth/change-password", data),
};

// ---- Scan (app/api/routes/scan.py) -------------------------------------

export const scanApi = {
  checkUrl: (url: string) => apiClient.post<ScanResult>("/api/check-url", { url }, { timeout: 100000 }),

  urlEngine: () => apiClient.get<URLEngine>("/api/url-engine", { timeout: 12000 }),

  emailEngine: () => apiClient.get<EmailEngine>("/api/email-engine", { timeout: 12000 }),

  checkEmail: (subject: string, body: string, options?: { sender?: string; raw?: string; model?: C3Model }) =>
    apiClient.post<ScanResult>("/api/check-email", { subject, body, ...options }, { timeout: 100000 }),

  checkEmailFile: (file: File, model: C3Model) => {
    const body = new FormData(); body.append("file", file); body.append("model", model);
    return apiClient.post<ScanResult>("/api/check-email-eml", body, { timeout: 100000 });
  },

  getScan: (scanId: string) => apiClient.get<ScanResult>(`/api/scan/${scanId}`),

  getSharedScan: (token: string) => apiClient.post<GuestScanView>("/api/guest-scan/view", { token }),

  getExplanation: (scanId: string) => apiClient.get<ShapExplanation>(`/api/explain/${scanId}`),
};

// ---- History (app/api/routes/history.py) -------------------------------

export const historyApi = {
  list: (params: { scan_type?: string; result_label?: string; keyword?: string; start_date?: string; end_date?: string; page?: number; page_size?: number }) =>
    apiClient.get<ScanHistoryPage>("/api/history", { params }),

  remove: (scanId: string) => apiClient.delete(`/api/history/${scanId}`),

  bulkRemove: (scanIds: string[]) => apiClient.post("/api/history/bulk-delete", { scan_ids: scanIds }),
};

// ---- Feedback (app/api/routes/feedback.py) -----------------------------

export const feedbackApi = {
  submit: (data: { scan_id: string; feedback_type: FeedbackType; comment?: string }) =>
    apiClient.post<FeedbackItem>("/api/feedback", data),

  mine: () => apiClient.get<FeedbackItem[]>("/api/feedback/mine"),

  adminList: (status?: FeedbackStatus) =>
    apiClient.get<FeedbackItem[]>("/api/feedback/admin", { params: status ? { status } : {} }),

  adminUpdateStatus: (feedbackId: string, status: FeedbackStatus, resolution_note?: string) =>
    apiClient.put<FeedbackItem>(`/api/feedback/admin/${feedbackId}`, { status, resolution_note }),
};

// ---- Admin (app/api/routes/admin.py) ----------------------------------

export const adminApi = {
  stats: () => apiClient.get<AdminStats>("/api/admin/stats"),

  globalHistory: (params: { scan_type?: string; result_label?: string; source?: string; keyword?: string; user_id?: string; start_date?: string; end_date?: string; page?: number; page_size?: number }) =>
    apiClient.get<ScanHistoryPage>("/api/admin/scan-history", { params }),

  scanDetail: (scanId: string) => apiClient.get<AdminScanDetail>(`/api/admin/scan-history/${scanId}`),

  auditLogs: (page = 1, page_size = 50) =>
    apiClient.get<AuditLogItem[]>("/api/admin/audit-logs", { params: { page, page_size } }),
};
