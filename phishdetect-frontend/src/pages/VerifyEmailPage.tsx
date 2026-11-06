import { useLayoutEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { AlertCircle, Check, ShieldCheck } from "lucide-react";
import { authApi } from "../api";
import { errorMessage } from "../api/errors";
import { AuthShell } from "../components/AuthShell";

const TOKEN_PATTERN = /^[A-Za-z0-9_-]{43}$/;

function tokenFromFragment(hash: string): string {
  return new URLSearchParams(hash.startsWith("#") ? hash.slice(1) : hash).get("token") ?? "";
}

export function VerifyEmailPage() {
  const location = useLocation();
  const [token, setToken] = useState(() => tokenFromFragment(location.hash));
  const [status, setStatus] = useState<"ready" | "loading" | "done" | "error">("ready");
  const [error, setError] = useState("");

  useLayoutEffect(() => {
    const incoming = tokenFromFragment(location.hash);
    setToken(incoming);
    setStatus("ready");
    setError("");

    if (incoming) {
      // Fragments are not sent in requests or Referer headers. Remove this
      // credential from visible browser history before the user can continue.
      window.history.replaceState(window.history.state, "", location.pathname + location.search);
    }
  }, [location.hash, location.pathname, location.search]);

  const validToken = TOKEN_PATTERN.test(token);
  const completed = status === "done";
  const failed = status === "error" || (!validToken && !completed);

  async function verify() {
    if (!validToken || status === "loading") return;
    setStatus("loading");
    setError("");
    try {
      await authApi.verifyEmail(token);
      setToken("");
      setStatus("done");
    } catch (requestError) {
      setError(errorMessage(requestError, "Chưa xác minh được email. Vui lòng thử lại."));
      setStatus("error");
    }
  }

  return (
    <AuthShell>
      <div className="panel p-7 space-y-5">
        <div className={`w-12 h-12 rounded-xl border flex items-center justify-center ${completed ? "bg-safe/10 border-safe/20 text-safe" : failed ? "bg-danger/10 border-danger/20 text-danger" : "bg-cyan/10 border-cyan/20 text-cyan"}`}>
          {completed ? <Check size={24} /> : failed ? <AlertCircle size={24} /> : <ShieldCheck size={24} />}
        </div>
        <div>
          <h1 className="text-2xl font-extrabold mb-2">
            {completed ? "Xác minh email thành công" : failed ? "Chưa thể xác minh email" : "Hoàn tất xác minh email"}
          </h1>
          <p className="text-sm text-ink-dim leading-relaxed">
            {completed
              ? "Tài khoản của bạn đã được kích hoạt. Bạn có thể đăng nhập và sử dụng PhishDetect AI."
              : failed
                ? "Liên kết có thể thiếu mã, đã hết hạn hoặc đã được sử dụng. Hãy yêu cầu một email xác minh mới."
                : "Mã xác minh đã được lấy an toàn từ liên kết email. Nhấn nút bên dưới để xác nhận tài khoản."}
          </p>
        </div>

        {failed && <p role="alert" className="text-sm text-danger">{error || "Liên kết xác minh chưa đầy đủ. Hãy mở lại liên kết trong email mới nhất."}</p>}
        {completed && <p role="status" className="text-sm text-safe">Địa chỉ email đã được xác nhận.</p>}

        <div className="flex flex-wrap gap-3">
          {validToken && !completed && <button type="button" className="btn-primary" disabled={status === "loading"} onClick={verify}>
            {status === "loading" ? "Đang xác minh..." : "Xác minh email"}
          </button>}
          {failed && <Link to="/verification-pending" className="btn-secondary">Gửi lại email xác minh</Link>}
          <Link to="/login" className={completed ? "btn-primary" : "btn-secondary"}>Đến trang đăng nhập</Link>
        </div>
      </div>
    </AuthShell>
  );
}
