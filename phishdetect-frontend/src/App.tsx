import { lazy, Suspense, useLayoutEffect } from "react";
import { BrowserRouter, Routes, Route, Link, useLocation } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { AppLayout } from "./components/layout/AppLayout";
import { ProtectedRoute, AdminRoute } from "./components/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { UrlScanPage } from "./pages/UrlScanPage";
import { EmailScanPage } from "./pages/EmailScanPage";
import { ScanHistoryPage } from "./pages/ScanHistoryPage";
import { MyReportsPage } from "./pages/MyReportsPage";
const AdminPage = lazy(() => import("./pages/AdminPage").then(module => ({ default: module.AdminPage })));
import { ProfilePage } from "./pages/ProfilePage";
import { ScanDetailPage } from "./pages/ScanDetailPage";
import { SharedScanPage } from "./pages/SharedScanPage";
import { ExtensionPage } from "./pages/ExtensionPage";

import { VerifyEmailPage } from "./pages/VerifyEmailPage";
import { VerificationPendingPage } from "./pages/VerificationPendingPage";
import { GoogleCompletePage } from "./pages/GoogleCompletePage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";

function RouteScroll() {
  const { pathname } = useLocation();
  useLayoutEffect(() => { window.scrollTo({ top: 0, behavior: "instant" }); }, [pathname]);
  return null;
}

export default function App() {
  return (
    <BrowserRouter>
      <RouteScroll />
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/auth/google/complete" element={<GoogleCompletePage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/verification-pending" element={<VerificationPendingPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/shared-scan" element={<SharedScanPage />} />

          <Route element={<AppLayout />}>
            {/* UC06/07/08: Guests may scan without an account */}
            <Route path="/" element={<DashboardPage />} />
            <Route path="/url-scan" element={<UrlScanPage />} />
            <Route path="/email-scan" element={<EmailScanPage />} />
            <Route path="/extension" element={<ExtensionPage />} />

            {/* Ownership-gated (SCR-06/07/08) */}
            <Route
              path="/history"
              element={
                <ProtectedRoute>
                  <ScanHistoryPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/reports"
              element={
                <ProtectedRoute>
                  <MyReportsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/profile"
              element={
                <ProtectedRoute>
                  <ProfilePage />
                </ProtectedRoute>
              }
            />
            {/* UC08/UC09/UC26 deep link — ownership enforced server-side */}
            <Route
              path="/scan/:id"
              element={
                <ProtectedRoute>
                  <ScanDetailPage />
                </ProtectedRoute>
              }
            />

            {/* SCR-12..15: admin only */}
            <Route
              path="/admin"
              element={
                <AdminRoute>
                  <Suspense fallback={<div className="p-8" role="status">Đang tải trang quản trị...</div>}><AdminPage /></Suspense>
                </AdminRoute>
              }
            />
            <Route path="*" element={<div className="p-8 space-y-4"><h1 className="text-2xl font-bold">Không tìm thấy trang</h1><p className="text-ink-dim">Địa chỉ này không tồn tại.</p><Link to="/" className="btn-primary">Về trang tổng quan</Link></div>} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
