import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { errorMessage } from "../api/errors";
import { scanApi } from "../api";
import type { GuestScanView } from "../types";
import { LoadingSpinner, PageHeader } from "../components/ui";
import { decisionScore } from "../score-format";
import { AlertTriangle, ShieldAlert, ShieldCheck } from "lucide-react";

export function SharedScanPage() {
  const location = useLocation();
  const [result, setResult] = useState<GuestScanView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Read the router snapshot: removing the fragment below must not erase the
    // token when React replays this effect in development StrictMode.
    const token = location.hash.slice(1);
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${window.location.search}`);
    setResult(null);
    setError(null);
    if (!token) {
      setError("Liên kết chia sẻ không hợp lệ hoặc đã hết hạn.");
      return;
    }
    let active = true;
    scanApi.getSharedScan(token)
      .then(({ data }) => { if (active) setResult(data); })
      .catch((err) => { if (active) setError(errorMessage(err, "Không thể tải kết quả chia sẻ.")); });
    return () => { active = false; };
  }, [location.key, location.hash]);

  return (
    <div className="p-8 max-w-6xl">
      <PageHeader
        icon={<ShieldCheck size={18} className="text-cyan" />}
        title="Kết quả quét được chia sẻ"
        subtitle="Liên kết chỉ có hiệu lực trong thời gian ngắn. Nội dung email và URL đầy đủ không được hiển thị."
      />
      {!result && !error && <div className="panel p-8"><LoadingSpinner label="Đang tải kết quả..." /></div>}
      {error && <div className="panel p-8 text-center"><p role="alert" className="text-sm text-danger">{error}</p></div>}
      {result && <SharedResult result={result} />}
      <Link to="/" className="btn-secondary inline-flex mt-5">Về PhishDetect</Link>
    </div>
  );
}

function SharedResult({ result }: { result: GuestScanView }) {
  const safe = result.result_label === "safe";
  const urlnet = result.analysis?.provider === "urlnet" ? result.analysis : null;
  const urlnetFlagged = urlnet?.flagged === true;
  const rawMargin = typeof urlnet?.raw_margin === "number" ? urlnet.raw_margin : null;
  const decisionThreshold = typeof urlnet?.decision_threshold === "number" ? urlnet.decision_threshold : null;
  const Icon = safe ? ShieldCheck : result.result_label === "suspicious" ? AlertTriangle : ShieldAlert;
  const title = urlnet
    ? urlnetFlagged ? "URLNet đã gắn cờ phishing" : "URLNet chưa gắn cờ phishing"
    : safe ? "Không phát hiện mối đe dọa" : result.result_label === "suspicious" ? "Cần thận trọng" : "Phát hiện dấu hiệu nguy hiểm";
  const threshold = result.analysis?.provider === "c3_url" && typeof result.analysis.threshold === "number"
    ? result.analysis.threshold : null;
  return (
    <section className="panel p-6 space-y-4" aria-label="Kết quả quét chia sẻ">
      <div className="flex items-center gap-3">
        <Icon size={24} className={safe ? "text-safe" : "text-danger"} />
        <div><h2 className="text-xl font-bold">{title}</h2><p className="text-sm text-ink-dim">{result.scan_type === "url" ? "Quét URL" : "Quét email"} · {result.result_label}</p></div>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm [&>dd]:min-w-0 [&>dd]:[overflow-wrap:anywhere]">
        <dt className="text-ink-dim">{urlnet ? "Điểm sigmoid hiển thị" : "Điểm mô hình"}</dt><dd title={String(result.confidence_score)}>{threshold === null ? result.confidence_score.toFixed(4) : decisionScore(result.confidence_score, threshold)}</dd>
        {threshold !== null && <><dt className="text-ink-dim">Ngưỡng quyết định URL</dt><dd title={String(threshold)}>{decisionScore(threshold, result.confidence_score)}</dd></>}
        {rawMargin !== null && <><dt className="text-ink-dim">Raw logit margin</dt><dd title={String(rawMargin)}>{rawMargin.toFixed(6)}</dd></>}
        {decisionThreshold !== null && <><dt className="text-ink-dim">Ngưỡng URLNet gốc</dt><dd title={String(decisionThreshold)}>{decisionThreshold.toFixed(6)}</dd></>}
        <dt className="text-ink-dim">Mức rủi ro</dt><dd>{result.risk_level}</dd>
        <dt className="text-ink-dim">Phương pháp</dt><dd>{result.detection_method}</dd>
        <dt className="text-ink-dim">Model</dt><dd>{result.model_version ?? "—"}</dd>
        <dt className="text-ink-dim">Thời gian xử lý</dt><dd>{result.processing_time_ms} ms</dd>
        <dt className="text-ink-dim">Thời điểm</dt><dd>{new Date(result.created_at).toLocaleString("vi-VN")}</dd>
      </dl>
      {urlnet && <p className="text-xs text-ink-dim">URLNet chỉ phân tích chuỗi URL và không mở trang đích. Điểm sigmoid chỉ để hiển thị raw logit, không phải xác suất phishing đã hiệu chuẩn; trạng thái “chưa gắn cờ” không xác nhận URL an toàn.</p>}
      <p className="text-xs text-ink-dim">Bản chia sẻ không chứa URL đầy đủ, nội dung email, địa chỉ người gửi hoặc giải thích có thể trích dẫn dữ liệu đã quét.</p>
    </section>
  );
}
