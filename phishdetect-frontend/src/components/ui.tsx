import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { ResultLabel, RiskLevel, UserRole } from "../types";

// Tiêu đề đầu mỗi trang: icon phát sáng + tên trang + mô tả ngắn.
export function PageHeader({
  icon,
  title,
  subtitle,
  action,
}: {
  icon: ReactNode;
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="page-header flex items-start justify-between gap-4">
      <div className="flex items-center gap-4 min-w-0">
        <div className="page-icon">{icon}</div>
        <div className="min-w-0">
          <h1 className="font-extrabold text-ink leading-tight">{title}</h1>
          {subtitle && <p className="text-ink-dim">{subtitle}</p>}
        </div>
      </div>
      {action}
    </div>
  );
}

// Nhãn vai trò (ADMIN / USER / GUEST). prefix dùng cho header: "Role: ADMIN".
export function RoleBadge({ role, prefix }: { role: UserRole | "guest"; prefix?: string }) {
  const styles: Record<string, string> = {
    admin: "bg-danger/10 text-ink border-danger/35",
    user: "bg-cyan/15 text-ink border-cyan/35",
    guest: "bg-surface2 text-ink-dim border-edge",
  };
  const dot = role === "admin"
    ? "bg-danger shadow-[0_0_8px_rgb(var(--danger))]"
    : role === "user" ? "bg-cyan shadow-[0_0_8px_rgb(var(--accent))]" : "bg-ink-dim";
  return (
    <span className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-bold font-mono tracking-wide ${styles[role]}`}>
      <span className={`h-2 w-2 rounded-full ${dot}`} />
      {prefix && <span className="font-medium text-ink-dim">{prefix}</span>}
      <span className="uppercase">{({ admin: "Quản trị viên", user: "Người dùng", guest: "Khách" } as const)[role]}</span>
    </span>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPageChange,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
}) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  if (total === 0) return null;

  const from = (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);

  return (
    <div className="flex items-center justify-between gap-4 pt-4 flex-wrap">
      <p className="text-sm text-ink-dim">
        Đang hiển thị <span className="text-ink font-medium">{from}–{to}</span> trên tổng số{" "}
        <span className="text-ink font-medium">{total.toLocaleString("vi-VN")}</span>
      </p>
      <div className="flex items-center gap-1.5">
        <button
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          className="btn-secondary !px-2.5 !py-1.5"
          aria-label="Trang trước"
        >
          <ChevronLeft size={16} />
        </button>
        <span className="text-sm text-ink-dim font-mono px-2">
          Trang {page} / {totalPages}
        </span>
        <button
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          className="btn-secondary !px-2.5 !py-1.5"
          aria-label="Trang sau"
        >
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}

export function EmptyState({ icon, title, hint }: { icon?: ReactNode; title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6">
      {icon && <div className="text-cyan bg-cyan/10 border border-cyan/25 p-3.5 rounded-2xl mb-4 shadow-[0_0_30px_-8px_rgb(var(--accent)/0.6)]">{icon}</div>}
      <p className="text-base text-ink font-semibold">{title}</p>
      {hint && <p className="text-sm text-ink-dim mt-1.5 max-w-sm">{hint}</p>}
    </div>
  );
}

export function ResultPill({ label, modelVersion }: { label: ResultLabel; modelVersion?: string | null }) {
  const isURLNet = modelVersion?.startsWith("urlnet:") ?? false;
  if (isURLNet) {
    const flagged = label === "phishing" || label === "malicious";
    return <span className={flagged ? "pill-phishing" : "pill-safe"}>{flagged ? "URLNET: ĐÃ GẮN CỜ" : "URLNET: CHƯA GẮN CỜ"}</span>;
  }
  const text = ({ phishing: "LỪA ĐẢO", malicious: "ĐỘC HẠI", suspicious: "ĐÁNG NGỜ", safe: "AN TOÀN" } as Record<ResultLabel, string>)[label] ?? label.toUpperCase();
  const cls = label === "phishing" || label === "malicious" ? "pill-phishing" : label === "suspicious" ? "pill-suspicious" : "pill-safe";
  return <span className={cls}>{text}</span>;
}

export function RiskBadge({ level }: { level: RiskLevel }) {
  const styles: Record<RiskLevel, string> = {
    critical: "text-danger",
    high: "text-danger",
    medium: "text-warning",
    low: "text-safe",
  };
  return <span className={`font-mono text-sm font-bold uppercase tracking-wide ${styles[level]}`}>{({ critical: "Rất cao", high: "Cao", medium: "Trung bình", low: "Thấp" } as Record<RiskLevel, string>)[level]}</span>;
}

// Thẻ số liệu ở trang Admin. tone = màu nhấn (viền trên + icon), xem .stat-card.tone-* trong index.css.
export function StatCard({
  label,
  value,
  hint,
  icon,
  tone = "accent",
}: {
  label: string;
  value: string;
  hint?: string;
  icon?: ReactNode;
  tone?: "accent" | "danger" | "safe" | "warning" | "violet";
}) {
  return (
    <div className={`panel stat-card tone-${tone}`}>
      <div className="flex items-center justify-between gap-3 mb-4">
        <span className="text-sm font-medium text-ink-dim">{label}</span>
        {icon && <span className="stat-icon">{icon}</span>}
      </div>
      <div className="text-3xl font-extrabold font-mono text-ink tracking-tight">{value}</div>
      {hint && <div className="text-xs text-ink-dim mt-1.5">{hint}</div>}
    </div>
  );
}

export function LoadingSpinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2.5 text-ink-dim text-sm">
      <div className="h-4 w-4 rounded-full border-2 border-cyan/30 border-t-cyan animate-spin" />
      {label}
    </div>
  );
}
