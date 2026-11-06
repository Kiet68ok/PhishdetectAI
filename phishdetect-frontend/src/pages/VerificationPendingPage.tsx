import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { AlertCircle, Clock3, MailCheck, Send } from "lucide-react";
import axios from "axios";
import { authApi } from "../api";
import { errorMessage } from "../api/errors";
import { AuthShell } from "../components/AuthShell";

type PendingLocationState = {
  email?: unknown;
  deliveryStatus?: unknown;
  retryAt?: unknown;
};

function retryAfterSeconds(value: unknown): number {
  const seconds = Math.ceil(Number(value));
  return Number.isSafeInteger(seconds) && seconds > 0 ? seconds : 0;
}

export function VerificationPendingPage() {
  const location = useLocation();
  const state = (location.state ?? {}) as PendingLocationState;
  const [email, setEmail] = useState(typeof state.email === "string" ? state.email : "");
  const [deadline, setDeadline] = useState(typeof state.retryAt === "number" ? state.retryAt : 0);
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));
  const deliveryFailed = state.deliveryStatus === "failed";

  useEffect(() => {
    if (!deadline) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);

  async function resend(event: FormEvent) {
    event.preventDefault();
    if (busy || remaining > 0) return;

    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { data } = await authApi.resendVerification(email.trim());
      setMessage(data.message);
      setDeadline(Date.now() + data.resend_after_seconds * 1000);
    } catch (requestError) {
      setError(errorMessage(requestError, "Chưa gửi được yêu cầu. Vui lòng thử lại sau."));
      if (axios.isAxiosError(requestError)) {
        const retryAfter = retryAfterSeconds(requestError.response?.headers["retry-after"]);
        if (retryAfter) setDeadline(Date.now() + retryAfter * 1000);
      }
    } finally {
      setNow(Date.now());
      setBusy(false);
    }
  }

  return (
    <AuthShell>
      <div className="panel p-7 space-y-5">
        <div className="w-12 h-12 rounded-xl bg-safe/10 border border-safe/20 flex items-center justify-center">
          <MailCheck size={22} className="text-safe" />
        </div>
        <div>
          <h1 className="text-2xl font-extrabold mb-2">
            {deliveryFailed ? "Chưa gửi được email xác minh" : "Kiểm tra email của bạn"}
          </h1>
          <p className="text-sm text-ink-dim leading-relaxed">
            {deliveryFailed
              ? "Tài khoản đã được tạo nhưng dịch vụ gửi thư chưa tiếp nhận email. Bạn có thể yêu cầu gửi lại bên dưới."
              : "Mở liên kết trong email để kích hoạt tài khoản. Hãy kiểm tra cả thư mục Spam hoặc Junk."}
          </p>
          {typeof state.email === "string" && <p className="text-sm text-cyan mt-3 break-all">{state.email}</p>}
        </div>

        <form className="space-y-4 border-t border-edge pt-5" onSubmit={resend} aria-busy={busy}>
          <div>
            <label htmlFor="verification-email" className="text-sm font-medium text-ink-dim block mb-1.5">Email đã đăng ký</label>
            <input
              id="verification-email"
              className="input-field"
              type="email"
              autoComplete="email"
              required
              maxLength={255}
              value={email}
              disabled={busy}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="ban@example.com"
            />
          </div>
          {error && <p role="alert" className="text-sm text-danger flex gap-2"><AlertCircle size={17} />{error}</p>}
          {message && <p role="status" className="text-sm text-ink-dim">{message}</p>}
          <button type="submit" className="btn-primary w-full" disabled={busy || remaining > 0}>
            {remaining > 0 ? <><Clock3 size={17} />Gửi lại sau {remaining}s</> : busy ? "Đang gửi yêu cầu..." : <><Send size={16} />Gửi lại email xác minh</>}
          </button>
          <p className="text-xs text-ink-dim leading-relaxed">
            Vì lý do bảo mật, phản hồi này không xác nhận địa chỉ email có tồn tại trong hệ thống hay không.
          </p>
        </form>

        <Link to="/login" className="btn-secondary w-full">Quay lại đăng nhập</Link>
      </div>
    </AuthShell>
  );
}
