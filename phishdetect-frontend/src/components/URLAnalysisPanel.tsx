import { Braces, GitBranch, ScanLine, ArrowDownLeft, ArrowUpRight, Info } from "lucide-react";
import type { ShapFactor, URLAnalysis } from "../types";
import { decisionScore, scoreNearThreshold } from "../score-format";
import "../c3-url.css";
import "../result-evidence.css";

const FEATURE_NAMES: Record<string, string> = {
  len: "Độ dài địa chỉ", host_len: "Độ dài tên miền", path_len: "Độ dài đường dẫn và truy vấn",
  n_dot: "Số dấu chấm trong địa chỉ", n_dash: "Số dấu gạch nối trong địa chỉ", n_at: "Số ký tự @",
  n_q: "Số dấu hỏi", n_eq: "Số dấu bằng", n_pct: "Số dấu phần trăm", n_amp: "Số dấu &",
  digit_ratio: "Tỷ lệ ký tự số", host_entropy: "Độ hỗn loạn ký tự của tên miền",
  path_entropy: "Độ hỗn loạn ký tự của đường dẫn", n_subdomain: "Số tên miền phụ",
  is_ip: "Địa chỉ IP được dùng làm tên máy chủ", has_port: "Cổng được chỉ định", is_https: "Có HTTPS trong địa chỉ",
  risky_tld: "Hậu tố tên miền trong danh sách rủi ro", punycode: "Mã hóa tên miền quốc tế",
  shortener: "Dịch vụ rút gọn URL đã biết", dslash_path: "Đường dẫn có hai dấu gạch chéo",
  nested_enc: "URL được mã hóa lồng nhau", at_in_url: "Ký tự @ trong phần tên máy chủ",
  host_digits: "Chữ số trong tên miền", u_n_urls: "Số URL được trích xuất",
  u_n_unique_domains: "Số tên miền khác nhau", u_anchor_mismatch: "Nội dung liên kết không khớp tên miền",
  u_sender_domain_match: "Tên miền liên kết khớp người gửi", url_char_ngrams: "Mẫu ký tự trong URL",
  url_length: "Độ dài địa chỉ", has_https: "Có HTTPS trong địa chỉ", domain_entropy: "Độ hỗn loạn ký tự của tên miền",
};
const AGGREGATIONS: Record<string, string> = { max: "Cao nhất", mean: "Trung bình", min: "Thấp nhất" };

const URL_NOTE_VI = "Đây là tín hiệu chỉ dựa trên địa chỉ URL từ kênh XGBoost của C3, được huấn luyện bằng nhãn email. Ngưỡng của ứng dụng không phải ngưỡng conformal và điểm số này không phải xác suất phishing đã hiệu chuẩn. Hệ thống không mở trang đích và không kiểm tra tên miền có truy cập được hay không.";
const URL_NOTE_FALLBACK_VI = "Kênh URL này được huấn luyện bằng nhãn email. Ngưỡng độc lập do ứng dụng thiết lập; điểm số không phải xác suất phishing đã hiệu chuẩn hay kết luận của toàn bộ email cascade.";

/** The C3 service sends this note in English; show the Vietnamese equivalent and keep any other text as-is. */
function urlNoteText(note?: string): string {
  if (!note) return URL_NOTE_FALLBACK_VI;
  return note.startsWith("URL-only signal from the C3 XGBoost channel") ? URL_NOTE_VI : note;
}

/** Present the extractor's feature names without changing their meaning. */
export function describeURLFeature(raw: string): { label: string; aggregation?: string } {
  const aggregate = raw.match(/^u_(.+)_(max|mean|min)$/);
  if (aggregate) return { label: FEATURE_NAMES[aggregate[1]] ?? aggregate[1].replace(/_/g, " "), aggregation: AGGREGATIONS[aggregate[2]] };
  const name = raw.startsWith("u_any_") ? raw.slice(6) : raw;
  const fallback = name.replace(/_/g, " ");
  return { label: FEATURE_NAMES[name] ?? fallback.charAt(0).toUpperCase() + fallback.slice(1) };
}

export function URLDecision({ analysis }: { analysis: URLAnalysis }) {
  const score = Math.max(0, Math.min(1, analysis.risk_score));
  const threshold = Math.max(0, Math.min(1, analysis.threshold));
  const flagged = score >= threshold;
  return <section className="url-decision evidence-decision" aria-label="Kết quả phân loại URL">
    <div className="evidence-heading"><span className="evidence-heading-icon"><GitBranch size={17} /></span><h3>URL này được phân loại như thế nào?</h3><span className="evidence-badge">XGBoost</span></div>
    <div className="evidence-url-meter">
      <div className="url-score-labels"><span>Tín hiệu thấp hơn</span><span>Tín hiệu cao hơn</span></div>
      <div className="url-score-track" role="img" aria-label={`Điểm mô hình ${decisionScore(score, threshold)}, ngưỡng quyết định ${decisionScore(threshold, score)}`}>
        <span className="evidence-meter-zone" style={{ width: `${threshold * 100}%` }} />
        <i className="url-threshold-marker" style={{ left: `${threshold * 100}%` }} />
        <i className={`url-score-marker ${flagged ? "is-flagged" : "is-below"}`} style={{ left: `${score * 100}%` }} />
      </div>
      <div className="url-operating-point"><span><i />Ngưỡng quyết định <b title={String(analysis.threshold)}>{decisionScore(analysis.threshold, analysis.risk_score)}</b></span><span>Điểm số <b title={String(analysis.risk_score)}>{decisionScore(analysis.risk_score, analysis.threshold)}</b></span></div>
      {scoreNearThreshold(analysis.risk_score, analysis.threshold) && <p className="evidence-footnote">Điểm số gần ngưỡng. Hiển thị thêm chữ số thập phân để đối chiếu chính xác.</p>}
      <p className={`evidence-meter-caption ${flagged ? "is-flagged" : "is-below"}`}>{flagged ? <ArrowUpRight size={15} /> : <ArrowDownLeft size={15} />}{flagged ? "Bằng hoặc cao hơn ngưỡng quyết định URL" : "Thấp hơn ngưỡng quyết định URL"}</p>
    </div>
    <div className="evidence-scope-line"><ScanLine size={15} /><span>Chỉ phân tích các dấu hiệu trong địa chỉ. Hệ thống không truy cập trang web.</span></div>
    <p className="evidence-partial-note"><Info size={14} /><span>Kênh URL được huấn luyện bằng nhãn email. Điểm chưa được hiệu chuẩn thành xác suất phishing của website; ngưỡng URL không phải ngưỡng conformal của email.</span></p>
    <details className="evidence-disclosure">
      <summary>Cách đọc điểm số này <span>{analysis.calibrated ? "Thông tin mô hình" : "Chưa hiệu chuẩn"}</span></summary>
      <p>{urlNoteText(analysis.note)}</p>
    </details>
  </section>;
}

