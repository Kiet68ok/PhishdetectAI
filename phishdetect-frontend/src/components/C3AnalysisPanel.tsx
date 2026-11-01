import { Layers, ShieldCheck, Link2, MailCheck, ArrowDownLeft, ArrowUpRight, Check, Minus, Info } from "lucide-react";
import type { C3Analysis, C3Explanation } from "../types";
import { describeURLFeature } from "./URLAnalysisPanel";
import "../result-evidence.css";

export function C3Decision({ analysis: a }: { analysis: C3Analysis }) {
  const stageTwoRan = a.p_stage2 !== null;
  return <section className="c3-decision evidence-decision" aria-label="Kết luận của mô hình email">
    <div className="evidence-heading"><span className="evidence-heading-icon"><Layers size={17} /></span><h3>Chi tiết kết luận</h3><span className="evidence-badge">Cascade hai tầng</span></div>
    <div className="evidence-stages">
      <div className="evidence-stage"><div className="evidence-stage-heading"><span>01</span><h4>Phân tích nhanh</h4><span className="evidence-stage-state"><Check size={12} />Hoàn tất</span></div><strong>{a.p_stage1.toFixed(4)}</strong><p>Tín hiệu văn bản, URL và header email</p></div>
      <div className={`evidence-stage ${stageTwoRan ? "" : "stage-skipped"}`}><div className="evidence-stage-heading"><span>02</span><h4>Phân tích chuyên sâu</h4><span className="evidence-stage-state">{stageTwoRan ? <><Check size={12} />Hoàn tất</> : <><Minus size={12} />Không cần thiết</>}</span></div><strong>{a.p_stage2 === null ? "Đã bỏ qua" : a.p_stage2.toFixed(4)}</strong><p>{a.p_stage2 === null ? "Dừng sớm sau tầng một" : a.meta.model === "c3-ft" ? "DistilBERT đã tinh chỉnh" : "Bộ mã hóa DistilBERT cố định"}</p></div>
    </div>
    <div className="evidence-flags" aria-label="Cờ quyết định đã hiệu chuẩn">
      <div className={a.flag_alpha_1pct ? "flag-active" : ""}><ShieldCheck size={15} /><span>Cờ chính <small>α = 1%</small></span><b>{a.flag_alpha_1pct ? "Đã gắn cờ" : "Không gắn cờ"}</b></div>
      <div className={a["flag_alpha_0.1pct"] ? "flag-active" : ""}><ShieldCheck size={15} /><span>Cờ nghiêm ngặt <small>α = 0.1%</small></span><b>{a["flag_alpha_0.1pct"] ? "Đã gắn cờ" : "Không gắn cờ"}</b></div>
    </div>
    <div className="evidence-input-signals"><span><Link2 size={14} />{a.n_urls} liên kết được nhúng</span><span><MailCheck size={14} />{a.has_header ? "Có header email gốc" : "Chưa cung cấp header email gốc"}</span></div>
    {!a.has_header && <p className="evidence-partial-note"><Info size={14} /><span>Thiếu header/MIME gốc; kết quả có thể khác email đầy đủ. Ưu tiên tải tệp .eml. Không thể suy ra độ tin cậy của riêng email này từ điểm số.</span></p>}
    <p className="evidence-footnote">Điểm số là đầu ra của mô hình, không phải xác suất phishing được đo lường.</p>
    <details className="evidence-disclosure">
      <summary>Chi tiết quyết định và hiệu chuẩn <span>Cách hoạt động của các cờ</span></summary>
      <p>α là mục tiêu vận hành về tỷ lệ dương tính giả theo các giả định hiệu chuẩn, không phải xác suất email này có hại. Nhãn độc hại có thể bao gồm thư rác. Email không bị tự động đưa vào vùng cách ly.</p>
      <dl className="evidence-technical-values"><div><dt>Quyết định do C3 báo cáo</dt><dd>{a.decided_by}</dd></div><div><dt>Điểm cascade được trả về</dt><dd><code>{a.score.toFixed(4)}</code></dd></div></dl>
      {stageTwoRan && <p>Điểm phân tích chuyên sâu cũng có thể được dùng cho cờ nghiêm ngặt sau khi thoát sớm. Điểm cascade và điểm của cả hai tầng được hiển thị đúng như mô hình trả về.</p>}
    </details>
  </section>;
}

