import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { errorMessage } from "../api/errors";
import { AuthShell } from "../components/AuthShell";
import { LoadingSpinner } from "../components/ui";

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setStatus("loading");
    setError("");
    if (!token) { setError("Liên kết xác minh chưa đầy đủ."); setStatus("error"); return; }
    apiClient.get("/api/auth/verify-email", { params: { token } })
      .then(() => { if (active) setStatus("done"); })
      .catch((e) => { if (active) { setError(errorMessage(e)); setStatus("error"); } });
    return () => { active = false; };
  }, [token, retry]);
  return <AuthShell><div className="panel p-6 space-y-4">
    <h1 className="text-xl font-bold">Xác minh tài khoản</h1>
    {status === "loading" ? <LoadingSpinner label="Đang xác minh tài khoản..." /> :
      status === "done" ? <p className="text-safe">Email đã được xác minh. Bạn có thể đăng nhập.</p> : <p role="alert" className="text-danger">{error}</p>}
    {status === "error" && token && <button className="btn-secondary" onClick={() => setRetry(n => n + 1)}>Thử xác minh lại</button>}
    <Link to="/login" className="btn-primary">Đến trang đăng nhập</Link>
  </div></AuthShell>;
}
