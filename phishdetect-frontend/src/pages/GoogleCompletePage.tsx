import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertCircle, Loader2 } from "lucide-react";
import { AuthShell } from "../components/AuthShell";
import { useAuth } from "../context/AuthContext";
import "../auth.css";

const MESSAGES: Record<string, string> = {
  cancelled: "Bạn đã hủy đăng nhập Google. Tài khoản hiện tại vẫn được giữ nguyên.",
  email_exists: "Email này đã có tài khoản PhishDetect. Hãy đăng nhập bằng mật khẩu rồi liên kết Google trong Hồ sơ.",
  identity_in_use: "Tài khoản Google này đã liên kết với một tài khoản PhishDetect khác.",
  already_linked: "Tài khoản PhishDetect đã có liên kết Google.",
  account_unavailable: "Tài khoản chưa hoạt động hoặc đã bị khóa. Vui lòng liên hệ quản trị viên.",
  expired: "Phiên Google đã hết hạn hoặc đã được sử dụng. Vui lòng bắt đầu lại.",
  reauth_required: "Phiên xác nhận không còn hiệu lực. Hãy đăng nhập và liên kết lại trong Hồ sơ.",
  email_unverified: "Google chưa xác minh email này. Vui lòng sử dụng một email đã được xác minh.",
  invalid_identity: "Không thể xác thực định danh từ Google. Vui lòng thử đăng nhập lại.",
};

export function GoogleCompletePage() {
  const [params] = useSearchParams();
  const { completeGoogle } = useAuth();
  const navigate = useNavigate();
  const initialError = params.get("error");

  // Xử lý hiển thị thông báo lỗi nếu có tham số error trên URL
  const [error, setError] = useState(
    initialError 
      ? MESSAGES[initialError] ?? `Lỗi OAuth không xác định: [${initialError}]` 
      : ""
  );
  
  const pending = useRef<Promise<string> | null>(null);

  useEffect(() => {
    if (initialError) return;
    let active = true;

    // React StrictMode must not consume the one-use cookie twice.
    pending.current ??= completeGoogle();
    pending.current
      .then(next => { 
        if (active) navigate(next, { replace: true }); 
      })
      .catch((err) => { 
        if (active) {
          // 1. In log chi tiết lỗi ra Console (F12) để debug
          console.error("Chi tiết lỗi hoàn tất đăng nhập Google:", err);
          
          // 2. Hiển thị thông báo lỗi cụ thể ra giao diện
          const errorMsg = err?.message || "Phiên đăng nhập không thể hoàn tất. Vui lòng bắt đầu lại; nếu đã liên kết, bạn có thể đăng nhập bằng Google.";
          setError(errorMsg);
        }
      });

    return () => { active = false; };
  }, [completeGoogle, initialError, navigate]);

  return (
    <AuthShell>
      <div className="panel auth-card">
        <div className="auth-eyebrow">Đăng nhập Google</div>
        <h1>{error ? "Chưa thể tiếp tục" : "Đang xác thực tài khoản"}</h1>
        {error ? (
          <>
            <div className="auth-notice error" role="alert">
              <AlertCircle size={20}/>
              <span>{error}</span>
            </div>
            <div className="flex flex-wrap gap-3 mt-6">
              <Link className="btn-primary" to="/login">Về đăng nhập</Link>
              <Link className="btn-secondary" to="/profile">Đến hồ sơ</Link>
            </div>
          </>
        ) : (
          <p className="auth-notice" role="status">
            <Loader2 className="animate-spin" size={20}/>
            Đang hoàn tất phiên đăng nhập an toàn…
          </p>
        )}
      </div>
    </AuthShell>
  );
}