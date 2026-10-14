import { useEffect, useState } from "react";
import { Download, FlaskConical, RefreshCw } from "lucide-react";
import { apiClient } from "../api/client";
import { errorMessage } from "../api/errors";
import { LoadingSpinner } from "../components/ui";
import { PublishedResearch } from "../components/PublishedResearch";
import type { C3Model } from "../types";

type Info = { models: Record<string, { label: string; thresholds: Record<string, Record<string, number>>; tau: Record<string, number[] | null>; recalibrated: { n_legit: number; time: string } | null }>; versions: Record<string, string>; policy: string };
type Metric = { recall: number | null; fpr: number | null; mcc: number | null; fp: number; fn: number };
type Evaluation = { meta: { n: number; n_stage2: number; ms_per_email: number }; zone_counts: Record<string, number>; metrics?: Record<string, Metric>; n_labeled?: number; predictions_csv: string };
type Statistic = { mean: number | null; sd: number | null; reported: number | null; match?: boolean };
type Reproduction = { task: string; n_seeds: number; files: { name: string; sha256: string }[]; rows: ({ model: string; seeds: number; all_match: boolean } & Record<"mcc" | "recall@1%" | "fpr@1%" | "recall@0.1%", Statistic>)[] };
const num = (n: number | null | undefined, percentage = false) => typeof n === "number" ? percentage ? `${(n * 100).toFixed(2)}%` : n.toFixed(4) : "Unavailable";