const CHANNELS: Record<string, string> = { URL: "Tín hiệu URL", Header: "Header email gốc", Text: "Văn bản email", BodyStructure: "Cấu trúc nội dung" };
export function C3Factors({ explanation: e }: { explanation: C3Explanation }) {
  const entries = Object.entries(e.channels).sort(([, a], [, b]) => Math.abs(b) - Math.abs(a));
  const scale = Math.max(0.001, ...entries.map(([, value]) => Math.abs(value)));
  return <section className="c3-factors evidence-panel" aria-label="Bằng chứng email">
    <div className="evidence-heading"><span className="evidence-heading-icon"><Layers size={17} /></span><h3>Những yếu tố ảnh hưởng đến kết quả</h3><span className="evidence-badge">Tầng một</span></div>
    <p className="evidence-intro">Mức đóng góp của từng kênh tín hiệu trong giai đoạn phân tích đầu tiên.</p>
    {!!entries.length ? <>
      <div className="evidence-direction-key"><span><ArrowDownLeft size={13} />Làm giảm tín hiệu</span><span>Làm tăng tín hiệu<ArrowUpRight size={13} /></span></div>
      <div className="evidence-factor-list">{entries.map(([name, value]) => {
        const width = Math.abs(value) / scale * 50;
        return <div className={`c3-factor evidence-factor ${value > 0 ? "positive" : value < 0 ? "negative" : "neutral"}`} key={name}>
          <div className="evidence-factor-heading"><span>{CHANNELS[name] ?? name}</span><b aria-label={`${value < 0 ? "Làm giảm" : value > 0 ? "Làm tăng" : "Không thay đổi"} tín hiệu tầng một ${Math.abs(value).toFixed(3)} log-odds`}>{value > 0 ? "+" : ""}{value.toFixed(3)}</b></div>
          <div className="evidence-factor-track" aria-hidden="true"><i style={{ left: value >= 0 ? "50%" : `${50 - width}%`, width: `${width}%` }} /></div>
        </div>;
      })}</div>
    </> : <p className="evidence-empty">Không có đóng góp theo kênh nào được trả về cho lượt quét này.</p>}
    <p className="evidence-partial-note"><Info size={14} /><span>Các tín hiệu này giải thích tầng một, không giải thích tầng transformer.</span></p>
    {!!e.text_terms.length && <div className="evidence-term-section"><div className="evidence-subheading"><h4>Tín hiệu văn bản</h4><span>Tầng một</span></div><div className="evidence-terms">{e.text_terms.map((t, i) => <span key={i} className={t.weight >= 0 ? "positive" : "negative"}>{t.term} <b>{t.weight > 0 ? "+" : ""}{t.weight.toFixed(2)}</b></span>)}</div></div>}
    {!!e.url_factors.length && <details className="evidence-disclosure"><summary>Đóng góp từ URL <span>TreeSHAP · {e.url_factors.length} tín hiệu</span></summary><p>Đóng góp log-odds từ mô hình URL được tách riêng, không gộp với các kênh tín hiệu tầng một ở trên.</p><div className="evidence-url-contributions">{[...e.url_factors].sort((a, b) => Math.abs(b.contrib) - Math.abs(a.contrib)).map((t, i) => {
      const feature = describeURLFeature(t.feature);
      return <div key={i}><span>{feature.label}{feature.aggregation && <small>{feature.aggregation}</small>}<code>{t.feature}</code></span><b className={t.contrib >= 0 ? "positive" : "negative"}>{t.contrib > 0 ? "+" : ""}{t.contrib.toFixed(3)}</b></div>;
    })}</div></details>}
    {!!e.urls.length && <details className="evidence-disclosure"><summary>Liên kết được trích xuất <span>{e.urls.length} liên kết</span></summary><p>Địa chỉ được trích xuất từ email. Các liên kết chỉ hiển thị dưới dạng văn bản, không được mở.</p><ol className="evidence-link-list">{e.urls.map((url, i) => <li key={i}><span>{String(i + 1).padStart(2, "0")}</span><code>{url}</code></li>)}</ol></details>}
    <details className="evidence-disclosure"><summary>Về phần giải thích này <span>Phạm vi và đơn vị</span></summary><p>Giá trị kênh là đóng góp vào log-odds tầng một. Từ khóa văn bản thể hiện trọng số của mô hình văn bản tầng đầu. Chúng dùng thang đo khác nhau và không nên cộng trực tiếp với nhau. Độ dài thanh được tính theo kênh có đóng góp lớn nhất đang hiển thị; không giá trị nào là xác suất phishing.</p></details>
  </section>;
}
