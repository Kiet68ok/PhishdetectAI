import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthShell } from "../components/AuthShell";
import { GoogleLoginButton } from "../components/GoogleAuth";
import { AuthPasswordField } from "../components/AuthPasswordField";
import { authError } from "../api/auth-errors";
import "../auth.css";

const PASSWORD_RULE = /^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$/;

export function RegisterPage() {
  const { register, user } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [deadline, setDeadline] = useState(0);
  const [now, setNow] = useState(Date.now());
  const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));

  useEffect(() => {
    if (!deadline) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);

  if (user) return <Navigate to={user.role === "admin" ? "/admin" : "/"} replace />;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (isSubmitting || remaining > 0) return;
    setError("");
    if (!username.trim()) { setError("Tên người dùng không được để trống."); return; }
    if (!PASSWORD_RULE.test(password) || new TextEncoder().encode(password).length > 72) {
      setError("Mật khẩu cần ít nhất 8 ký tự, một chữ hoa, một chữ số và một ký tự đặc biệt; tối đa 72 byte UTF-8."); return;
    }
    if (password !== confirmPassword) { setError("Mật khẩu xác nhận không khớp."); return; }
    setIsSubmitting(true);
    try {
      const result = await register(email, username, password, confirmPassword);
      navigate("/verification-pending", { replace: true, state: {
        email: result.email, deliveryStatus: result.delivery_status,
        retryAt: Date.now() + result.resend_after_seconds * 1000,
      } });
    } catch (err) {
      const detail = authError(err, "Chưa tạo được tài khoản. Vui lòng thử lại.");
      setError(detail.message);
      if (detail.retryAfter) setDeadline(Date.now() + detail.retryAfter * 1000);
    } finally { setNow(Date.now()); setIsSubmitting(false); }
  }

  return <AuthShell>
    <div className="panel auth-card">
      <div className="auth-eyebrow">Tài khoản PhishDetect AI</div>
      <h1>Tạo tài khoản của bạn</h1>
      <p className="auth-lead">Lưu lịch sử phân tích và quản lý phản hồi trong một không gian riêng.</p>
      <div className="auth-steps" aria-label="Các bước đăng ký"><span className="current">01 · Tạo tài khoản</span><i /><span>02 · Xác minh email</span></div>
      <form onSubmit={handleSubmit} className="auth-form" aria-busy={isSubmitting}>
        <div className="auth-field"><label htmlFor="register-username">Tên người dùng</label>
          <input id="register-username" autoComplete="username" required maxLength={50} value={username}
            onChange={e => setUsername(e.target.value)} className="input-field" disabled={isSubmitting} placeholder="Tên bạn muốn sử dụng" />
        </div>
        <div className="auth-field"><label htmlFor="register-email">Địa chỉ email</label>
          <input id="register-email" type="email" autoComplete="email" required maxLength={255} value={email}
            onChange={e => setEmail(e.target.value)} className="input-field" disabled={isSubmitting} placeholder="ban@example.com" aria-describedby="email-help" />
          <p id="email-help" className="auth-help">Dùng email bạn có thể truy cập để nhận liên kết xác minh.</p>
        </div>
        <div>
          <AuthPasswordField id="register-password" label="Mật khẩu" autoComplete="new-password" required
            value={password} onChange={e => setPassword(e.target.value)} disabled={isSubmitting} aria-describedby="password-help" />
          <p id="password-help" className="auth-help">Ít nhất 8 ký tự, gồm chữ hoa, chữ số và ký tự đặc biệt. Tối đa 72 byte UTF-8.</p>
        </div>
        <AuthPasswordField id="register-confirm-password" label="Xác nhận mật khẩu" autoComplete="new-password" required
          value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} disabled={isSubmitting} />
        {error && <div role="alert" className="auth-notice error"><AlertCircle size={17} /><span>{error}</span></div>}
        <button type="submit" disabled={isSubmitting || remaining > 0} className="btn-primary w-full">
          {remaining > 0 ? `Thử lại sau ${remaining}s` : isSubmitting ? "Đang tạo tài khoản…" : <>Tạo tài khoản <ArrowRight size={17} /></>}
        </button>
        <div className="auth-notice"><ShieldCheck size={17} className="text-cyan" /><span>Tài khoản mới chỉ có thể đăng nhập sau khi xác minh email.</span></div>
      </form>
      <GoogleLoginButton register />
    </div>
    <p className="auth-footer">Đã có tài khoản? <Link to="/login">Đăng nhập</Link><br />
      Chưa nhận được liên kết? <Link to="/verification-pending">Gửi lại email xác minh</Link>
    </p>
  </AuthShell>;
}
