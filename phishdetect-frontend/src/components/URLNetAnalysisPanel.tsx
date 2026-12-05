import { ArrowDownLeft, ArrowUpRight, Info, ScanLine } from "lucide-react";
import type { URLNetAnalysis } from "../types";
import "../c3-url.css";
import "../result-evidence.css";

function fixed(value: number) {
  return Number.isFinite(value) ? value.toFixed(6) : "—";
}

export function URLNetDecision({ analysis, cached = false }: { analysis: URLNetAnalysis; cached?: boolean }) {
  const truncated = Object.values(analysis.limits).some(Boolean);
  return <section className="url-decision evidence-decision" aria-label="Kết quả URLNet">
    <div className="evidence-heading"><span className="evidence-heading-icon"><ScanLine size={17} /></span><h3>URLNet đưa ra quyết định như thế nào?</h3><span className="evidence-badge">{analysis.model}</span></div>
    <div className="url-operating-point">
      <span>Raw logit margin <b title={String(analysis.raw_margin)}>{fixed(analysis.raw_margin)}</b></span>
      <span>Ngưỡng đã cung cấp <b title={String(analysis.decision_threshold)}>{fixed(analysis.decision_threshold)}</b></span>
    </div>
    <p className={`evidence-meter-caption ${analysis.flagged ? "is-flagged" : "is-below"}`}>
      {analysis.flagged ? <ArrowUpRight size={15} /> : <ArrowDownLeft size={15} />}
      {analysis.flagged ? "Margin lớn hơn ngưỡng: URLNet gắn cờ phishing." : "Margin không lớn hơn ngưỡng: URLNet chưa gắn cờ phishing."}
    </p>
    {cached && <p className="url-cache-note evidence-cache-note"><Info size={14} /><span>Kết quả được lấy từ cache tương ứng đúng model và fingerprint; URLNet không chạy lại.</span></p>}
    {truncated && <p className="evidence-footnote">URL vượt giới hạn đầu vào đã học của mô hình và một phần chuỗi đã bị cắt theo cấu hình URLNet.</p>}
    <div className="evidence-scope-line"><ScanLine size={15} /><span>Chỉ phân tích chuỗi URL; hệ thống không mở trang đích hoặc theo chuyển hướng.</span></div>
    <p className="evidence-partial-note"><Info size={14} /><span>Điểm sigmoid {analysis.risk_score.toFixed(4)} chỉ để hiển thị thang điểm của raw logit, không phải xác suất phishing đã hiệu chuẩn. “Chưa gắn cờ” không phải chứng nhận an toàn.</span></p>
    <details className="evidence-disclosure"><summary>Giới hạn mô hình <span>URLNet Portable</span></summary><p>{analysis.note}</p><p>Model {analysis.model} · scheme đầu vào: <code>{analysis.scheme}</code> · không có TreeSHAP hoặc Cascade cho URLNet.</p></details>
  </section>;
}
