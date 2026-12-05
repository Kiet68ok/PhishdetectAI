import { errorMessage } from "../api/errors";
import { useEffect, useState, type FormEvent } from "react";
import { Globe, Search, Cpu, RefreshCw } from "lucide-react";
import { scanApi } from "../api";
import type { ScanResult, URLEngine } from "../types";
import { ScanWorkspace } from "../components/ScanWorkspace";
import { PageHeader } from "../components/ui";

const PRESETS = [
  { tag: "Đăng nhập SSO chính thức", url: "https://login.microsoftonline.com/common/oauth2" },
  { tag: "Tên miền bất thường", url: "http://xj29a-secure-verify.kq7z.tk/login" },
  { tag: "Địa chỉ IP làm máy chủ", url: "http://185.220.101.5/secure-login/verify-account" },
  { tag: "Tên miền giả mạo gần giống", url: "http://paypa1-verify.security-notice-update.com/signin" },
];

export function UrlScanPage() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState<ScanResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [engine, setEngine] = useState<URLEngine | null>(null);
  const [checking, setChecking] = useState(true);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setChecking(true);
    scanApi.urlEngine().then(({ data }) => { if (active) setEngine(data); })
      .catch(() => { if (active) setEngine({ provider: "c3_url", status: "unavailable", default_model: "c3-url", message: "Không thể kiểm tra kết nối mô hình. Hãy thử làm mới kết nối." }); })
      .finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, [attempt]);
  const connected = engine?.status === "ready";
  const isURLNet = engine?.provider === "urlnet";
  const engineTitle = checking ? "Dịch vụ phân tích URL" : isURLNet ? "URLNet" : "Kênh URL C3";
  const engineLabel = connected
    ? isURLNet ? "Phân tích URL · URLNet chuỗi ký tự đã huấn luyện" : "Phân tích URL · Kênh XGBoost đã huấn luyện"
    : "Phân tích URL · Kiểm tra kết nối mô hình";

  async function runScan(target: string) {
    if (isLoading) return;
    if (!target.trim()) { setError("Nhập URL cần kiểm tra."); return; }
    setIsLoading(true);
    setError(null);
    setResult(null);
    try {
      const { data } = await scanApi.checkUrl(target.trim());
      setResult(data);
    } catch (err: any) {
      setError(errorMessage(err, "Không thể quét URL."));
    } finally {
      setIsLoading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    runScan(url);
  }

  return (
    <div className="p-8 max-w-6xl">
      <PageHeader
        icon={<Globe size={18} className="text-cyan" />}
        title="Kiểm tra URL"
        subtitle="Nhập địa chỉ trang web để phân tích các dấu hiệu rủi ro. Nếu chỉ nhập tên miền, hệ thống sẽ thêm HTTPS."
      />

      <div className="url-engine-card">
        <div className="engine-emblem"><Cpu size={25} /></div>
        <div className="engine-description"><span className="eyebrow">PHÂN TÍCH URL</span><h2>{engineTitle}<span className={`engine-state ${connected ? "connected" : ""}`}>{checking ? "Đang kiểm tra kết nối" : connected ? "Đã kết nối" : "Chưa kết nối"}</span></h2><p>{checking ? "Đang kiểm tra dịch vụ phân tích URL..." : engine?.message || "Mỗi kết quả cho biết phương pháp tạo ra kết luận."}</p>{!checking && !connected && <p>Dịch vụ mô hình URL hiện không khả dụng. Hãy kiểm tra kết nối dịch vụ đã cấu hình.</p>}</div>
        <button type="button" className="btn-secondary" disabled={checking || isLoading} onClick={() => setAttempt(n => n + 1)} aria-label="Làm mới kết nối mô hình URL"><RefreshCw size={15} />Làm mới kết nối</button>
      </div>

      <ScanWorkspace result={result} loading={isLoading} error={error} engineLabel={engineLabel}>
      <form onSubmit={handleSubmit} className="flex gap-2 mb-4">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-ink-dim" />
          <input
            aria-label="URL cần kiểm tra" maxLength={2048} disabled={isLoading} value={url}
            onChange={(e) => { setUrl(e.target.value); setResult(null); setError(null); }}
            placeholder="https://example-domain.com/secure/login.php"
            className="input-field pl-10"
          />
        </div>
        <button type="submit" disabled={isLoading} className="btn-primary whitespace-nowrap">
          {isLoading ? "Đang phân tích..." : "Phân tích URL"}
        </button>
      </form>

      <div className="mb-8">
        <p className="text-xs text-ink-dim mb-2.5">Chọn một ví dụ rồi nhấn “Phân tích URL”. Các ví dụ chỉ nhằm minh họa; nhãn của chúng không phải kết quả dự đoán.</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {PRESETS.map((p) => (
            <button
              key={p.tag}
              disabled={isLoading}
              onClick={() => {
                setUrl(p.url);
                setResult(null);
                setError(null);
              }}
              className="preset-card"
            >
              <div className="text-[11px] font-mono text-cyan mb-1">{p.tag}</div>
              <div className="text-xs text-ink-dim truncate">{p.url}</div>
            </button>
          ))}
        </div>
      </div>

      </ScanWorkspace>
    </div>
  );
}
