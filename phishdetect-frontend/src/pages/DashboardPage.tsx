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
    <div className="p-8 max-w-6xl home-page">
      <section className="dashboard-hero">
        {/* Minh họa chỉ mang tính trình bày; không đại diện kết quả hoặc trạng thái quét thực tế. */}
        <div className="hero-security-art" aria-hidden="true">
          <span className="hero-orbit hero-orbit-one" />
          <span className="hero-orbit hero-orbit-two" />
          <span className="hero-signal hero-signal-one" />
          <span className="hero-signal hero-signal-two" />
          <img src="/images/phishdetect-hero-security-3d.png" alt="" />
        </div>
        <div className="hero-content">
        <div className="hero-tags"><span>Phân tích an toàn trực tuyến</span><span>URL và email</span></div>
        <h1 className="hero-title-gradient">Phát hiện dấu hiệu<br />lừa đảo trực tuyến.</h1>
        <p className="hero-description">Kiểm tra URL và email đáng ngờ. Xem kết quả phân tích cùng những dấu hiệu cần lưu ý trước khi truy cập hoặc phản hồi.</p>
        <form onSubmit={quickScan} className="hero-scan">
          <Search size={22} strokeWidth={1.7} />
          <input aria-label="Quét nhanh URL" value={url} onChange={(e) => { setUrl(e.target.value); setScanResult(null); setScanError(null); }} maxLength={2048} required disabled={scanning} placeholder="Nhập URL cần phân tích..." />
          <button type="submit" disabled={scanning || !url.trim()} className="btn-primary"><Zap size={16} />{scanning ? "Đang phân tích…" : "Phân tích"}</button>
        </form>
        {scanError && <p role="alert" className="scan-error mt-4 mb-0 max-w-[860px]">{scanError}</p>}
        <div className="hero-actions">
          <Link to="/email-scan" className="btn-secondary"><Mail size={18} className="text-violet" />Kiểm tra email<ArrowRight size={15} /></Link>
          <Link to={user ? "/history" : "/register"} className="btn-secondary"><HistoryIcon size={18} className="text-cyan" />{user ? "Xem lịch sử phân tích" : "Lưu kết quả của bạn"}<ArrowRight size={15} /></Link>
        </div>
        </div>
      </section>
      {scanResult && <div ref={resultRef} className="dashboard-result" aria-live="polite"><ScanResultPanel key={scanResult.scan_id} result={scanResult} /></div>}
      <section className="panel home-how-results" aria-labelledby="how-results-heading">
        <div className="panel-heading"><div><span className="eyebrow">QUY TRÌNH PHÂN TÍCH</span><h2 id="how-results-heading">Cách đọc kết quả</h2></div><ShieldCheck size={18} className="text-cyan" /></div>
        <div className="how-results-grid">
          {[{title: "Gửi URL hoặc email", text: "Dán nội dung cần kiểm tra hoặc chọn một ví dụ để bắt đầu."}, {title: "Đọc kết luận và dấu hiệu", text: "Xem mức rủi ro cùng các thông tin giải thích được cung cấp."}, {title: "Tự xác minh trước khi hành động", text: "Không chia sẻ thông tin nhạy cảm chỉ dựa trên một kết quả phân tích."}].map((step, i) => <div key={step.title} className="how-step"><span className="step-number">0{i + 1}</span><div><strong>{step.title}</strong><p>{step.text}</p></div></div>)}
        </div>
      </section>
      <div className="dashboard-features">
        {[{ icon: Cpu, to: "/url-scan", title: "Phân tích URL", text: "Dán địa chỉ trang web để xem các tín hiệu rủi ro trước khi truy cập." }, { icon: Layers, to: "/email-scan", title: "Email và liên kết", text: "Đọc các dấu hiệu từ nội dung thư, người gửi và URL được nhúng." }, { icon: Zap, to: user ? "/history" : "/register", title: "Xem lại kết quả", text: "Lưu lịch sử để đối chiếu kết luận, phương pháp phân tích và phản hồi của bạn." }, { icon: Puzzle, to: "/extension", title: "Tiện ích trình duyệt", text: "Nhận cảnh báo khi bạn chủ động bật quét URL hoặc Gmail trên trình duyệt." }].map(({icon: Icon, to, title, text}) => <Link key={title} to={to} className="panel feature-card feature-link"><div className="feature-symbol"><Icon size={24} strokeWidth={1.7} /></div><h2>{title}<ArrowRight size={17} aria-hidden="true" /></h2><p>{text}</p></Link>)}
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
                      {new Date(item.created_at).toLocaleString("vi-VN")} · {item.scan_type === "email" ? "Email" : "URL"}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <ResultPill label={item.result_label} modelVersion={item.model_version} />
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
      <div className="panel browser-extension-panel"><div className="panel-heading"><h2>Tiện ích trình duyệt</h2><Puzzle size={17} className="text-cyan" /></div>
        <div className="extension-panel-content"><span className="extension-panel-icon"><Puzzle size={29} /></span><div><strong>Cảnh báo trong lúc duyệt web</strong><p>Bật quét chủ động URL hoặc Gmail trong Chrome. Tiện ích chỉ hiển thị cảnh báo, không tự chặn truy cập.</p></div><Link to="/extension" className="btn-secondary">Xem hướng dẫn<ArrowRight size={15} /></Link></div>
      </div>
      </div>
    </div>
  );
}
