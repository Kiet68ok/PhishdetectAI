import { errorMessage } from "../api/errors";
import { ModelLab } from "./ModelLab";
import { RequestError } from "../components/RequestError";
import { useEffect, useState, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Activity,
  ClipboardList,
  ScrollText,
  Database,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  ScanLine,
  ShieldAlert,
  Zap,
  Timer,
  MessageSquareWarning,
} from "lucide-react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, BarChart, Bar, XAxis, YAxis, CartesianGrid } from "recharts";
import { adminApi, feedbackApi } from "../api";
import type {
  AdminScanDetail,
  AdminStats,
  AuditLogItem,
  FeedbackItem,
  FeedbackStatus,
  ResultLabel,
  ScanHistoryItem,
  ScanType,
} from "../types";
import { LoadingSpinner, StatCard, PageHeader, Pagination, EmptyState, ResultPill } from "../components/ui";

type Tab = "overview" | "history" | "feedback" | "audit" | "models";

const RESULT_COLOR: Record<ResultLabel, string> = {
  phishing: "#FF5C7C",
  malicious: "#FF8468",
  suspicious: "#F4B544",
  safe: "#00C99A",
};

// Khung tooltip của biểu đồ (recharts nhận style dạng object, không dùng class Tailwind được)
const CHART_TOOLTIP = { background: "#0E1C38", border: "1px solid #213762", borderRadius: 10, fontSize: 13 };

export function AdminPage() {
  const [params, setParams] = useSearchParams();
  const rawTab = params.get("tab");
  const tab: Tab = rawTab === "history" || rawTab === "feedback" || rawTab === "audit" || rawTab === "models" ? rawTab : "overview";
  const setTab = (next: Tab) => setParams({ tab: next });

  return (
    <div className="p-8 max-w-6xl">
      <PageHeader icon={<Activity size={18} className="text-cyan" />} title="Quản trị hệ thống" subtitle="Hoạt động hệ thống, lượt quét, phản hồi và sự kiện kiểm toán" />

      <div className="tab-bar">
        <TabButton active={tab === "models"} onClick={() => setTab("models")} icon={<ScanLine size={16} />} label="Phòng thí nghiệm C3" />
        <TabButton active={tab === "overview"} onClick={() => setTab("overview")} icon={<Activity size={16} />} label="Tổng quan" />
        <TabButton active={tab === "history"} onClick={() => setTab("history")} icon={<Database size={16} />} label="Lịch sử quét toàn hệ thống" />
        <TabButton
          active={tab === "feedback"}
          onClick={() => setTab("feedback")}
          icon={<ClipboardList size={16} />}
          label="Phản hồi"
        />
        <TabButton active={tab === "audit"} onClick={() => setTab("audit")} icon={<ScrollText size={16} />} label="Nhật ký kiểm toán" />
      </div>

      {tab === "overview" && <OverviewTab />}
      {tab === "models" && <ModelLab />}
      {tab === "history" && <GlobalHistoryTab />}
      {tab === "feedback" && <FeedbackTab />}
      {tab === "audit" && <AuditTab />}
    </div>
  );
}

function TabButton({ active, onClick, icon, label }: { active: boolean; onClick: () => void; icon: React.ReactNode; label: string }) {
  return (
    <button onClick={onClick} aria-current={active ? "page" : undefined} className={active ? "active" : ""}>
      {icon}
      {label}
    </button>
  );
}

