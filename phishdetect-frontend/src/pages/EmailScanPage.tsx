import { useEffect, useState, type FormEvent } from "react";
import { Mail, FileText, UploadCloud, Cpu, RefreshCw, ArrowRight, LockKeyhole } from "lucide-react";
import { scanApi } from "../api";
import { errorMessage } from "../api/errors";
import type { C3Model, EmailEngine, ScanResult } from "../types";
import { ScanWorkspace } from "../components/ScanWorkspace";
import { PageHeader } from "../components/ui";

type Mode = "compose" | "raw" | "file";
const PRESETS = [
  { tag: "Giả mạo lãnh đạo / BEC", subject: "URGENT: Wire transfer needed before EOD", sender: "director.finance@example.com", body: "Please act now and confirm your account, I need this wire transfer processed immediately. Click here to authorize: http://185.220.101.5/wire-authorize" },
  { tag: "Đánh cắp thông tin đăng nhập", subject: "Re-verify corporate Okta credentials", sender: "security@example.com", body: "Your session has expired. Please confirm your account and verify your login immediately: http://okta-secure-verify.kq7z.tk/signin" },
  { tag: "Ví dụ email hóa đơn", subject: "Your Google Cloud invoice is ready", sender: "billing@example.com", body: "Hi, your monthly billing statement is now available in the console. No action is required." },
];
export function EmailScanPage() {
  const [mode, setMode] = useState<Mode>("compose");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [sender, setSender] = useState("");
  const [raw, setRaw] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [model, setModel] = useState<C3Model>("c3-ft");
  const [engine, setEngine] = useState<EmailEngine | null>(null);
  const [checking, setChecking] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    setChecking(true);
    scanApi.emailEngine().then(({ data }) => { if (active) { setEngine(data); setModel(data.default_model); } })
      .catch(() => { if (active) setEngine({ provider: "c3", default_model: "c3-ft", status: "unavailable", message: "Không thể kiểm tra dịch vụ email. Hãy thử kết nối lại." }); })
      .finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, [attempt]);
  const ready = engine?.status === "ready";
  function clear() { setResult(null); setError(null); }
  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (isLoading || !ready) return;
    if (mode === "compose" && !body.trim()) { setError("Nhập nội dung email cần kiểm tra."); return; }
    if (mode === "raw" && !raw.trim()) { setError("Dán email gốc, bao gồm phần tiêu đề và nội dung."); return; }
    if (mode === "file" && !file) { setError("Chọn tệp .eml để phân tích."); return; }
    if (file && mode === "file" && file.size > 5 * 1024 * 1024) { setError("Chọn tệp .eml có dung lượng dưới 5 MB."); return; }
    setIsLoading(true); clear();
    try {
      const response = mode === "file" ? await scanApi.checkEmailFile(file!, model) :
        await scanApi.checkEmail(subject, body, { sender, model, ...(mode === "raw" ? { raw } : {}) });
      setResult(response.data);
    } catch (err) { setError(errorMessage(err, "Không thể phân tích email.")); }
    finally { setIsLoading(false); }
  }
  return <div className="p-8 max-w-6xl email-lab">
    <PageHeader icon={<Mail size={21} />} title="Kiểm tra email" subtitle="Phân tích nội dung thư, người gửi và các dấu hiệu làm căn cứ cho kết luận." />
    <div className="email-engine-card">
      <div className="engine-emblem"><Cpu size={27} /></div>
      <div className="engine-description"><span className="eyebrow">PHÂN TÍCH EMAIL</span><h2>C3-Phish<span className={`engine-state ${ready ? "connected" : ""}`}>{checking ? "Đang kiểm tra kết nối" : ready ? "Đã kết nối" : "Chưa kết nối"}</span></h2>
        <p>{checking ? "Đang kiểm tra khả dụng của mô hình và quyền truy cập dịch vụ..." : engine?.message}</p></div>
      <button type="button" className="btn-secondary" disabled={checking || isLoading} onClick={() => setAttempt(n => n + 1)} aria-label="Làm mới kết nối mô hình"><RefreshCw size={15} />Kết nối lại</button>
    </div>
    <ScanWorkspace result={result} loading={isLoading} error={error} engineLabel="C3-Phish / Phân tích email hai tầng">
      <div className="email-input-tabs" role="group" aria-label="Định dạng email đầu vào">
        {([{ key: "compose", label: "Soạn nội dung", icon: Mail }, { key: "raw", label: "Email gốc", icon: FileText }, { key: "file", label: "Tải tệp .eml", icon: UploadCloud }] as const).map(({ key, label, icon: Icon }) =>
          <button type="button" key={key} disabled={isLoading} aria-pressed={mode === key} onClick={() => { setMode(key); clear(); }}><Icon size={16} />{label}</button>)}
      </div>
      <form onSubmit={handleSubmit}>
        <div><label htmlFor="email-model">Mô hình phân tích</label><select id="email-model" className="input-field" value={model} disabled={isLoading} onChange={e => { setModel(e.target.value as C3Model); clear(); }}><option value="c3-ft">C3-FT-Casc / DistilBERT tinh chỉnh</option><option value="c3">C3-Casc / DistilBERT cố định</option></select></div>
        {mode === "compose" && <>
          <div><label htmlFor="email-sender">Người gửi <span className="text-ink-dim">(không bắt buộc)</span></label><input id="email-sender" className="input-field" value={sender} maxLength={998} disabled={isLoading} placeholder="Tên <sender@example.com>" onChange={e => { setSender(e.target.value); clear(); }} /></div>
          <div><label htmlFor="email-subject">Tiêu đề email</label><input id="email-subject" aria-label="Tiêu đề email" className="input-field" value={subject} maxLength={998} disabled={isLoading} placeholder="Email viết gì?" onChange={e => { setSubject(e.target.value); clear(); }} /></div>
          <div><label htmlFor="email-body">Nội dung thư</label><textarea id="email-body" aria-label="Nội dung email" className="input-field" rows={7} value={body} maxLength={100000} disabled={isLoading} placeholder="Dán nội dung email tại đây..." onChange={e => { setBody(e.target.value); clear(); }} /></div>
          <p className="input-tip">Thiếu header/MIME gốc; kết quả có thể khác email đầy đủ. Ưu tiên tải tệp .eml để giữ lại thông tin gốc. Tên ví dụ không phải nhãn chuẩn hay kết quả dự đoán.</p>
        </>}
        {mode === "raw" && <div><label htmlFor="raw-email">Email gốc / RFC 822</label><textarea id="raw-email" className="input-field raw-email" value={raw} maxLength={5 * 1024 * 1024} disabled={isLoading} onChange={e => { setRaw(e.target.value); clear(); }} placeholder={'From: sender@example.com\nSubject: Tiêu đề email\nContent-Type: text/plain\n\nNội dung email...'} /><p className="input-tip">Bao gồm tiêu đề gốc, một dòng trống và nội dung email.</p></div>}
        {mode === "file" && <div className="email-upload"><UploadCloud size={38} strokeWidth={1.3} /><h3>Tải email gốc lên</h3><p>Chọn tệp .eml / tối đa 5 MB</p><input aria-label="Tệp email" type="file" accept=".eml,message/rfc822" disabled={isLoading} onChange={e => { setFile(e.target.files?.[0] ?? null); clear(); }} />{file && <span className="selected-file">{file.name} / {(file.size / 1024).toFixed(1)} KB</span>}</div>}
        <p className="email-privacy"><LockKeyhole size={14} />{mode === "file" ? "Tệp được gửi đến dịch vụ mô hình. Lịch sử chỉ lưu thông tin tóm tắt và kết quả, không lưu tệp đính kèm." : "Nội dung gửi lên và kết quả được ghi nhận trong PhishDetect. Bạn có thể xem lịch sử cá nhân khi đăng nhập."}</p>
        <button type="submit" className="btn-primary email-submit" disabled={isLoading || checking || !ready}>{isLoading ? "Đang phân tích..." : "Phân tích email"}<ArrowRight size={16} /></button>
        {!checking && !ready && <p className="input-tip">Có thể phân tích khi quản trị viên kết nối C3-Phish. Bạn vẫn có thể chuẩn bị nội dung thư ở trên.</p>}
      </form>
      {mode === "compose" && <div className="email-examples"><p>Thử với email mẫu</p>{PRESETS.map(p => <button type="button" className="preset-card" key={p.tag} disabled={isLoading} onClick={() => { setSubject(p.subject); setBody(p.body); setSender(p.sender); clear(); }}><span>{p.tag}</span><small>{p.subject}</small><ArrowRight size={14} /></button>)}</div>}
    </ScanWorkspace>
  </div>;
}
