import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { AlertCircle, Clock3, MailCheck, Send } from "lucide-react";
import { AuthShell } from "../components/AuthShell";
import { authApi } from "../api";
import { authError } from "../api/auth-errors";
import "../auth.css";

export function VerificationPendingPage() {
  const { state } = useLocation();
  const [email, setEmail] = useState(typeof state?.email === "string" ? state.email : "");
  const [deadline, setDeadline] = useState(typeof state?.retryAt === "number" ? state.retryAt : 0);
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));
  const sent = state?.deliveryStatus === "sent";
  const failed = state?.deliveryStatus === "failed";
  useEffect(() => {
    if (!deadline) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);
  async function resend(e: FormEvent) {
    e.preventDefault();
    if (busy || remaining) return;
    setBusy(true); setMessage(""); setError("");
    try {
      const { data } = await authApi.resendVerification(email.trim());
      setMessage(data.message);
      setDeadline(Date.now() + data.resend_after_seconds * 1000);
    } catch (err) {
      const detail = authError(err, "Chưa gửi được yêu cầu. Vui lòng thử lại sau.");
      setError(detail.message);
      if (detail.retryAfter) setDeadline(Date.now() + detail.retryAfter * 1000);
    } finally { setNow(Date.now()); setBusy(false); }
  }
  return <AuthShell><div className="panel auth-card">
    <div className="auth-status-icon"><MailCheck size={28} /></div>
    <div className="auth-eyebrow">Bước 02 · Xác minh email</div>
    <h1>{failed ? "Chưa gửi được email xác minh" : sent ? "Kiểm tra email của bạn" : "Nhận liên kết xác minh"}</h1>
    <p className="auth-lead">
      {sent ? "Dịch vụ gửi thư đã tiếp nhận email xác minh. Trạng thái này chưa xác nhận email đã đến hộp thư của bạn."
      : failed ? "Tài khoản đã được tạo nhưng dịch vụ gửi thư chưa tiếp nhận email. Bạn có thể gửi lại yêu cầu bên dưới."
      : "Nhập địa chỉ email đã đăng ký để yêu cầu một liên kết xác minh mới."}
      {typeof state?.email === "string" && <span className="auth-email-address">{state.email}</span>}
    </p>
    {sent && <div className="auth-notice"><MailCheck size={17} /><span>Khi nhận được email, hãy mở liên kết để kích hoạt tài khoản. Bạn có thể kiểm tra cả Spam và Quảng cáo.</span></div>}
    <form className="auth-form auth-divider" onSubmit={resend} aria-busy={busy}>
      <div className="auth-field"><label htmlFor="verification-email">Email đăng ký</label>
        <input id="verification-email" className="input-field" type="email" autoComplete="email" required maxLength={255}
          value={email} disabled={busy} onChange={e => setEmail(e.target.value)} placeholder="ban@example.com" />
      </div>
      {error && <div className="auth-notice error" role="alert"><AlertCircle size={17} /><span>{error}</span></div>}
      {message && <p className="auth-notice" role="status">{message}</p>}
      <button type="submit" className="btn-primary w-full" disabled={busy || remaining > 0}>
        {remaining > 0 ? <><Clock3 size={17} />Gửi lại sau {remaining}s</> : busy ? "Đang gửi yêu cầu…" : <><Send size={16} />Gửi lại email xác minh</>}
      </button>
      <p className="auth-help">Để bảo vệ tài khoản, phản hồi này không xác nhận email có tồn tại trong hệ thống hay không.</p>
    </form>
    <div className="auth-footer"><Link to="/login">← Quay lại đăng nhập</Link></div>
  </div></AuthShell>;
}
