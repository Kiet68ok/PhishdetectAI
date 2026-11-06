import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, Link2, Loader2 } from "lucide-react";
import { authApi } from "../api";
import { authError } from "../api/auth-errors";
import { AuthPasswordField } from "./AuthPasswordField";

export function GoogleMark() {
  return <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5Z"/>
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6C44.4 38.03 46.98 31.87 46.98 24.55Z"/>
    <path fill="#FBBC05" d="M10.53 28.59A14.4 14.4 0 0 1 9.75 24c0-1.59.27-3.13.78-4.59l-7.98-6.19A23.9 23.9 0 0 0 0 24c0 3.87.93 7.53 2.56 10.78l7.97-6.19Z"/>
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.91-5.8l-7.73-6c-2.15 1.45-4.92 2.3-8.18 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48Z"/>
  </svg>;
}

export function GoogleLoginButton({ register = false }: { register?: boolean }) {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    authApi.googleStatus().then(({ data }) => { if (active) setEnabled(data.enabled); })
      .catch(() => { if (active) { setEnabled(false); setError("Không thể kiểm tra kết nối Google Login. Hãy tải lại trang."); } });
    return () => { active = false; };
  }, []);
  async function start() {
    if (busy || !enabled) return;
    setBusy(true); setError("");
    try {
      const { data } = await authApi.googleStart();
      window.location.assign(data.authorization_url);
    } catch (err) { setError(authError(err, "Không thể bắt đầu đăng nhập Google.").message); setBusy(false); }
  }
  return <div className="google-login">
    <div className="auth-divider"><span>Hoặc</span></div>
    <button type="button" className="google-button" disabled={!enabled || busy} onClick={start} aria-busy={busy}>
      {busy ? <Loader2 size={20} className="animate-spin" aria-hidden="true" /> : <GoogleMark />}
      {busy ? "Đang chuyển đến Google…" : register ? "Đăng ký với Google" : "Tiếp tục với Google"}
    </button>
    {enabled === null && <p className="auth-help" role="status">Đang kiểm tra Google Login…</p>}
    {enabled === false && !error && <p className="auth-help">Google Login chưa được cấu hình trên môi trường này. Bạn vẫn có thể dùng email và mật khẩu.</p>}
    {error && <p className="auth-notice error" role="alert"><AlertCircle size={16}/>{error}</p>}
  </div>;
}

export function GoogleLinkedCard() {
  const [info, setInfo] = useState<{ linked: boolean; enabled: boolean; has_password: boolean } | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    authApi.googleLinked().then(({ data }) => { if (active) setInfo(data); })
      .catch(() => { if (active) setError("Không tải được trạng thái liên kết. Vui lòng tải lại trang."); });
    return () => { active = false; };
  }, []);
  async function link(e: FormEvent) {
    e.preventDefault(); if (busy) return;
    setBusy(true); setError("");
    try {
      const { data } = await authApi.googleLink(password);
      setPassword(""); window.location.assign(data.authorization_url);
    } catch (err) { setPassword(""); setError(authError(err, "Không thể liên kết Google.").message); setBusy(false); }
  }
  return <section className="panel p-5 mt-5 google-profile" aria-labelledby="linked-heading">
    <h2 id="linked-heading" className="text-sm font-semibold flex items-center gap-2 mb-4"><Link2 size={17} className="text-cyan"/>Tài khoản liên kết</h2>
    <div className="google-linked-status"><span className="flex items-center gap-3"><GoogleMark/>Google</span>
      <span className={info?.linked ? "text-safe" : "text-ink-dim"}>
        {info ? info.linked ? <span className="flex items-center gap-1.5"><CheckCircle2 size={15}/>Đã liên kết</span> : "Chưa liên kết" : "Đang tải…"}
      </span>
    </div>
    {info?.linked && <p className="auth-help mt-3">Bạn có thể đăng nhập bằng Google. Các phương thức đăng nhập hiện có được giữ nguyên.</p>}
    {info && !info.linked && !info.enabled && <p className="auth-help mt-3">Google Login chưa được cấu hình trên môi trường này.</p>}
    {info && !info.linked && info.enabled && info.has_password && <form onSubmit={link} className="auth-form mt-4" aria-busy={busy}>
      <p className="auth-help">Nhập lại mật khẩu PhishDetect để xác nhận, sau đó chọn tài khoản Google của bạn.</p>
      <AuthPasswordField id="google-link-password" label="Xác nhận mật khẩu hiện tại" autoComplete="current-password" required
        value={password} onChange={e => setPassword(e.target.value)} disabled={busy}/>
      <button className="google-button" disabled={busy} type="submit"><GoogleMark/>{busy ? "Đang chuyển đến Google…" : "Liên kết Google"}</button>
    </form>}
    {error && <p className="auth-notice error mt-3" role="alert">{error}</p>}
  </section>;
}
