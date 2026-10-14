import { ScanResultPanel } from "../components/ScanResultPanel";
import { errorMessage } from "../api/errors";
import { RequestError } from "../components/RequestError";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Globe, Mail, ArrowRight, ShieldCheck, ChevronRight, History as HistoryIcon, Lock, Search, Zap, Cpu, Layers, Puzzle } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { historyApi, scanApi } from "../api";
import type { ScanHistoryItem, ScanResult } from "../types";
import { ResultPill, LoadingSpinner, EmptyState } from "../components/ui";

export function DashboardPage() {
  const { user } = useAuth();
  const resultRef = useRef<HTMLDivElement>(null);
  const [url, setUrl] = useState("");
  const [scanResult, setScanResult] = useState<ScanResult | null>(null);
  useEffect(() => {
    if (scanResult) resultRef.current?.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
  }, [scanResult?.scan_id]);
  const [scanning, setScanning] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);
  async function quickScan(event: FormEvent) {
    event.preventDefault();
    if (scanning || !url.trim()) return;
    setScanning(true); setScanError(null); setScanResult(null);
    try { const { data } = await scanApi.checkUrl(url.trim()); setScanResult(data); setRetry((n) => n + 1); }
    catch (error) { setScanError(errorMessage(error, "Không thể quét URL này.")); }
    finally { setScanning(false); }
  }
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [recent, setRecent] = useState<ScanHistoryItem[] | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true;
    setError(null); setRecent(null);
    historyApi
      .list({ page: 1, page_size: 5 })
      .then(({ data }) => { if (active) setRecent(data.items); })
      .catch((e) => { if (active) { setError(errorMessage(e)); setRecent([]); } });
    return () => { active = false; };
  }, [user, retry]);

  return (
    <div className="p-8 max-w-6xl">
      <section className="dashboard-hero">
        {/* Radar chỉ để trang trí (aria-hidden), tự ẩn trên màn hình nhỏ — xem .hero-radar trong index.css */}
        <div className="hero-radar" aria-hidden="true">
          <div className="radar-ring r1" /><div className="radar-ring r2" /><div className="radar-ring r3" />
          <div className="radar-sweep" />
          <span className="radar-blip b1" /><span className="radar-blip b2" /><span className="radar-blip b3" />
          <div className="radar-core"><ShieldCheck size={34} strokeWidth={1.8} /></div>
        </div>
        <div className="hero-content">
        <div className="hero-tags"><span>Đồ án tốt nghiệp • PhishDetect AI</span><span>Phân tích URL và email</span></div>
        <h1>Nhận diện lừa đảo<br /><span className="text-gradient">với kết quả dễ hiểu hơn.</span></h1>
        <p className="hero-description">Kiểm tra URL và email đáng ngờ trong cùng một không gian. Xem phần giải thích của mô hình URL và các dấu hiệu trong thư trước khi quyết định có nên tin tưởng.</p>
        <form onSubmit={quickScan} className="hero-scan">
          <Search size={22} strokeWidth={1.7} />
          <input aria-label="Quét nhanh URL" value={url} onChange={(e) => { setUrl(e.target.value); setScanResult(null); setScanError(null); }} maxLength={2048} required disabled={scanning} placeholder="Nhập URL đáng ngờ (ví dụ: https://example.com/verify-account)" />
          <button type="submit" disabled={scanning || !url.trim()} className="btn-primary"><Zap size={16} />{scanning ? "Đang phân tích…" : "Phân tích"}</button>
        </form>
        {scanError && <p role="alert" className="scan-error mt-4 mb-0 max-w-[860px]">{scanError}</p>}
        <div className="hero-actions">
          <Link to="/url-scan" className="btn-secondary"><Globe size={18} className="text-cyan" />Công cụ quét URL<ArrowRight size={15} /></Link>
          <Link to="/email-scan" className="btn-secondary"><Mail size={18} className="text-violet" />Công cụ quét email<ArrowRight size={15} /></Link>
          <Link to="/extension" className="btn-secondary"><Puzzle size={18} className="text-safe" />Tiện ích trình duyệt<ArrowRight size={15} /></Link>
        </div>
        </div>
      </section>
      {scanResult && <div ref={resultRef} className="dashboard-result" aria-live="polite"><ScanResultPanel key={scanResult.scan_id} result={scanResult} /></div>}
      <div className="dashboard-features">
        {[{ icon: Cpu, title: "Hiểu kết luận", text: "Xem các dấu hiệu làm căn cứ cho kết quả. Mỗi kết quả cho biết công cụ và phương pháp giải thích được sử dụng." }, { icon: Zap, title: "Tái sử dụng kết quả URL", text: "Các lần kiểm tra URL lặp lại có thể dùng kết quả đã lưu trong bộ nhớ đệm để tránh xử lý không cần thiết." }, { icon: Layers, title: "Phân tích email và liên kết", text: "Kiểm tra nội dung thư, dấu hiệu khẩn cấp và URL được nhúng trong email." }, { icon: ShieldCheck, title: "Phân tích URL bằng XGBoost", text: "Xem điểm số mô hình, đặc trưng URL được trích xuất và các đóng góp TreeSHAP." }].map(({icon: Icon, title, text}) => <div key={title} className="panel feature-card"><div className="feature-symbol"><Icon size={24} strokeWidth={1.7} /></div><h2>{title}</h2><p>{text}</p></div>)}
      </div>
      <div className="overview-lower">
      {user ? (
        <div className="panel overflow-hidden">
          <div className="panel-heading">
            <h2>Lượt quét gần đây</h2>
            <Link to="/history" className="text-sm font-semibold text-cyan hover:underline flex items-center gap-1">
              Xem toàn bộ lịch sử <ArrowRight size={14} />
            </Link>
          </div>
          {error && <div className="p-4 pb-0"><RequestError message={error} retry={() => setRetry((n) => n + 1)} /></div>}
          <div className="divide-y divide-edge">
            {recent === null && (
              <div className="p-4">
                <LoadingSpinner label="Đang tải..." />
              </div>
            )}
            {!error && recent?.length === 0 && (
              <EmptyState icon={<HistoryIcon size={26} />} title="Chưa có lượt quét nào" hint="Hãy thử công cụ quét phía trên để nhận kết quả đầu tiên." />
            )}
            {recent?.map((item) => (
              <Link key={item.id} to={`/scan/${item.id}`} className="px-6 py-4 flex items-center justify-between gap-4 hover:bg-surface2/60 transition-colors group">
                <div className="flex items-center gap-3.5 min-w-0">
                  <span className="w-9 h-9 shrink-0 rounded-xl grid place-items-center bg-surface2 border border-edge text-cyan">
                    {item.scan_type === "email" ? <Mail size={16} /> : <Globe size={16} />}
                  </span>
                  <div className="min-w-0">
                    <div className="text-sm font-mono text-ink truncate">{item.input_preview}</div>
                    <div className="text-xs text-ink-dim mt-1">
                      {new Date(item.created_at).toLocaleString("vi-VN")} · {item.model_version?.startsWith("mock-") ? "quy tắc demo" : ({ ml: "Mô hình", cache: "Bộ nhớ đệm", threat_feed: "Nguồn dữ liệu cũ" } as Record<string, string>)[item.detection_method] ?? item.detection_method}{item.model_version && !item.model_version.startsWith("mock-") ? ` · ${item.model_version}` : ""}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <ResultPill label={item.result_label} />
                  <ChevronRight size={15} className="text-ink-dim/50 group-hover:text-cyan transition-colors" />
                </div>
              </Link>
            ))}
          </div>
        </div>
      ) : (
        <div className="panel overflow-hidden">
          <div className="panel-heading"><h2>Lưu kết quả của bạn tại một nơi</h2><HistoryIcon size={17} className="text-ink-dim" /></div>
          <div>
            <EmptyState
              icon={<Lock size={26} />}
              title="Lịch sử quét cá nhân"
              hint="Tạo tài khoản trước khi quét để lưu kết quả, xem phần giải thích và gửi phản hồi."
            />
            <div className="flex justify-center pb-6 -mt-2">
              <Link to="/register" className="btn-primary">
                Tạo tài khoản miễn phí
              </Link>
            </div>
          </div>
        </div>
      )}
      <div className="panel overflow-hidden"><div className="panel-heading"><h2>Từ dữ liệu đầu vào đến thông tin hữu ích</h2><ShieldCheck size={17} className="text-cyan" /></div>
        {[{title: "Gửi liên kết hoặc email", text: "Dán nội dung hoặc chọn một ví dụ để bắt đầu."}, {title: "Xem các dấu hiệu", text: "Đọc kết luận cùng phần giải thích."}, {title: "Gửi phản hồi", text: "Lưu lượt quét và báo cáo nếu bạn cho rằng kết luận chưa chính xác."}].map((step, i) => <div key={step.title} className="how-step"><span className="step-number">0{i + 1}</span><div><strong>{step.title}</strong><p>{step.text}</p></div></div>)}
      </div>
      </div>
    </div>
  );
}
