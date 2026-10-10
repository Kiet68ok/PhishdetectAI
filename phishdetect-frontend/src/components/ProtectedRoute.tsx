import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { LoadingSpinner } from "./ui";

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) return <div className="p-8"><LoadingSpinner label="Đang kiểm tra phiên đăng nhập..." /></div>;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />;
  return <>{children}</>;
}

export function AdminRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) return <div className="p-8"><LoadingSpinner label="Đang kiểm tra phiên đăng nhập..." /></div>;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />;
  if (user.role !== "admin") {
    return (
      <div className="p-10 max-w-lg">
        <div className="panel p-8 text-center">
          <ShieldLockedIcon />
          <h2 className="text-lg font-bold mt-4">Khu vực chỉ dành cho quản trị viên</h2>
          <p className="text-sm text-ink-dim mt-2">
            Bạn đang đăng nhập với vai trò <span className="text-ink">người dùng</span>. Khu vực này chỉ dành cho tài khoản quản trị viên.
          </p>
        </div>
      </div>
    );
  }
  return <>{children}</>;
}

function ShieldLockedIcon() {
  return (
    <div className="mx-auto w-12 h-12 rounded-lg bg-warning/15 flex items-center justify-center">
      <span className="text-warning text-xl">🔒</span>
    </div>
  );
}
