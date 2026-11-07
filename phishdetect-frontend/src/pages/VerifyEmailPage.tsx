import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { AlertCircle, Check, ShieldCheck } from "lucide-react";
import { authApi } from "../api";
import { authError } from "../api/auth-errors";
import { AuthShell } from "../components/AuthShell";
import "../auth.css";

export function VerifyEmailPage() {
  const location = useLocation();
  const [token, setToken] = useState(() => new URLSearchParams(location.hash.slice(1)).get("token") ?? "");
  const [status, setStatus] = useState<"ready" | "loading" | "done" | "error">("ready");
  const [error, setError] = useState("");
  useEffect(() => {
    const incoming = new URLSearchParams(location.hash.slice(1)).get("token");
    if (incoming) {
      setToken(incoming);
      setStatus("ready");
      setError("");
      // Remove credentials from the visible address/history; keep only in component memory.
      window.history.replaceState(window.history.state, "", location.pathname);
    }
  }, [location.hash, location.pathname]);
  const valid = /^[A-Za-z0-9_-]{43}$/.test(token);
  async function verify() {
    if (!valid || status === "loading") return;
    setStatus("loading"); setError("");
    try { await authApi.verifyEmail(token); setStatus("done"); setToken(""); }
    catch (err) { setError(authError(err, "Chưa xác minh được email. Vui lòng thử lại.").message); setStatus("error"); }
  }
  const success = status === "done";
  const failed = status === "error" || (!valid && !success);
  return <AuthShell><div className="panel auth-card">
    <div className={`auth-status-icon ${success ? "success" : failed ? "error" : ""}`}>
      {success ? <Check size={28} /> : failed ? <AlertCircle size={28} /> : <ShieldCheck size={28} />}
    </div>
    <div className="auth-eyebrow">Xác minh email</div>
    <h1>{success ? "Xác minh email thành công" : failed ? "Chưa thể xác minh email" : "Hoàn tất bước xác minh"}</h1>
    <p className="auth-lead">
      {success ? "Tài khoản PhishDetect AI của bạn đã được kích hoạt. Bạn có thể đăng nhập và bắt đầu sử dụng hệ thống."
      : failed ? "Bạn có thể yêu cầu một email xác minh mới nếu liên kết không còn hiệu lực."
      : "Nhấn nút bên dưới để xác nhận địa chỉ email và kích hoạt tài khoản của bạn."}
    </p>
    {failed && <div role="alert" className="auth-notice error"><AlertCircle size={17} /><span>{error || "Liên kết thiếu mã xác minh hoặc thuộc phiên bản cũ. Hãy mở lại liên kết trong email mới nhất."}</span></div>}
    {success && <p role="status" className="auth-notice"><ShieldCheck size={17} />Địa chỉ email đã được xác nhận.</p>}
    <div className="auth-actions">
      {valid && !success && <button className="btn-primary" disabled={status === "loading"} onClick={verify}>{status === "loading" ? "Đang xác minh…" : "Xác minh email"}</button>}
      {failed && <Link to="/verification-pending" className="btn-secondary">Gửi lại email xác minh</Link>}
      <Link to="/login" className={success ? "btn-primary" : "btn-secondary"}>Đến trang đăng nhập</Link>
    </div>
  </div></AuthShell>;
}
