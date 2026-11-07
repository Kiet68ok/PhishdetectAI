import { authError } from "../api/auth-errors";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useLocation } from "react-router-dom";
import { LogIn } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthShell } from "../components/AuthShell";
import { GoogleLoginButton } from "../components/GoogleAuth";
import "../auth.css";
import { safeInternalRedirect } from "../safe-internal-redirect";

export function LoginPage() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const destination = safeInternalRedirect(location.state?.from, "");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [needsVerification, setNeedsVerification] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // SCR-01: Login is Guest-only — an already-authenticated session skips it.
  if (user) return <Navigate to={destination || (user.role === "admin" ? "/admin" : "/")} replace />;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (isSubmitting) return;
    setError(null);
    setNeedsVerification(false);
    setIsSubmitting(true);
    try {
      const loggedInUser = await login(email, password);
      // Role-aware landing: an admin's primary workspace is the SOC console,
      // not the public marketing dashboard a guest/user starts on.
      navigate(destination || (loggedInUser.role === "admin" ? "/admin" : "/"), { replace: true });
    } catch (err: any) {
      setError(authError(err, "Đăng nhập không thành công. Hãy kiểm tra thông tin đăng nhập.").message);
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <AuthShell>
      <div className="panel p-7">
        <h1 className="text-2xl font-extrabold mb-1 flex items-center gap-2.5">
          <LogIn size={22} className="text-cyan" /> Đăng nhập
        </h1>
        <p className="text-sm text-ink-dim mb-6">Truy cập lịch sử quét, phần giải thích và phản hồi của bạn.</p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="text-sm font-medium text-ink-dim block mb-1.5">Email</label>
            <input
              id="login-email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="input-field"
              placeholder="you@company.com"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="text-sm font-medium text-ink-dim block mb-1.5">Mật khẩu</label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="input-field"
              placeholder="••••••••"
            />
            <div className="auth-inline-link"><Link to="/forgot-password">Quên mật khẩu?</Link></div>
          </div>

          {error && <div role="alert" className="text-sm text-danger space-y-2">
            <p>{error}</p>
            {needsVerification && <Link to="/verification-pending" state={{ email: email.trim() }} className="text-cyan hover:underline inline-block">Gửi lại email xác minh</Link>}
          </div>}

          <button type="submit" disabled={isSubmitting} className="btn-primary w-full">
            {isSubmitting ? "Đang đăng nhập..." : "Đăng nhập"}
          </button>
        </form>
        <GoogleLoginButton />
      </div>

      <p className="text-sm text-ink-dim text-center mt-4">
        Chưa có tài khoản?{" "}
        <Link to="/register" className="text-cyan hover:underline">
          Đăng ký
        </Link>
      </p>
      <p className="text-sm text-ink-dim text-center mt-3"><Link to="/verification-pending" className="text-cyan hover:underline">Gửi lại email xác minh</Link></p>
    </AuthShell>
  );
}