export function ModelLab() {
  const [info, setInfo] = useState<Info | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [model, setModel] = useState<C3Model>("c3-ft");
  const [file, setFile] = useState<File | null>(null);
  const [task, setTask] = useState("main");
  const [busy, setBusy] = useState<"evaluate" | "reproduce" | null>(null);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [reproduction, setReproduction] = useState<Reproduction | null>(null);
  useEffect(() => {
    let active = true;
    setLoading(true); setError(null);
    apiClient.get<Info>("/api/admin/c3/info").then(({ data }) => { if (active) setInfo(data); })
      .catch(e => { if (active) { setInfo(null); setError(errorMessage(e)); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attempt]);
  async function run(kind: "evaluate" | "reproduce") {
    if (busy) return;
    if (kind === "evaluate" && (!file || file.size > 30 * 1024 * 1024)) { setError("Choose a CSV file up to 30 MB."); return; }
    setBusy(kind); setError(null);
    try {
      if (kind === "evaluate") {
        setEvaluation(null);
        const body = new FormData(); body.append("file", file!); body.append("model", model);
        const { data } = await apiClient.post<Evaluation>("/api/admin/c3/evaluate", body, { timeout: 610000 }); setEvaluation(data);
      } else {
        setReproduction(null);
        const { data } = await apiClient.get<Reproduction>("/api/admin/c3/reproduce", { params: { task }, timeout: 610000 }); setReproduction(data);
      }
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(null); }
  }
  function download() {
    if (!evaluation) return;
    const url = URL.createObjectURL(new Blob([evaluation.predictions_csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a"); a.href = url; a.download = `c3-${model}-predictions.csv`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <div className="model-lab space-y-5">
    <PublishedResearch />
    <section className="panel p-6 space-y-4">
      <div className="lab-heading"><div><span className="eyebrow">NGHIÊN CỨU VÀ KIỂM CHỨNG</span><h2><FlaskConical size={22} />Phòng thí nghiệm mô hình C3</h2></div><button className="btn-secondary" disabled={loading || !!busy} onClick={() => setAttempt(n => n + 1)}><RefreshCw size={15} />Làm mới mô hình</button></div>
      <p className="text-sm text-ink-dim">Kiểm tra các mô hình đã kết nối, đánh giá tập dữ liệu và tái tạo các bảng đã công bố từ dự đoán được lưu. Kết quả xử lý theo lô không được thêm vào lịch sử quét cá nhân.</p>
      {loading && <LoadingSpinner label="Đang kết nối C3-Phish..." />}
      {!loading && !info && <p className="input-tip">Kết nối dịch vụ C3 để sử dụng phòng thí nghiệm này. Việc tái tạo cũng cần các tệp dự đoán gốc trên dịch vụ đó.</p>}
      {info && <div className="lab-models">{Object.entries(info.models).map(([key, m]) => <article key={key}><span className="eyebrow">{key}</span><h3>{m.label}</h3><p className="text-xs text-ink-dim">{m.recalibrated ? `Đã hiệu chuẩn lại bằng ${m.recalibrated.n_legit} email hợp lệ vào ${m.recalibrated.time}` : "Ngưỡng mô hình gốc"}</p><details><summary>Ngưỡng và giới hạn cascade</summary><pre>{JSON.stringify({ thresholds: m.thresholds, tau: m.tau }, null, 2)}</pre></details></article>)}</div>}
      {info?.versions && <details><summary>Phiên bản lúc chạy</summary><pre>{JSON.stringify(info.versions, null, 2)}</pre></details>}
    </section>
    {error && <p role="alert" className="result-demo-note">{error}</p>}
    <section className="panel p-6 space-y-4">
      <div className="lab-heading"><div><span className="eyebrow">01 / DỮ LIỆU CỦA BẠN</span><h2>Đánh giá theo lô</h2></div></div>
      <p className="text-sm text-ink-dim">Tệp CSV UTF-8, tối đa 30 MB và 20.000 dòng. Bắt buộc: body hoặc text. Không bắt buộc: subject, sender, label (0 = hợp lệ, 1 = độc hại). Chỉ nhãn nhị phân hợp lệ mới được tính vào metrics. Bản ghi chỉ có văn bản có ít tín hiệu hơn email gốc.</p>
      <div className="lab-controls"><label>Mô hình<select className="input-field" value={model} disabled={!!busy} onChange={e => { setModel(e.target.value as C3Model); setEvaluation(null); }}><option value="c3-ft">C3-FT-Casc</option><option value="c3">C3-Casc</option></select></label><label>Tệp CSV đánh giá<input aria-label="Tệp CSV đánh giá" className="input-field" type="file" accept=".csv,text/csv" disabled={!!busy} onChange={e => { setFile(e.target.files?.[0] ?? null); setEvaluation(null); }} /></label><button className="btn-primary" disabled={!info || !file || !!busy} onClick={() => run("evaluate")}>Đánh giá CSV</button></div>
      {busy === "evaluate" && <LoadingSpinner label="Đang đánh giá email. Tập dữ liệu lớn có thể mất vài phút..." />}
      {evaluation && <div className="space-y-4"><div className="lab-summary"><span><b>{evaluation.meta.n}</b> email</span><span><b>{evaluation.meta.n_stage2}</b> được xử lý ở tầng hai</span><span><b>{evaluation.meta.ms_per_email.toFixed(1)} ms</b> mỗi email</span></div><div className="c3-terms">{Object.entries(evaluation.zone_counts).map(([zone, count]) => <span key={zone}>{zone}: <b>{count}</b></span>)}</div>
        {evaluation.metrics ? <><p className="text-sm text-ink-dim">Metrics trên {evaluation.n_labeled} dòng có nhãn. FPR quan sát được trên tập dữ liệu này không phải bảo đảm áp dụng cho mọi trường hợp.</p><div className="lab-table"><table><thead><tr><th>Điểm vận hành</th><th>Recall</th><th>FPR</th><th>MCC</th><th>FP / FN</th></tr></thead><tbody>{Object.entries(evaluation.metrics).map(([alpha, m]) => <tr key={alpha}><td>{alpha}</td><td>{num(m.recall, true)}</td><td>{num(m.fpr, true)}</td><td>{num(m.mcc)}</td><td>{m.fp} / {m.fn}</td></tr>)}</tbody></table></div></> : <p className="text-sm text-ink-dim">Không có cột nhãn: chỉ trả về dự đoán, không có metrics độ chính xác.</p>}
        <button className="btn-secondary" onClick={download}><Download size={16} />Tải CSV dự đoán</button></div>}
    </section>
    <section className="panel p-6 space-y-4">
      <div className="lab-heading"><div><span className="eyebrow">02 / KẾT QUẢ ĐÃ CÔNG BỐ</span><h2>Tái tạo các bảng trong bài báo</h2></div></div>
      <p className="text-sm text-ink-dim">Tính lại metrics từ các dự đoán gốc đã lưu qua nhiều seed. Thao tác này không chạy lại hoặc huấn luyện lại mô hình.</p>
      <div className="lab-controls"><label>Nhiệm vụ nghiên cứu<select className="input-field" value={task} disabled={!!busy} onChange={e => { setTask(e.target.value); setReproduction(null); }}><option value="main">Chính / Bảng IV</option><option value="verified">Tập phishing đã xác minh / Bảng VI</option></select></label><button className="btn-primary" disabled={!info || !!busy} onClick={() => run("reproduce")}>Tái tạo bảng</button></div>
      {busy === "reproduce" && <LoadingSpinner label="Đang đọc dự đoán đã lưu và tính metrics..." />}
      {reproduction && <><p className="text-sm text-ink-dim">{reproduction.n_seeds} seed / {reproduction.rows.length} hệ thống. Ô hiển thị trung bình ± độ lệch chuẩn; số bên dưới là số liệu được báo cáo trong bài báo.</p><div className="lab-table"><table><thead><tr><th>Hệ thống</th><th>MCC</th><th>Recall @ 1%</th><th>FPR @ 1%</th><th>Recall @ 0.1%</th><th>Đối chiếu</th></tr></thead><tbody>{reproduction.rows.map(r => <tr key={r.model}><td>{r.model}</td>{(["mcc", "recall@1%", "fpr@1%", "recall@0.1%"] as const).map(k => <td key={k}>{num(r[k]?.mean)} ± {num(r[k]?.sd)}<small>Theo bài báo: {num(r[k]?.reported)}</small></td>)}<td className={r.all_match ? "text-safe" : "text-warning"}>{r.all_match ? "Khớp" : "Cần xem xét"}</td></tr>)}</tbody></table></div><details><summary>Tệp nguồn và SHA-256</summary>{reproduction.files.map(f => <p className="lab-hash" key={f.name}>{f.name}<code>{f.sha256}</code></p>)}</details></>}
    </section>
    <p className="text-xs text-ink-dim">Dịch vụ tích hợp giữ nguyên các ngưỡng mô hình được cung cấp. Tính năng hiệu chuẩn lại đã bị tắt trong bản triển khai này.</p>
  </div>;
}
