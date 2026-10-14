import { useEffect, useRef, type ReactNode } from "react";
import { ScanLine, ShieldCheck, ArrowDown } from "lucide-react";
import type { ScanResult } from "../types";
import { ScanResultPanel } from "./ScanResultPanel";
import { LoadingSpinner } from "./ui";

export function ScanWorkspace({ children, result, loading, error, engineLabel = "Phân tích URL · Phương pháp được hiển thị cùng kết quả" }: {
  children: ReactNode; result: ScanResult | null; loading: boolean; error: string | null; engineLabel?: string;
}) {
  const outputRef = useRef<HTMLElement>(null);
  const inputRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (result) {
      outputRef.current?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "start" });
    }
  }, [result?.scan_id]);
  function rescan() {
    inputRef.current?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "start" });
    inputRef.current?.querySelector<HTMLInputElement | HTMLTextAreaElement>("input:not([type=file]),textarea")?.focus({ preventScroll: true });
  }
  return <div className={`scan-workspace ${result ? "has-result" : ""}`}>
    <section ref={inputRef} className="panel scan-input">
      <div className="section-heading"><span className="step-number">01</span><div><h2>Gửi để phân tích</h2><p>Nhập nội dung hoặc bắt đầu với một ví dụ.</p></div></div>
      {children}
      {error && <div role="alert" className="scan-error">{error}</div>}
      <div className="scan-footnote"><ShieldCheck size={15} />Chỉ phân tích nội dung. Hệ thống không mở hoặc chặn các liên kết được gửi.</div>
    </section>
    <section ref={outputRef} className="scan-output" aria-label="Kết quả quét" aria-live="polite" aria-busy={loading}>
      {result ? <ScanResultPanel key={result.scan_id} result={result} onRescan={rescan} /> : <div className="panel result-placeholder">
        <div className={`placeholder-symbol ${loading ? "busy" : ""}`}><ScanLine size={36} strokeWidth={1.4} /></div>
        <span className="eyebrow">KẾT QUẢ PHÂN TÍCH</span>
        <h2>{loading ? "Đang kiểm tra các dấu hiệu…" : "Bắt đầu để xem kết quả rõ ràng hơn"}</h2>
        <p>{loading ? "Kết quả sẽ hiển thị tại đây ngay khi quá trình quét hoàn tất." : "Thực hiện quét để xem kết luận, dấu hiệu rủi ro và phần giải thích tại cùng một nơi."}</p>
        {loading ? <LoadingSpinner label="Đang phân tích nội dung..." /> : <div className="placeholder-steps"><span>Kết luận</span><ArrowDown size={12} /><span>Giải thích</span><ArrowDown size={12} /><span>Phản hồi</span></div>}
        <div className="placeholder-note">{engineLabel}</div>
      </div>}
    </section>
  </div>;
}