export function URLFactors({ analysis, factors, baseValue, cached }: { analysis?: URLAnalysis | null; factors: ShapFactor[]; baseValue?: number; cached?: boolean }) {
  const entries = [...factors].sort((a, b) => Math.abs(b.shap_value) - Math.abs(a.shap_value));
  const scale = Math.max(0.001, ...entries.map(f => Math.abs(f.shap_value)));
  const features = Object.entries(analysis?.features ?? {});
  return <section className="url-factors evidence-panel" aria-label="Bằng chứng URL">
    <div className="evidence-heading"><span className="evidence-heading-icon"><Braces size={17} /></span><h3>Các dấu hiệu ảnh hưởng đến điểm URL</h3><span className="evidence-badge">TreeSHAP</span></div>
    <p className="evidence-intro">Các đóng góp lớn nhất do mô hình URL trả về, được sắp xếp theo mức độ ảnh hưởng.</p>
    {cached && <p className="url-cache-note evidence-cache-note"><Info size={14} /><span>Bằng chứng được lưu cùng kết quả trong bộ nhớ đệm. Mô hình không được chạy lại.</span></p>}
    {entries.length > 0 ? <>
      <div className="evidence-direction-key"><span><ArrowDownLeft size={13} />Làm giảm điểm</span><span>Làm tăng điểm<ArrowUpRight size={13} /></span></div>
      <div className="url-factor-list evidence-factor-list">{entries.map((factor, index) => {
        const feature = describeURLFeature(factor.feature);
        const positive = factor.shap_value > 0;
        const direction = positive ? "positive" : factor.shap_value < 0 ? "negative" : "neutral";
        const width = Math.abs(factor.shap_value) / scale * 50;
        return <div className={`url-factor evidence-factor ${direction}`} key={`${factor.feature}-${index}`}>
          <div className="evidence-factor-heading"><span>{feature.label}{feature.aggregation && <small>{feature.aggregation}</small>}</span><b aria-label={`${factor.shap_value < 0 ? "Làm giảm" : positive ? "Làm tăng" : "Không thay đổi"} điểm ${Math.abs(factor.shap_value).toFixed(4)} log-odds`}>{positive ? "+" : ""}{factor.shap_value.toFixed(4)}</b></div>
          <div className="evidence-factor-track" aria-hidden="true"><i style={{ left: positive ? "50%" : `${50 - width}%`, width: `${width}%` }} /></div>
        </div>;
      })}</div>
      <p className="evidence-footnote">Mức ảnh hưởng tương đối theo log-odds của mô hình. Đóng góp này không phải xác suất.</p>
    </> : <p className="evidence-empty">Không có đóng góp đặc trưng URL nào được trả về cho lượt quét này.</p>}
    <details className="evidence-disclosure evidence-method-details">
      <summary>Chi tiết giải thích <span>Đơn vị và tên đặc trưng</span></summary>
      <p>TreeSHAP giải thích kênh URL XGBoost này. Giá trị dương làm tăng đầu ra; giá trị âm làm giảm đầu ra. Độ dài thanh được tính theo đóng góp lớn nhất đang hiển thị. Chỉ các đóng góp nổi bật nhất được trình bày.</p>
      {typeof baseValue === "number" && <p className="url-base-value">Giá trị cơ sở của bộ giải thích <code>{baseValue.toFixed(4)}</code><span>log-odds, trước khi cộng đóng góp của đặc trưng</span></p>}
      {!!entries.length && <dl className="evidence-feature-names">{entries.map((factor, index) => {
        const feature = describeURLFeature(factor.feature);
        return <div key={`${factor.feature}-${index}`}><dt>{feature.label}{feature.aggregation ? ` (${feature.aggregation})` : ""}</dt><dd><code>{factor.feature}</code></dd></div>;
      })}</dl>}
    </details>
    {!!features.length && <details className="url-feature-details evidence-disclosure"><summary>Đặc trưng được trích xuất <span>{features.length} giá trị</span></summary><div className="url-feature-table"><table><thead><tr><th scope="col">Tên đặc trưng</th><th scope="col">Giá trị</th></tr></thead><tbody>{features.map(([name, value]) => <tr key={name}><td>{name}</td><td>{Number.isInteger(value) ? value : value.toFixed(4)}</td></tr>)}</tbody></table></div></details>}
  </section>;
}
