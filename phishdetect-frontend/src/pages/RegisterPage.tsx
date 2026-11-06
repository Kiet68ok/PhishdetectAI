import { errorMessage } from "../api/errors";
import { useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { UserPlus, MailCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthShell } from "../components/AuthShell";
import { GoogleLoginButton } from "../components/GoogleAuth";

const PASSWORD_RULE = /^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$/;

export function RegisterPage() {
  const { register, user } = useAuth();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [verificationToken, setVerificationToken] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // SCR-02: Registration is Guest-only.
  if (user) return <Navigate to={user.role === "admin" ? "/admin" : "/"} replace />;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (isSubmitting) return;
    setError(null);

    if (!username.trim()) {
      setError("Tên người dùng không được để trống.");
      return;
    }
    if (!PASSWORD_RULE.test(password)) {
      setError("Mật khẩu cần có ít nhất 8 ký tự, một chữ cái viết hoa, một chữ số và một ký tự đặc biệt.");
      return;
    }
    if (new TextEncoder().encode(password).length > 72) {
      setError("Mật khẩu quá dài. Tối đa 72 byte UTF-8; ký tự có dấu có thể chiếm hơn một byte.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Mật khẩu xác nhận không khớp.");
      return;
    }

    setIsSubmitting(true);
    try {
      setVerificationToken(await register(email, username, password, confirmPassword));
      setDone(true);
    } catch (err: any) {
      setError(errorMessage(err, "Đăng ký không thành công."));
    } finally {
      setIsSubmitting(false);
    }
  }

  if (done) {
    return (
      <AuthShell>
        <div className="panel p-8 text-center">
          <div className="w-12 h-12 rounded-xl bg-safe/10 border border-safe/20 flex items-center justify-center mx-auto mb-4">
            <MailCheck size={22} className="text-safe" />
          </div>
          <h1 className="text-lg font-bold mb-2">Đã tạo tài khoản</h1>
          <p className="text-sm text-ink-dim">{verificationToken ? "Trong bản chạy cục bộ này, email được mô phỏng. Hãy kích hoạt tài khoản demo bên dưới rồi đăng nhập." : "Tài khoản đang chờ xác minh. Nếu không nhận được email, hãy liên hệ quản trị viên demo để kích hoạt."}</p>
          {verificationToken && <Link to={`/verify-email?token=${encodeURIComponent(verificationToken)}`} className="btn-primary w-full mt-5">Kích hoạt tài khoản demo</Link>}
          <Link to="/login" className="btn-secondary w-full mt-5 inline-flex">
            Quay lại đăng nhập
          </Link>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      <div className="panel p-7">
        <h1 className="text-2xl font-extrabold mb-1 flex items-center gap-2.5">
          <UserPlus size={22} className="text-cyan" /> Tạo tài khoản
        </h1>
        <p className="text-sm text-ink-dim mb-6">Lưu lịch sử quét, xem phần giải thích và gửi phản hồi.</p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="register-email" className="text-sm font-medium text-ink-dim block mb-1.5">Email</label>
            <input id="register-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="input-field" />
          </div>
          <div>
            <label htmlFor="register-username" className="text-sm font-medium text-ink-dim block mb-1.5">Tên người dùng</label>
            <input id="register-username" autoComplete="username" required maxLength={50} value={username} onChange={(e) => setUsername(e.target.value)} className="input-field" />
          </div>
          <div>
            <label htmlFor="register-password" className="text-sm font-medium text-ink-dim block mb-1.5">Mật khẩu</label>
            <input
              id="register-password"
              type="password"
              autoComplete="new-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="input-field"
            />
            <p className="text-[11px] text-ink-dim mt-1">Ít nhất 8 ký tự, 1 chữ hoa, 1 chữ số và 1 ký tự đặc biệt.</p>
          </div>
          <div>
            <label htmlFor="register-confirm-password" className="text-sm font-medium text-ink-dim block mb-1.5">Xác nhận mật khẩu</label>
            <input
              id="register-confirm-password"
              type="password"
              autoComplete="new-password"
              required
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="input-field"
            />
          </div>

          {error && <p role="alert" className="text-sm text-danger">{error}</p>}

          <button type="submit" disabled={isSubmitting} className="btn-primary w-full">
            {isSubmitting ? "Đang tạo tài khoản..." : "Tạo tài khoản"}
          </button>
        </form>
        <GoogleLoginButton register />
      </div>

      <p className="text-sm text-ink-dim text-center mt-4">
        Đã có tài khoản?{" "}
        <Link to="/login" className="text-cyan hover:underline">
          Đăng nhập
        </Link>
      </p>
    </AuthShell>
  );
}
