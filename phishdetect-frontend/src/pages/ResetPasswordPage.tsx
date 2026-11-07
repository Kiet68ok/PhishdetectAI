import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { AlertCircle, Check, KeyRound, ShieldCheck } from "lucide-react";
import { authApi } from "../api";
import { authError } from "../api/auth-errors";
import { AuthPasswordField } from "../components/AuthPasswordField";
import { AuthShell } from "../components/AuthShell";
import "../auth.css";

const PASSWORD_RULE = /^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$/;

export function ResetPasswordPage() {
  const location = useLocation();
  const [token, setToken] = useState(() => new URLSearchParams(location.hash.slice(1)).get("token") ?? "");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [status, setStatus] = useState<"ready" | "loading" | "done" | "error">("ready");
  const [error, setError] = useState("");

  useEffect(() => {
    const incoming = new URLSearchParams(location.hash.slice(1)).get("token");
    if (incoming) {
      setToken(incoming); setStatus("ready"); setError("");
      // A fragment is not sent in HTTP/Referer. Remove it from visible history
      // immediately and keep the credential only in this component's memory.
      window.history.replaceState(window.history.state, "", location.pathname);
    }
  }, [location.hash, location.pathname]);

  const validToken = /^[A-Za-z0-9_-]{43}$/.test(token);
  const completed = status === "done";
  const invalidLink = !validToken && !completed;
  const failed = status === "error" || invalidLink;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!validToken || status === "loading") return;
    setError("");
    if (!PASSWORD_RULE.test(password) || new TextEncoder().encode(password).length > 72) {
      setError("Mật khẩu cần ít nhất 8 ký tự, gồm chữ hoa, chữ số và ký tự đặc biệt; tối đa 72 byte UTF-8.");
      setStatus("ready"); return;
    }
    if (password !== confirmPassword) {
      setError("Mật khẩu xác nhận không khớp."); setStatus("ready"); return;
    }
    setStatus("loading");
    try {
      await authApi.resetPassword({ token, new_password: password, confirm_password: confirmPassword });
      setPassword(""); setConfirmPassword(""); setToken(""); setStatus("done");
    } catch (caught) {
      setError(authError(caught, "Chưa thể đặt lại mật khẩu. Vui lòng yêu cầu liên kết mới.").message);
      setStatus("error");
    }
  }

  return <AuthShell><div className="panel auth-card">
    <div className={`auth-status-icon ${completed ? "success" : failed ? "error" : ""}`}>
      {completed ? <Check size={28} /> : failed ? <AlertCircle size={28} /> : <KeyRound size={28} />}
    </div>
    <div className="auth-eyebrow">Bảo mật tài khoản</div>
    <h1>{completed ? "Đã đặt lại mật khẩu" : invalidLink ? "Liên kết đặt lại mật khẩu không hợp lệ" : "Đặt lại mật khẩu"}</h1>
    <p className="auth-lead">
      {completed ? "Mật khẩu mới đã được lưu. Hãy đăng nhập lại bằng mật khẩu mới."
        : invalidLink ? "Hãy mở liên kết trong email hoặc yêu cầu một liên kết mới."
        : "Tạo mật khẩu mới cho tài khoản PhishDetect AI của bạn."}
    </p>
    {(error || invalidLink) && <div role="alert" className="auth-notice error"><AlertCircle size={17} /><span>{error || "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn."}</span></div>}
    {completed && <div role="status" className="auth-notice"><ShieldCheck size={17} /><span>Mật khẩu mới đã được lưu thành công.</span></div>}
    {validToken && !completed && <form className="auth-form" onSubmit={submit} aria-busy={status === "loading"}>
      <div><AuthPasswordField id="reset-password" label="Mật khẩu mới" autoComplete="new-password" required
        value={password} disabled={status === "loading"} onChange={event => setPassword(event.target.value)} aria-describedby="reset-password-help" />
        <p id="reset-password-help" className="auth-help">Ít nhất 8 ký tự, gồm chữ hoa, chữ số và ký tự đặc biệt. Tối đa 72 byte UTF-8.</p>
      </div>
      <AuthPasswordField id="reset-password-confirm" label="Xác nhận mật khẩu mới" autoComplete="new-password" required
        value={confirmPassword} disabled={status === "loading"} onChange={event => setConfirmPassword(event.target.value)} />
      <button type="submit" className="btn-primary w-full" disabled={status === "loading"}>{status === "loading" ? "Đang lưu mật khẩu mới…" : "Lưu mật khẩu mới"}</button>
    </form>}
    <div className="auth-actions">
      {!completed && <Link to="/forgot-password" className="btn-secondary">Yêu cầu liên kết mới</Link>}
      <Link to="/login" className={completed ? "btn-primary" : "btn-secondary"}>Đến trang đăng nhập</Link>
    </div>
  </div></AuthShell>;
}
