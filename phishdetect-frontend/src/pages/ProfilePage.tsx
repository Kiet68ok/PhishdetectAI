import { authError } from "../api/auth-errors";
import { useState, type FormEvent } from "react";
import { UserCircle, ShieldCheck, KeyRound, Mail, Calendar } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { authApi } from "../api";
import { REFRESH_TOKEN_KEY } from "../api/client";
import { PageHeader, RoleBadge } from "../components/ui";
import { GoogleLinkedCard } from "../components/GoogleAuth";
import { userDisplayName } from "../api/user-display";
import "../auth.css";

const PASSWORD_RULE = /^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$/;

export function ProfilePage() {
  const { user, logout } = useAuth();
  if (!user) return null;

  return (
    <div className="p-8 max-w-3xl">
      <PageHeader icon={<UserCircle size={19} className="text-cyan" />} title="Hồ sơ cá nhân" subtitle="Thông tin tài khoản và cài đặt bảo mật" />

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
        <div className="panel p-5">
          <h2 className="text-sm font-semibold text-ink-dim mb-4">Thông tin tài khoản</h2>
          <dl className="space-y-3.5 text-sm">
            <Row icon={<Mail size={14} />} label="Email" value={user.email} />
            <Row icon={<UserCircle size={14} />} label="Tên hiển thị" value={userDisplayName(user)} />
            <Row icon={<ShieldCheck size={14} />} label="Mã người dùng" value={<span className="font-mono text-xs break-all">{user.id}</span>} />
            <Row
              icon={<ShieldCheck size={14} />}
              label="Vai trò"
              value={<RoleBadge role={user.role} />}
            />
            <Row
              icon={<ShieldCheck size={14} />}
              label="Trạng thái"
              value={<span className="font-mono text-safe">{user.status === "active" ? "Đang hoạt động" : user.status === "pending" ? "Đang chờ" : user.status}</span>}
            />
            <Row
              icon={<Calendar size={14} />}
              label="Tham gia từ"
              value={new Date(user.created_at).toLocaleDateString("vi-VN")}
            />
          </dl>
          <button onClick={() => logout()} className="btn-secondary w-full mt-6 text-xs">
            Đăng xuất khỏi phiên này
          </button>
        </div>

        {user.has_password === false ? <div className="panel p-5"><h2 className="text-sm font-semibold mb-3">Phương thức đăng nhập</h2><p className="text-sm text-ink-dim">Tài khoản này đăng nhập bằng Google và không có mật khẩu PhishDetect.</p></div> : <ChangePasswordCard />}
      </div>
      <GoogleLinkedCard />
    </div>
  );
}

function Row({ icon, label, value }: { icon: React.ReactNode; label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="flex items-center gap-2 text-ink-dim text-xs">
        {icon}
        {label}
      </span>
      <span className="text-ink font-medium text-right min-w-0 max-w-[65%] [overflow-wrap:anywhere]">{value}</span>
    </div>
  );
}

function ChangePasswordCard() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (isSubmitting) return;
    setError(null);
    setSuccess(false);

    if (!PASSWORD_RULE.test(next)) {
      setError("Mật khẩu mới cần có ít nhất 8 ký tự, một chữ cái viết hoa, một chữ số và một ký tự đặc biệt.");
      return;
    }
    if (new TextEncoder().encode(next).length > 72) {
      setError("Mật khẩu mới quá dài. Tối đa 72 byte UTF-8; ký tự có dấu có thể chiếm hơn một byte.");
      return;
    }
    if (next !== confirm) {
      setError("Mật khẩu mới và phần xác nhận không khớp.");
      return;
    }

    setIsSubmitting(true);
    try {
      // Gửi kèm refresh token của phiên này để backend giữ lại phiên hiện tại,
      // còn các phiên đăng nhập ở nơi khác sẽ bị đăng xuất.
      const keep = localStorage.getItem(REFRESH_TOKEN_KEY) ?? undefined;
      await authApi.changePassword({ current_password: current, new_password: next, keep_refresh_token: keep });
      setSuccess(true);
      setCurrent("");
      setNext("");
      setConfirm("");
    } catch (err: any) {
      setError(authError(err, "Không thể đổi mật khẩu.").message);
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="panel p-5">
      <h2 className="text-sm font-semibold text-ink-dim mb-4 flex items-center gap-2">
        <KeyRound size={15} /> Đổi mật khẩu
      </h2>
      <form onSubmit={handleSubmit} className="space-y-3.5">
        <div>
          <label htmlFor="current-password" className="text-xs text-ink-dim block mb-1.5">Mật khẩu hiện tại</label>
          <input
            id="current-password"
            type="password"
            autoComplete="current-password"
            required
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            className="input-field"
          />
        </div>
        <div>
          <label htmlFor="new-password" className="text-xs text-ink-dim block mb-1.5">Mật khẩu mới</label>
          <input
            id="new-password"
            type="password"
            autoComplete="new-password"
            required
            value={next}
            onChange={(e) => setNext(e.target.value)}
            className="input-field"
          />
          <p className="text-[11px] text-ink-dim mt-1">Ít nhất 8 ký tự, 1 chữ hoa, 1 chữ số và 1 ký tự đặc biệt.</p>
        </div>
        <div>
          <label htmlFor="confirm-new-password" className="text-xs text-ink-dim block mb-1.5">Xác nhận mật khẩu mới</label>
          <input
            id="confirm-new-password"
            type="password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className="input-field"
          />
        </div>

        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        {success && <p role="status" className="text-sm text-safe">Đổi mật khẩu thành công. Các phiên đăng nhập khác đã được đăng xuất.</p>}

        <button type="submit" disabled={isSubmitting} className="btn-primary w-full">
          {isSubmitting ? "Đang cập nhật..." : "Cập nhật mật khẩu"}
        </button>
      </form>
    </div>
  );
}
