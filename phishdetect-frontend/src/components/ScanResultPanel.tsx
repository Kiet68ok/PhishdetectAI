import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import axios from "axios";
import { Link, useLocation } from "react-router-dom";
import { AlertTriangle, ArrowUpRight, Check, CheckCircle2, Clock3, Cpu, FileText, Fingerprint, Globe2, Layers3, LockKeyhole, MessageSquareText, Printer, RotateCcw, ShieldAlert, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { scanApi, feedbackApi } from "../api";
import type { ScanResult, ShapExplanation } from "../types";
import { ResultPill, RiskBadge, LoadingSpinner } from "./ui";
import { errorMessage } from "../api/errors";
import { scoreNearThreshold } from "../score-format";
import { C3Decision, C3Factors } from "./C3AnalysisPanel";
import { URLDecision, URLFactors } from "./URLAnalysisPanel";
import { URLNetDecision } from "./URLNetAnalysisPanel";
import "../scan-report.css";

const METHODS: Record<string, string> = { threat_feed: "Bản ghi quét cũ", cache: "Dùng kết quả từ bộ nhớ đệm", ml: "Mô hình phân loại" };
type Tab = "overview" | "evidence" | "content";
const TABS = [{ id: "overview", label: "Tổng quan", icon: Layers3 }, { id: "evidence", label: "Bằng chứng", icon: Fingerprint }, { id: "content", label: "Nội dung đã gửi", icon: FileText }] as const;
const HEADLINES = { phishing: "Phát hiện dấu hiệu lừa đảo", malicious: "Email này cần được chú ý", suspicious: "Hãy thận trọng", safe: "Không phát hiện mối đe dọa" };

export function ScanResultPanel({ result, onRescan }: { result: ScanResult; onRescan?: () => void }) {
  const { user } = useAuth();
  const location = useLocation();
  const panelId = useId();
  const reportRef = useRef<HTMLElement>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [explanation, setExplanation] = useState<ShapExplanation | null>(null);
  const [explanationError, setExplanationError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [feedbackSent, setFeedbackSent] = useState(result.has_feedback ?? false);
  const [feedbackError, setFeedbackError] = useState<string | null>(null);
  const [feedbackBusy, setFeedbackBusy] = useState(false);
  const [feedbackComment, setFeedbackComment] = useState("");
  const isDemo = result.model_version?.startsWith("mock-") ?? false;
  const isC3 = result.model_version?.startsWith("c3:") ?? false;
  const isURLModel = result.model_version?.startsWith("c3-url:") ?? false;
  const isURLNet = result.model_version?.startsWith("urlnet:") ?? false;
  const isLegacyRecord = result.detection_method === "threat_feed";
  const emailAnalysis = result.analysis?.provider === "c3" ? result.analysis : null;
  const urlAnalysis = result.analysis?.provider === "c3_url" ? result.analysis : null;
  const urlnetAnalysis = result.analysis?.provider === "urlnet" ? result.analysis : null;
  const inlineURLFactors = urlAnalysis?.top_factors ?? [];
  const inlineEvidenceReady = isURLModel && inlineURLFactors.length > 0;
  const savedURLAnalysis = explanation?.explanation_data?.analysis?.provider === "c3_url" ? explanation.explanation_data.analysis : urlAnalysis;
  const savedURLNetAnalysis = explanation?.explanation_data?.analysis?.provider === "urlnet" ? explanation.explanation_data.analysis : urlnetAnalysis;
  const scannedContent = result.input_data || urlAnalysis?.url || urlnetAnalysis?.url;
  const score = result.confidence_score;
  const roundedAtThreshold = !!urlAnalysis && scoreNearThreshold(score, urlAnalysis.threshold);
  const safe = result.result_label === "safe";
  const VerdictIcon = safe ? ShieldCheck : result.result_label === "suspicious" ? AlertTriangle : ShieldAlert;
  const evidenceReady = explanation?.status === "completed" && !!explanation.explanation_data;
  const evidencePending = !explanationError && (!explanation || ["pending", "processing"].includes(explanation.status)) && !inlineEvidenceReady;
  const method = isDemo && result.detection_method === "ml" ? "Demo rules" : METHODS[result.detection_method] ?? result.detection_method;

  useEffect(() => {
    let expanded: HTMLDetailsElement[] = [];
    const prepare = () => {
      const details = reportRef.current?.querySelectorAll<HTMLDetailsElement>(".evidence-disclosure:not(.url-feature-details)") ?? [];
      for (const detail of details) {
        if (!detail.open) { detail.open = true; expanded.push(detail); }
      }
    };
    const restore = () => { expanded.forEach(detail => { detail.open = false; }); expanded = []; };
    window.addEventListener("beforeprint", prepare);
    window.addEventListener("afterprint", restore);
    return () => { window.removeEventListener("beforeprint", prepare); window.removeEventListener("afterprint", restore); restore(); };
  }, [result.scan_id]);

  useEffect(() => {
    setTab("overview"); setFeedbackSent(result.has_feedback ?? false); setFeedbackError(null); setFeedbackComment("");
  }, [result.scan_id, result.has_feedback]);

  useEffect(() => {
    setExplanation(null); setExplanationError(null);
    if (!user) return;
    let cancelled = false;
    let attempts = 0;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      attempts++;
      try {
        const { data } = await scanApi.getExplanation(result.scan_id);
        if (cancelled) return;
        setExplanation(data);
        if (data.status === "pending" || data.status === "processing") {
          if (attempts < 20) timer = setTimeout(poll, 1000);
          else setExplanationError("Phần giải thích cần thêm thời gian để tải. Vui lòng thử lại sau.");
        }
      } catch (error) { if (!cancelled) setExplanationError(errorMessage(error, "Không thể tải phần giải thích.")); }
    }
    poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [result.scan_id, result.shap_status, user, retry]);

  async function sendFeedback() {
    if (feedbackBusy) return;
    setFeedbackError(null); setFeedbackBusy(true);
    try {
      await feedbackApi.submit({ scan_id: result.scan_id, feedback_type: safe ? "false_negative" : "false_positive", comment: feedbackComment.trim() || undefined });
      setFeedbackSent(true);
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 409) setFeedbackSent(true);
      else setFeedbackError(errorMessage(error, "Không thể gửi phản hồi."));
    } finally { setFeedbackBusy(false); }
  }

  function navigateTabs(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next = index;
    if (event.key === "ArrowRight") next = (index + 1) % TABS.length;
    else if (event.key === "ArrowLeft") next = (index + TABS.length - 1) % TABS.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = TABS.length - 1;
    else return;
    event.preventDefault();
    setTab(TABS[next].id);
    document.getElementById(`${panelId}-tab-${TABS[next].id}`)?.focus();
  }

  let contentLabel = result.scan_type === "url" ? "Phân tích URL" : "Phân tích email";
  let contentPreview = result.scan_type === "url" ? scannedContent : scannedContent?.match(/^Subject:\s*(.*)$/m)?.[1] || "Email";
  if (!contentPreview) contentPreview = "Bản ghi quét đã lưu";
  const subtitle = isURLNet ? safe ? "URLNet chưa gắn cờ tại ngưỡng đã cung cấp; đây không phải xác nhận an toàn." : "URLNet đã gắn cờ vì raw margin vượt ngưỡng đã cung cấp."
    : isURLModel ? safe ? "Điểm URL thấp hơn ngưỡng quyết định" : "Điểm URL bằng hoặc cao hơn ngưỡng quyết định đã cấu hình."
    : isC3 ? safe ? "Không có cờ độc hại tại ngưỡng vận hành này" : "Cascade email đã bật cờ tại ngưỡng vận hành được cấu hình."
    : safe ? "Phân tích được chọn không đưa ra cảnh báo cho nội dung này." : "Hãy kiểm tra nội dung trước khi chia sẻ thông tin nhạy cảm.";

  return <article ref={reportRef} className={`panel result-panel scan-report printable-scan verdict-${result.result_label}`} aria-label="Báo cáo phân tích">
    <header className="report-topline">
      <span className="report-complete"><CheckCircle2 size={15} />ĐÃ PHÂN TÍCH XONG</span>
      <span className="report-timestamp"><Clock3 size={13} /><time dateTime={result.created_at}>{new Date(result.created_at).toLocaleString("vi-VN")}</time></span>
      {onRescan && <button type="button" className="report-rescan no-print" onClick={onRescan}><RotateCcw size={14} />Quét mới</button>}
    </header>
    <div className="scan-report-heading"><h2>PhishDetect · Báo cáo quét</h2><p>{contentLabel} · Mã bản ghi: {result.scan_id}</p><p>Xuất lúc: {new Date().toLocaleString("vi-VN")}</p></div>
    <div className="report-hero">
      <div className="report-verdict">
        <div className="report-verdict-icon"><VerdictIcon size={33} strokeWidth={1.6} /></div>
        <div className="report-verdict-copy">
          <div className="report-verdict-badges"><ResultPill label={result.result_label} modelVersion={result.model_version} /><span>Mức rủi ro · <RiskBadge level={result.risk_level} /></span></div>
          <h2>{isURLNet ? safe ? "URLNet chưa gắn cờ phishing" : "URLNet đã gắn cờ phishing" : HEADLINES[result.result_label]}</h2>
          <p>{subtitle}</p>
        </div>
      </div>
      <div className="report-score">
        <svg viewBox="0 0 152 100" aria-hidden="true"><path className="report-score-track" d="M 14 83 A 62 62 0 1 1 138 83" pathLength="100" /><path className="report-score-value" d="M 14 83 A 62 62 0 1 1 138 83" pathLength="100" strokeDasharray={`${Math.max(0, Math.min(1, score)) * 100} 100`} /></svg>
        <div className={`c3-score report-score-number ${roundedAtThreshold ? "approximate-score" : ""}`}><small>{isLegacyRecord ? "ĐIỂM LỊCH SỬ" : isDemo ? "ĐIỂM DEMO" : "ĐIỂM MÔ HÌNH"}</small><strong title={String(score)}>{roundedAtThreshold ? "≈ " : ""}{score.toFixed(4)}</strong><span>{isLegacyRecord ? "Kết quả đã ghi nhận" : isURLNet ? "Hiển thị sigmoid · không phải xác suất" : isURLModel ? "Đầu ra kênh URL" : isC3 ? "Đầu ra cascade" : "Đầu ra quy tắc"}</span></div>
        <div className="report-score-bounds"><span>0.0</span><span>1.0</span></div>
      </div>
    </div>
    <div className="report-input-strip"><span className="report-input-kind">{result.scan_type === "url" ? <Globe2 size={15} /> : <FileText size={15} />}{contentLabel}</span><span title={contentPreview}>{contentPreview}</span></div>
    <div className="report-metadata">
      <div><span><Layers3 size={14} />Phương pháp phát hiện</span><strong>{method}</strong></div>
      <div><span><Cpu size={14} />Phiên bản mô hình</span><strong title={result.model_version ?? "Không có thông tin phiên bản cho lượt quét cũ"}>{result.model_version ?? "Không có thông tin phiên bản cho lượt quét cũ"}</strong></div>
      <div><span><Clock3 size={14} />Thời gian xử lý</span><strong>{result.processing_time_ms.toLocaleString()} <small>ms</small></strong></div>
    </div>
    {isDemo && <p className="result-demo-note report-demo">Kết quả demo — điểm được tính theo quy tắc, không phải từ mô hình đã huấn luyện hay xác suất đo được. Các đóng góp chỉ mang tính minh họa, không phải giá trị SHAP.</p>}
    <div className="report-tabs no-print" role="tablist" aria-label="Các mục kết quả">{TABS.map(({ id, label, icon: Icon }, index) => <button type="button" key={id} id={`${panelId}-tab-${id}`} role="tab" aria-selected={tab === id} aria-controls={`${panelId}-${id}`} tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)} onKeyDown={e => navigateTabs(e, index)}><Icon size={16} />{label}{id === "evidence" && <span className={`report-tab-dot ${!user && !inlineEvidenceReady ? "locked" : evidenceReady || inlineEvidenceReady ? "ready" : ""}`} aria-label={!user && !inlineEvidenceReady ? "Cần đăng nhập" : evidenceReady || inlineEvidenceReady ? "Có bằng chứng" : "Đang chờ trạng thái bằng chứng"} />}</button>)}</div>

    <section className="result-tab-panel report-overview" hidden={tab !== "overview"} role="tabpanel" id={`${panelId}-overview`} aria-labelledby={`${panelId}-tab-overview`} tabIndex={0}>
      <div className="report-overview-grid">
        <div className="report-decision">
          {emailAnalysis ? <C3Decision analysis={emailAnalysis} /> : urlAnalysis ? <URLDecision analysis={urlAnalysis} /> : urlnetAnalysis ? <URLNetDecision analysis={urlnetAnalysis} /> : <div className="report-method-summary"><h3>{isDemo ? "Kết quả từ quy tắc demo" : "Kết luận đã lưu"}</h3><p>{isDemo ? "Bộ quy tắc đã tính điểm dựa trên các tín hiệu đầu vào. Mở mục Bằng chứng để xem các đóng góp đã ghi nhận." : "Thông tin chi tiết về quyết định không có trong bản ghi này. Kết luận ban đầu và phiên bản mô hình được hiển thị ở trên."}</p></div>}
        </div>
        <aside className="report-next-step"><span className="report-section-kicker">BẠN NÊN LÀM GÌ?</span><h3>{safe ? "Vẫn cần xem xét ngữ cảnh" : "Tạm dừng và xác minh"}</h3><p>{safe ? "Kết quả rủi ro thấp chỉ là một dấu hiệu. Hãy kiểm tra người gửi và địa chỉ đích trước khi chia sẻ thông tin." : result.scan_type === "url" ? "Không nhập mật khẩu hoặc thông tin thanh toán trước khi xác minh địa chỉ đích." : "Xác minh người gửi trước khi mở liên kết, chia sẻ thông tin đăng nhập hoặc chuyển tiền."}</p><div><Check size={15} /><span>{safe ? "Dùng dấu trang đáng tin cậy cho các tài khoản quan trọng." : "Liên hệ tổ chức qua một kênh đã biết và đáng tin cậy."}</span></div><div><Check size={15} /><span>{user ? "Xem bằng chứng và báo cáo nếu kết luận chưa chính xác." : "Đăng nhập trước khi quét để lưu kết quả và xem bằng chứng."}</span></div>{user && <button type="button" className="report-evidence-link no-print" onClick={() => setTab("evidence")}>Xem bằng chứng <ArrowUpRight size={15} /></button>}</aside>
      </div>
      {!user && <GuestNote />}
    </section>

    <section className="result-tab-panel report-evidence" hidden={tab !== "evidence"} role="tabpanel" id={`${panelId}-evidence`} aria-labelledby={`${panelId}-tab-evidence`} tabIndex={0}>
      {!user && !inlineEvidenceReady ? <div className="report-evidence-state"><LockKeyhole size={24} /><h3>Đăng nhập để xem bằng chứng quét</h3><p>Đăng nhập rồi thực hiện lượt quét mới để lưu phần giải thích vào lịch sử.</p><Link to="/login" className="btn-secondary">Đăng nhập</Link></div> : <>
        {evidencePending && <div className="report-evidence-state"><LoadingSpinner label="Đang tải phần giải thích..." /><p>Kết luận đã có. Phần giải thích đã ghi nhận sẽ hiển thị tại đây.</p></div>}
        {explanationError && <div role="alert" className="report-evidence-state"><AlertTriangle size={23} /><h3>Không thể tải phần giải thích</h3><p>{explanationError}</p><button className="btn-secondary" onClick={() => setRetry(n => n + 1)}>Thử lại</button></div>}
        {evidenceReady && explanation!.explanation_data && (explanation!.explanation_data.c3_explanation ? <C3Factors explanation={explanation!.explanation_data.c3_explanation} /> : isURLModel ? <URLFactors analysis={savedURLAnalysis} factors={explanation!.explanation_data.top_factors ?? savedURLAnalysis?.top_factors ?? []} baseValue={explanation!.explanation_data.base_value ?? savedURLAnalysis?.base_value} cached={explanation!.explanation_data.served_from_cache || result.detection_method === "cache"} /> : isURLNet && savedURLNetAnalysis ? <URLNetDecision analysis={savedURLNetAnalysis} cached={explanation!.explanation_data.served_from_cache || result.detection_method === "cache"} /> : <div className="report-rule-evidence"><h3>{isDemo ? "Các đóng góp từ quy tắc demo" : "Bằng chứng quy tắc đã ghi nhận"}</h3>{explanation!.explanation_data.served_from_cache && <p className="report-muted">Dùng kết quả từ bộ nhớ đệm — đây là các dấu hiệu đã ghi nhận khi URL được phân tích lần đầu.</p>}{!(explanation!.explanation_data.top_factors?.length) && <p>Không ghi nhận dấu hiệu rủi ro nào góp phần vào kết quả.</p>}{(explanation!.explanation_data.top_factors ?? []).map(f => <div className="report-rule-factor" key={f.feature}><span>{f.feature === "uses_https" && isDemo ? "Không sử dụng HTTPS" : f.feature}</span><strong className={f.shap_value >= 0 ? "text-danger" : "text-safe"}>{f.shap_value >= 0 ? "+" : ""}{f.shap_value.toFixed(3)}</strong><div><i style={{ width: `${Math.min(100, Math.abs(f.shap_value) * 100)}%`, background: f.shap_value >= 0 ? "rgb(var(--danger))" : "rgb(var(--safe))" }} /></div></div>)}</div>)}
        {inlineEvidenceReady && !evidenceReady && <URLFactors analysis={urlAnalysis} factors={inlineURLFactors} baseValue={urlAnalysis?.base_value} cached={result.detection_method === "cache"} />}
        {!explanationError && explanation && (explanation.status === "failed" || (explanation.status === "completed" && !explanation.explanation_data)) && <div className="report-evidence-state"><AlertTriangle size={24} /><h3>Chưa có phần giải thích</h3><p>Kết luận đã được lưu nhưng hiện chưa thể tải phần giải thích.</p><button className="btn-secondary" onClick={() => setRetry(n => n + 1)}>Thử lại</button></div>}
      </>}
    </section>

    <section className="result-tab-panel report-content" hidden={tab !== "content"} role="tabpanel" id={`${panelId}-content`} aria-labelledby={`${panelId}-tab-content`} tabIndex={0}>
      <div className="scan-report-content"><h3>{result.scan_type === "url" ? "URL đã gửi" : "Nội dung email đã ghi nhận"}</h3>{scannedContent ? <pre>{scannedContent}</pre> : <p>Đầu vào ban đầu không có trong phản hồi này. {user && !location.pathname.startsWith("/scan/") ? <Link to={`/scan/${result.scan_id}`}>Mở bản ghi đã lưu.</Link> : "Chỉ hiển thị thông tin quét hiện có."}</p>}</div>
      <dl className="report-record-info"><div><dt>Mã lượt quét</dt><dd>{result.scan_id}</dd></div><div><dt>Thời điểm ghi nhận</dt><dd>{new Date(result.created_at).toLocaleString("vi-VN")}</dd></div><div><dt>Loại phân tích</dt><dd>{contentLabel}</dd></div></dl>
    </section>

    {user && result.can_feedback && <section className="report-feedback no-print" aria-label="Phản hồi">
      <div className="report-feedback-main"><MessageSquareText size={19} /><div><strong>{feedbackSent ? "Cảm ơn bạn đã gửi phản hồi" : "Giúp cải thiện kết luận"}</strong><p>{feedbackSent ? <>Đã ghi nhận phản hồi. <Link to="/reports">Theo dõi tại mục Phản hồi của tôi</Link></> : "Bạn cho rằng kết quả chưa chính xác? Hãy gửi để được xem xét."}</p></div>{!feedbackSent && <button type="button" className="btn-secondary" disabled={feedbackBusy} onClick={sendFeedback}>{feedbackBusy ? "Đang gửi…" : safe ? "Báo cáo bỏ sót mối đe dọa" : "Báo cáo cảnh báo nhầm"}</button>}</div>
      {!feedbackSent && <details className="report-feedback-comment"><summary>Thêm nhận xét (không bắt buộc)</summary><label>Nhận xét<textarea aria-label="Nhận xét phản hồi" className="input-field" rows={2} maxLength={2000} value={feedbackComment} onChange={e => setFeedbackComment(e.target.value)} disabled={feedbackBusy} placeholder="Bạn nhận thấy điều gì về kết quả này?" /></label></details>}
      {feedbackError && <p role="alert" className="text-danger">{feedbackError}</p>}
    </section>}
    <footer className="report-footer"><span><Fingerprint size={14} />Bản ghi <code>{result.scan_id.slice(0, 8)}</code>{result.can_feedback && " · Đã lưu vào lịch sử"}</span>{user && <div className="no-print">{!location.pathname.startsWith("/scan/") && <Link className="report-record-link" to={`/scan/${result.scan_id}`}>Bản ghi đã lưu <ArrowUpRight size={14} /></Link>}<button type="button" className="btn-secondary" onClick={() => window.print()}><Printer size={15} />In / Lưu PDF</button></div>}</footer>
  </article>;
}

function GuestNote() {
  return <div className="guest-result-note report-guest-note"><LockKeyhole size={22} /><div><strong>Xem thêm thông tin về kết quả</strong><p>Đăng nhập rồi thực hiện lượt quét mới để lưu vào lịch sử và gửi phản hồi.</p></div><Link to="/login" className="btn-secondary">Đăng nhập <ArrowUpRight size={14} /></Link></div>;
}