function OverviewTab() {
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [sample, setSample] = useState<ScanHistoryItem[] | null>(null);

  function load() {
    const request = ++requestId.current;
    setError(null);
    Promise.all([adminApi.stats(), adminApi.globalHistory({ page: 1, page_size: 100 })])
      .then(([statsResponse, historyResponse]) => { if (request === requestId.current) { setStats(statsResponse.data); setSample(historyResponse.data.items); } })
      .catch((e) => { if (request === requestId.current) setError(errorMessage(e)); });
  }
  useEffect(load, []);
  if (error) return <RequestError message={error} retry={load} />;
  if (!stats) return <LoadingSpinner label="Đang tải số liệu..." />;

  const verdictCounts = ["phishing", "malicious", "suspicious", "safe"].map((label) => ({
    name: label,
    value: stats.verdict_counts ? stats.verdict_counts[label] ?? 0 : sample?.filter((s) => s.result_label === label).length ?? 0,
  }));
  const methodCounts = [{ key: "threat_feed", label: "Bản ghi cũ" }, { key: "cache", label: "Bộ nhớ đệm" }, { key: "ml", label: "Mô hình" }].map(({ key, label }) => ({
    method: label,
    count: stats.method_counts ? stats.method_counts[key] ?? 0 : sample?.filter((s) => s.detection_method === key).length ?? 0,
  }));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <StatCard label="Lượt quét (24 giờ)" value={stats.scans_last_24h.toLocaleString("vi-VN")} icon={<ScanLine size={18} />} hint="URL + email, tất cả tài khoản" />
        <StatCard label="Tỷ lệ kết luận có hại" value={`${stats.harmful_detected_rate_pct ?? stats.phishing_detected_rate_pct}%`} icon={<ShieldAlert size={18} />} tone="danger" hint="URL lừa đảo + email độc hại (24 giờ)" />
        <StatCard label="Tỷ lệ dùng cache" value={`${stats.cache_hit_ratio_pct}%`} icon={<Zap size={18} />} tone="safe" hint="Lượt quét URL dùng kết quả từ Redis" />
        <StatCard label="Độ trễ xử lý trung bình" value={`${stats.mean_processing_time_ms} ms`} icon={<Timer size={18} />} tone="violet" hint="Thời gian xử lý trung bình" />
        <StatCard label="Phản hồi đang chờ" value={String(stats.pending_feedback_count)} icon={<MessageSquareWarning size={18} />} tone="warning" hint="Đang chờ xem xét" />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
        <div className="panel p-5">
          <h2 className="text-base font-bold text-ink mb-1">Phân bố kết luận</h2>
          <p className="text-sm text-ink-dim mb-3">{stats.verdict_counts ? `Tất cả ${stats.scans_last_24h} lượt quét trong 24 giờ qua` : `${sample?.length ?? 0} lượt quét gần nhất (tất cả tài khoản)`}</p>
          {!sample ? (
            <LoadingSpinner label="Đang tải..." />
          ) : (stats.verdict_counts ? stats.scans_last_24h === 0 : sample.length === 0) ? (
            <EmptyState title="Chưa ghi nhận lượt quét nào" />
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={verdictCounts} dataKey="value" nameKey="name" innerRadius={55} outerRadius={80} paddingAngle={3} isAnimationActive={false}>
                    {verdictCounts.map((entry) => (
                      <Cell key={entry.name} fill={RESULT_COLOR[entry.name as ResultLabel]} stroke="none" />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={CHART_TOOLTIP} labelStyle={{ color: "#EEF4FF" }} itemStyle={{ color: "#EEF4FF" }} />
                </PieChart>
              </ResponsiveContainer>
              <div className="flex justify-center gap-4 -mt-2">
                {verdictCounts.map((v) => (
                  <div key={v.name} className="flex items-center gap-1.5 text-sm text-ink-dim capitalize">
                    <span className="h-2 w-2 rounded-full" style={{ background: RESULT_COLOR[v.name as ResultLabel] }} />
                    {{ phishing: "Lừa đảo", malicious: "Độc hại", suspicious: "Đáng ngờ", safe: "An toàn" }[v.name as ResultLabel]} ({v.value})
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="panel p-5">
          <h2 className="text-base font-bold text-ink mb-1">Phân loại theo phương pháp phát hiện</h2>
          <p className="text-sm text-ink-dim mb-3">Bản ghi cũ, cache và suy luận mô hình · {stats.method_counts ? "tất cả lượt quét trong 24 giờ qua" : "các lượt quét gần đây"}</p>
          {!sample ? (
            <LoadingSpinner label="Đang tải..." />
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={methodCounts}>
                  <defs>
                    <linearGradient id="barFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#5CA6FF" />
                      <stop offset="100%" stopColor="#245CF6" />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#213762" vertical={false} />
                  <XAxis dataKey="method" stroke="#A0B3D2" fontSize={12} tickLine={false} axisLine={{ stroke: "#213762" }} />
                  <YAxis stroke="#A0B3D2" fontSize={12} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip contentStyle={CHART_TOOLTIP} labelStyle={{ color: "#EEF4FF" }} itemStyle={{ color: "#EEF4FF" }} cursor={{ fill: "#15274A" }} />
                  <Bar dataKey="count" fill="url(#barFill)" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

const PAGE_SIZE = 20;

function GlobalHistoryTab() {
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);
  const [items, setItems] = useState<ScanHistoryItem[] | null>(null);
  const [scanType, setScanType] = useState<ScanType | "">("");
  const [resultLabel, setResultLabel] = useState<ResultLabel | "">("");
  const [keyword, setKeyword] = useState("");
  const [source, setSource] = useState("");
  const [userId, setUserId] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const detailRequest = useRef(0);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [detail, setDetail] = useState<AdminScanDetail | null>(null);

  async function load(targetPage = page) {
    if (startDate && endDate && startDate > endDate) { setError("Ngày bắt đầu phải trước hoặc trùng ngày kết thúc."); return; }
    if (userId && !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(userId)) { setError("Nhập mã người dùng hợp lệ (UUID)."); return; }
    const request = ++requestId.current;
    detailRequest.current += 1;
    setError(null); setExpanded(null); setDetail(null); setItems(null);
    try {
    const { data } = await adminApi.globalHistory({
      keyword: keyword || undefined, source: source || undefined, user_id: userId || undefined,
      start_date: startDate ? new Date(`${startDate}T00:00:00`).toISOString() : undefined,
      end_date: endDate ? new Date(`${endDate}T23:59:59.999`).toISOString() : undefined,
      scan_type: scanType || undefined,
      result_label: resultLabel || undefined,
      page: targetPage,
      page_size: PAGE_SIZE,
    });
    if (request !== requestId.current) return;
    setItems(data.items);
    setTotal(data.total);
    setPage(targetPage);
    } catch (e) { if (request === requestId.current) { setError(errorMessage(e)); setItems([]); } }
  }

  useEffect(() => {
    load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scanType, resultLabel]);

  async function toggleExpand(id: string) {
    const request = ++detailRequest.current;
    setError(null);
    if (expanded === id) {
      setExpanded(null);
      return;
    }
    setExpanded(id);
    setDetail(null);
    try {
      const { data } = await adminApi.scanDetail(id);
      if (request === detailRequest.current) setDetail(data);
    } catch (e) { if (request === detailRequest.current) { setError(errorMessage(e)); setExpanded(null); } }
  }

  return (
    <div>
      {error && <RequestError message={error} retry={() => load(page)} />}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mb-4">
        <input aria-label="Tìm trong lịch sử toàn hệ thống" className="input-field" placeholder="Tìm URL hoặc nội dung email" maxLength={200} value={keyword} onChange={e => setKeyword(e.target.value)} onKeyDown={e => e.key === "Enter" && load(1)} />
        <input aria-label="Lọc theo mã người dùng" className="input-field" placeholder="Mã người dùng (không bắt buộc)" value={userId} onChange={e => setUserId(e.target.value.trim())} />
        <select aria-label="Nguồn lượt quét" className="input-field" value={source} onChange={e => setSource(e.target.value)}><option value="">Tất cả nguồn</option><option value="web">Web</option><option value="extension">Tiện ích</option></select>
        <label className="text-xs text-ink-dim">Từ ngày<input aria-label="Từ ngày toàn hệ thống" className="input-field block mt-1" type="date" value={startDate} onChange={e => setStartDate(e.target.value)} /></label>
        <label className="text-xs text-ink-dim">Đến ngày<input aria-label="Đến ngày toàn hệ thống" className="input-field block mt-1" type="date" value={endDate} onChange={e => setEndDate(e.target.value)} /></label>
        <button className="btn-secondary self-end" onClick={() => load(1)}>Áp dụng bộ lọc</button>
      </div>
      <div className="flex gap-2 mb-5 flex-wrap">
        <select value={scanType} onChange={(e) => setScanType(e.target.value as ScanType | "")} className="input-field w-auto">
          <option value="">Tất cả loại</option>
          <option value="url">URL</option>
          <option value="email">Email</option>
        </select>
        <select
          value={resultLabel}
          onChange={(e) => setResultLabel(e.target.value as ResultLabel | "")}
          className="input-field w-auto"
        >
          <option value="">Tất cả kết luận</option>
          <option value="phishing">Lừa đảo</option>
          <option value="malicious">Email độc hại</option>
          <option value="suspicious">Đáng ngờ</option>
          <option value="safe">An toàn</option>
        </select>
      </div>

      <div className="panel divide-y divide-edge">
        {items === null && (
          <div className="p-5">
            <LoadingSpinner label="Đang tải lịch sử toàn hệ thống..." />
          </div>
        )}
        {!error && items?.length === 0 && <EmptyState icon={<Database size={28} />} title="Không có lượt quét phù hợp với bộ lọc" />}
        {items?.map((item) => (
          <div key={item.id}>
            <button onClick={() => toggleExpand(item.id)} className="w-full p-4 flex items-center gap-4 hover:bg-surface2/60 transition-colors text-left">
              {expanded === item.id ? <ChevronDown size={15} className="text-ink-dim shrink-0" /> : <ChevronRight size={15} className="text-ink-dim shrink-0" />}
              <ResultPill label={item.result_label} modelVersion={item.model_version} />
              <div className="flex-1 min-w-0">
                <div className="text-sm font-mono text-ink truncate">{item.input_preview}</div>
                <div className="text-xs text-ink-dim mt-0.5">
                  {new Date(item.created_at).toLocaleString("vi-VN")} · {item.scan_type === "url" ? "URL" : "Email"} · {item.source === "extension" ? "Tiện ích" : "Web"} · {({ ml: "Mô hình", cache: "Bộ nhớ đệm", threat_feed: "Nguồn dữ liệu cũ" } as Record<string, string>)[item.detection_method] ?? item.detection_method}
                </div>
              </div>
            </button>
            {expanded === item.id && (
              <div className="px-4 pb-4 bg-surface2/30">
                {!detail ? (
                  <LoadingSpinner label="Đang tải bản ghi..." />
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs pl-9 pt-1">
                    <DetailRow label="Mã lượt quét" value={detail.id} mono />
                    <DetailRow label="Mã người dùng" value={detail.user_id ?? "Khách (ẩn danh)"} mono />
                    <DetailRow label="IP máy khách" value={detail.client_ip ?? "—"} mono />
                    <DetailRow label="Phiên bản mô hình" value={detail.model_version ?? "theo quy tắc"} mono />
                    <DetailRow label="Mức rủi ro" value={({ critical: "Rất cao", high: "Cao", medium: "Trung bình", low: "Thấp" } as Record<string, string>)[detail.risk_level] ?? detail.risk_level} />
                    <DetailRow label="Độ trễ" value={`${detail.processing_time_ms} ms`} />
                    <div className="sm:col-span-2 min-w-0">
                      <div className="text-ink-dim mb-1">Toàn bộ dữ liệu đầu vào</div>
                      <div className="font-mono text-ink bg-bg rounded-md p-2.5 break-all border border-edge">{detail.input_data}</div>
                    </div>
                    <div className="sm:col-span-2 min-w-0">
                      <Link to={`/scan/${detail.id}`} state={{ from: "/admin?tab=history" }} className="inline-flex items-center gap-1.5 text-cyan hover:underline">
                        Xem kết quả và phần giải thích <ExternalLink size={12} />
                      </Link>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
      </div>

      {items && items.length > 0 && <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPageChange={(p) => load(p)} />}
    </div>
  );
}

function DetailRow({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <div className="text-ink-dim mb-0.5">{label}</div>
      <div className={`text-ink truncate ${mono ? "font-mono" : "capitalize"}`}>{value}</div>
    </div>
  );
}

function FeedbackTab() {
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);
  const [items, setItems] = useState<FeedbackItem[] | null>(null);
  const [filter, setFilter] = useState<FeedbackStatus | undefined>(undefined);

  async function load() {
    const request = ++requestId.current;
    setError(null); setItems(null);
    try { const { data } = await feedbackApi.adminList(filter); if (request === requestId.current) setItems(data); }
    catch (e) { if (request === requestId.current) { setError(errorMessage(e)); setItems([]); } }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);

  const [updating, setUpdating] = useState<string | null>(null);
  // Ghi chú xử lý admin đang gõ cho từng feedback (key = feedback id). Người dùng thấy ở trang My Feedback.
  const [notes, setNotes] = useState<Record<string, string>>({});

  async function updateStatus(id: string, status: FeedbackStatus) {
    if (updating) return;
    setUpdating(id);
    const note = notes[id]?.trim();
    try {
      await feedbackApi.adminUpdateStatus(id, status, note);
      setNotes(prev => { const next = { ...prev }; delete next[id]; return next; });
      await load();
    }
    catch (e) { setError(errorMessage(e)); }
    finally { setUpdating(null); }
  }

  return (
    <div>
      {error && <RequestError message={error} retry={load} />}
      <div className="flex gap-2 mb-4">
        {(["new", "reviewed", "resolved"] as FeedbackStatus[]).map((s) => (
          <button
            key={s}
            disabled={updating !== null}
            onClick={() => setFilter(filter === s ? undefined : s)}
            className={`pill !px-3.5 !py-1.5 text-sm capitalize ${filter === s ? "bg-cyan/20 text-cyan" : "bg-surface2 text-ink-dim hover:text-ink"}`}
          >
            {{ new: "Mới", reviewed: "Đã xem xét", resolved: "Đã xử lý" }[s]}
          </button>
        ))}
      </div>

      {items === null && <LoadingSpinner label="Đang tải..." />}
      {!error && items?.length === 0 && <EmptyState icon={<ClipboardList size={28} />} title="Không có phản hồi ở trạng thái này" />}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {items?.map((f) => (
          <div key={f.id} className="panel p-4">
            <div className="flex items-center justify-between mb-2">
              <Link to={`/scan/${f.scan_id}`} state={{ from: "/admin?tab=feedback" }} className="font-mono text-xs text-cyan hover:underline">
                Lượt quét {f.scan_id.slice(0, 8)}
              </Link>
              <span className="text-xs text-ink-dim">{new Date(f.created_at).toLocaleString()}</span>
            </div>
            <div className="text-sm mb-3">
              Loại phản hồi: <span className="font-mono text-ink">{f.feedback_type === "false_positive" ? "Cảnh báo nhầm" : "Bỏ sót mối đe dọa"}</span>
              {f.comment && <p className="text-ink-dim mt-1 break-words [overflow-wrap:anywhere]">{f.comment}</p>}
            </div>
            <textarea
              aria-label="Ghi chú xử lý"
              rows={2}
              maxLength={2000}
              disabled={updating !== null}
              value={notes[f.id] ?? f.resolution_note ?? ""}
              onChange={(e) => setNotes((prev) => ({ ...prev, [f.id]: e.target.value }))}
              placeholder="Ghi chú xử lý hiển thị cho người dùng (không bắt buộc)"
              className="input-field text-sm mb-3 resize-y"
            />
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary !text-xs !px-3 !py-1.5"
                disabled={updating !== null || (notes[f.id]?.trim() ?? f.resolution_note ?? "") === (f.resolution_note ?? "")}
                onClick={() => updateStatus(f.id, f.status)}>{updating === f.id ? "Đang lưu..." : "Lưu ghi chú"}</button>
              {(["new", "reviewed", "resolved"] as FeedbackStatus[]).map((s) => (
                <button
                  key={s}
                  disabled={updating !== null || f.status === s}
                  onClick={() => updateStatus(f.id, s)}
                  className={`text-sm px-3 py-1.5 rounded-lg border capitalize transition-colors ${
                    f.status === s ? "border-cyan text-cyan bg-cyan/10" : "border-edge text-ink-dim hover:border-cyan/40 hover:text-ink"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function AuditTab() {
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [page, setPage] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [hasMore, setHasMore] = useState(true);

  async function loadPage(p: number) {
    const request = ++requestId.current;
    setError(null); setIsLoading(true);
    try {
    const { data } = await adminApi.auditLogs(p, 50);
    if (request !== requestId.current) return;
    setLogs((prev) => (p === 1 ? data : [...prev, ...data]));
    setHasMore(data.length === 50);
    setPage(p);
    } catch (e) { if (request === requestId.current) setError(errorMessage(e)); }
    finally { if (request === requestId.current) setIsLoading(false); }
  }

  useEffect(() => {
    loadPage(1);
  }, []);

  return (
    <div>
      {error && <RequestError message={error} retry={() => loadPage(logs.length ? page + 1 : 1)} />}
      {!error && !isLoading && logs.length === 0 && <EmptyState title="Chưa có sự kiện kiểm toán" />}
      <div className="panel overflow-x-auto">
        {logs.length === 0 && isLoading && (
          <div className="p-5">
            <LoadingSpinner label="Đang tải nhật ký kiểm toán..." />
          </div>
        )}
        {logs.length > 0 && (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-ink-dim border-b border-edge">
              <tr>
                <th className="p-3 font-medium">Thời điểm</th>
                <th className="p-3 font-medium">Tác nhân</th>
                <th className="p-3 font-medium">Hành động</th>
                <th className="p-3 font-medium">Tài nguyên</th>
                <th className="p-3 font-medium">Kết quả</th>
                <th className="p-3 font-medium">IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-edge">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="p-3 font-mono text-xs text-ink-dim whitespace-nowrap">
                    {new Date(l.created_at).toLocaleString()}
                  </td>
                  <td className="p-3 font-mono text-xs">{l.actor_user_id?.slice(0, 8) ?? "system"}</td>
                  <td className="p-3">
                    <span className="pill bg-surface2 text-ink">{l.action}</span>
                  </td>
                  <td className="p-3 text-xs text-ink-dim">
                    {l.resource_type ? `${l.resource_type}${l.resource_id ? " · " + l.resource_id.slice(0, 8) : ""}` : "—"}
                  </td>
                  <td className="p-3 text-xs">
                    <span className={l.outcome === "success" ? "text-safe" : "text-danger"}>{l.outcome === "success" ? "Thành công" : l.outcome === "failure" ? "Thất bại" : l.outcome}</span>
                  </td>
                  <td className="p-3 font-mono text-xs text-ink-dim">{l.client_ip ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {hasMore && logs.length > 0 && (
        <div className="flex justify-center mt-4">
          <button onClick={() => loadPage(page + 1)} disabled={isLoading} className="btn-secondary text-xs">
            {isLoading ? "Đang tải..." : "Tải các mục cũ hơn"}
          </button>
        </div>
      )}
    </div>
  );
}
