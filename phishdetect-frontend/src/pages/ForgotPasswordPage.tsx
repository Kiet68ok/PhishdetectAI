import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { AlertCircle, Clock3, KeyRound, MailCheck, Send } from "lucide-react";

import { authApi } from "../api";
import { authError } from "../api/auth-errors";
import { AuthShell } from "../components/AuthShell";
import { useAuth } from "../context/AuthContext";
import "../auth.css";

export function ForgotPasswordPage() {
  const { user } = useAuth();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [deadline, setDeadline] = useState(0);
  const [now, setNow] = useState(Date.now());
  const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));

  useEffect(() => {
    if (!deadline) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);

  if (user) return <Navigate to={user.role === "admin" ? "/admin" : "/profile"} replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || remaining) return;
    setBusy(true); setMessage(""); setError("");
    try {
      const { data } = await authApi.forgotPassword(email.trim());
      setMessage(data.message);
      setDeadline(Date.now() + data.retry_after_seconds * 1000);
    } catch (caught) {
      const detail = authError(caught, "Chưa thể tiếp nhận yêu cầu đặt lại mật khẩu. Vui lòng thử lại sau.");
      setError(detail.message);
      if (detail.retryAfter) setDeadline(Date.now() + detail.retryAfter * 1000);
    } finally { setNow(Date.now()); setBusy(false); }
  }

  return <AuthShell><div className="panel auth-card">
    <div className="auth-status-icon"><KeyRound size={28} /></div>
    <div className="auth-eyebrow">Khôi phục tài khoản</div>
    <h1>Quên mật khẩu?</h1>
    <p className="auth-lead">Nhập email của bạn. Nếu tài khoản đủ điều kiện, chúng tôi sẽ gửi hướng dẫn đặt lại mật khẩu.</p>
    <form className="auth-form" onSubmit={submit} aria-busy={busy}>
      <div className="auth-field"><label htmlFor="forgot-password-email">Email</label>
        <input id="forgot-password-email" className="input-field" type="email" autoComplete="email" required maxLength={255}
          value={email} disabled={busy} onChange={event => setEmail(event.target.value)} placeholder="ban@example.com" />
      </div>
      {error && <div role="alert" className="auth-notice error"><AlertCircle size={17} /><span>{error}</span></div>}
      {message && <div role="status" className="auth-notice"><MailCheck size={17} /><span>{message}</span></div>}
      <button type="submit" className="btn-primary w-full" disabled={busy || remaining > 0}>
        {remaining > 0 ? <><Clock3 size={17} />Gửi lại sau {remaining}s</> : busy ? "Đang gửi yêu cầu…" : <><Send size={16} />Gửi liên kết đặt lại mật khẩu</>}
      </button>
      <p className="auth-help">Để bảo vệ tài khoản, phản hồi này không xác nhận email có tồn tại hoặc có dùng mật khẩu PhishDetect hay không.</p>
    </form>
    <div className="auth-footer"><Link to="/login">← Quay lại đăng nhập</Link></div>
  </div></AuthShell>;
}
