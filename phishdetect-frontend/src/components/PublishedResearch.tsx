import { useEffect, useState } from "react";
import { BarChart3, Download, FileCheck2, RefreshCw } from "lucide-react";
import { apiClient } from "../api/client";
import { errorMessage } from "../api/errors";
import { LoadingSpinner } from "./ui";

type Table = { columns: string[]; rows: Record<string, string>[]; source: string };
type Metrics = { recall: number; fpr: number; mcc: number };
type Asset = { filename: string; sha256: string; archive_member: string; bytes: number; download_url: string };
type Research = {
  provenance: string; scope: string; rerun_on_this_machine: false;
  tables: Record<"main" | "verified" | "latency", Table>;
  deployment: { n: number; full_records: Record<string, Metrics | number>; subject_body_only: Record<string, Metrics | number> };
  files: Record<string, Asset>;
};
const pct = (value: number) => `${(value * 100).toFixed(2)}%`;
const metricColumns = ["model", "mcc", "recall", "fpr", "recall_strict", "fpr_strict"];
const labels: Record<string, string> = { model: "Hệ thống", mcc: "MCC", recall: "Recall · α = 1%", fpr: "FPR · α = 1%", recall_strict: "Recall · α = 0.1%", fpr_strict: "FPR · α = 0.1%" };
const figures = { roc: "ROC at low false-positive rates", validity: "Conformal validity", cascade: "Cascade efficiency" };

export function PublishedResearch() {
  const [data, setData] = useState<Research | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [task, setTask] = useState<"main" | "verified">("main");
  const [figure, setFigure] = useState<keyof typeof figures>("roc");
  const [image, setImage] = useState<string | null>(null);
  const [imageError, setImageError] = useState(false);
  useEffect(() => {
    let active = true;
    setLoading(true); setError(null);
    apiClient.get<Research>("/api/admin/c3/published-results").then(({ data: result }) => {
      if (active) setData(result);
    }).catch(e => { if (active) setError(errorMessage(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attempt]);
  useEffect(() => {
    if (!data) return;
    let active = true; let objectUrl: string | undefined;
    setImage(null); setImageError(false);
    apiClient.get<Blob>(data.files[figure].download_url, { responseType: "blob" }).then(({ data: blob }) => {
      if (active) { objectUrl = URL.createObjectURL(blob); setImage(objectUrl); }
    }).catch(() => { if (active) setImageError(true); });
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [data, figure]);
  async function download(assetId: string) {
    if (!data) return;
    try {
      const asset = data.files[assetId];
      const response = await apiClient.get<Blob>(asset.download_url, { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = asset.filename; anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) { setError(errorMessage(e)); }
  }
  const full = data?.deployment.full_records["alpha=1%"] as Metrics | undefined;
  const bodyOnly = data?.deployment.subject_body_only["alpha=1%"] as Metrics | undefined;
  return <section className="panel p-4 sm:p-6 space-y-5" aria-labelledby="published-results-title">
    <div className="flex items-start justify-between gap-3 flex-wrap">
      <div><span className="eyebrow">ATTT / NGHIÊN CỨU GỐC</span><h2 id="published-results-title" className="text-xl font-semibold flex items-center gap-2 mt-2"><BarChart3 size={23} className="text-cyan" />Kết quả thí nghiệm được cung cấp</h2></div>
      <button className="btn-secondary" onClick={() => setAttempt(n => n + 1)} disabled={loading}><RefreshCw size={15} />Tải lại kết quả</button>
    </div>
    <p className="text-sm text-ink-dim">Các bảng và hình gốc từ gói thí nghiệm C3Phish được cung cấp. Có thể xem lại kết quả đã lưu mà không cần khởi chạy dịch vụ mô hình.</p>
    {error && <p className="result-demo-note" role="alert">{error}</p>}
    {loading && <LoadingSpinner label="Đang đọc dữ liệu nghiên cứu được cung cấp..." />}
    {!loading && data && <>
      <div className="rounded-xl border border-cyan/20 bg-cyan/5 p-4 text-sm space-y-2"><p className="text-cyan font-semibold flex items-center gap-2"><FileCheck2 size={17} />{data.provenance}</p><p className="text-ink-dim">{data.scope} Các hình phản ánh thiết lập thí nghiệm gốc, không phải tốc độ của máy tính này hay độ chính xác khi phân tích một URL mới.</p></div>
      {full && bodyOnly && <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="rounded-xl bg-surface2 border border-edge p-5"><p className="text-xs uppercase tracking-wider text-ink-dim">Kiểm tra triển khai · đã lưu</p><p className="text-3xl font-semibold mt-2">{data.deployment.n.toLocaleString()}</p><p className="text-sm text-ink-dim mt-2">Bản ghi email trong deployment_check.json</p></div>
        <div className="rounded-xl bg-surface2 border border-edge p-5"><p className="text-xs uppercase tracking-wider text-ink-dim">Email đầy đủ · α = 1%</p><p className="text-3xl text-safe font-semibold mt-2">{pct(full.recall)} <span className="text-sm text-ink-dim">recall</span></p><p className="text-sm text-ink-dim mt-2">FPR {pct(full.fpr)} · MCC {full.mcc.toFixed(4)}</p></div>
        <div className="rounded-xl bg-surface2 border border-edge p-5"><p className="text-xs uppercase tracking-wider text-ink-dim">Chỉ tiêu đề + nội dung · α = 1%</p><p className="text-3xl text-cyan font-semibold mt-2">{pct(bodyOnly.recall)} <span className="text-sm text-ink-dim">recall</span></p><p className="text-sm text-ink-dim mt-2">FPR {pct(bodyOnly.fpr)} · MCC {bodyOnly.mcc.toFixed(4)}</p></div>
      </div>}
      <div className="flex flex-wrap justify-between items-end gap-3"><label className="text-sm text-ink-dim">Nhiệm vụ nghiên cứu<select aria-label="Nhiệm vụ nghiên cứu đã công bố" className="input-field mt-2" value={task} onChange={e => setTask(e.target.value as typeof task)}><option value="main">Phân loại email chính</option><option value="verified">Tập con phishing đã xác minh</option></select></label><button className="btn-secondary" onClick={() => download(task)}><Download size={15} />CSV kết quả gốc</button></div>
      <p className="text-xs text-ink-dim">Giá trị trung bình ± độ lệch chuẩn chính xác từ {data.tables[task].source}. Giá trị nằm trong khoảng 0–1; FPR càng thấp càng tốt. Bảng đã xác minh không có các dòng C3-FT trong tệp được cung cấp.</p>
      <div className="lab-table"><table><thead><tr>{metricColumns.map(c => <th key={c}>{labels[c]}</th>)}</tr></thead><tbody>{data.tables[task].rows.map(row => <tr key={row.model} className={row.model.startsWith("C3") ? "bg-cyan/5" : ""}>{metricColumns.map(c => <td key={c} className={c === "model" ? "font-semibold whitespace-nowrap" : "whitespace-nowrap"}>{row[c]}</td>)}</tr>)}</tbody></table></div>
      <div className="flex flex-wrap justify-between items-end gap-3"><label className="text-sm text-ink-dim">Hình gốc<select aria-label="Hình nghiên cứu đã công bố" className="input-field mt-2" value={figure} onChange={e => setFigure(e.target.value as typeof figure)}>{Object.entries(figures).map(([id, title]) => <option key={id} value={id}>{title}</option>)}</select></label><button className="btn-secondary" onClick={() => download(figure)}><Download size={15} />Tải hình</button></div>
      <figure className="rounded-xl overflow-hidden border border-edge bg-white p-2 sm:p-4">
        {image ? <img src={image} alt={`Hình được cung cấp từ ATTT: ${figures[figure]}. Dữ liệu thí nghiệm đã lưu, không chạy lại.`} className="w-full h-auto" /> : <p className="p-8 text-slate-600 text-center">{imageError ? "Không thể tải hình này. Nhấn “Tải lại kết quả” để thử lại." : "Đang tải hình gốc..."}</p>}
        <figcaption className="text-xs text-slate-600 p-2">Tệp hình gốc: {data.files[figure].filename}. Được giữ nguyên, không chỉnh sửa.</figcaption>
      </figure>
      <details className="space-y-3"><summary className="cursor-pointer text-sm text-cyan">Độ trễ đo được trong thí nghiệm gốc</summary><p className="text-xs text-ink-dim">Được ghi nhận trên máy thí nghiệm ATTT. Thông lượng xử lý theo lô khác với độ trễ của một yêu cầu đơn lẻ và không phải kết quả đo hiệu năng của bản triển khai này.</p><div className="lab-table"><table><thead><tr>{["Chế độ", "Số email", "Trung bình (ms)", "P95 (ms)", "Lô 64 (email/giây)", "Tỷ lệ tầng 2"].map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>{data.tables.latency.rows.map(row => <tr key={row.mode}>{["mode", "n", "mean_ms", "p95_ms", "throughput_batch64_eps", "stage2_fraction"].map(c => <td key={c}>{row[c] || "—"}</td>)}</tr>)}</tbody></table></div><button className="btn-secondary" onClick={() => download("latency")}><Download size={15} />CSV độ trễ</button></details>
      <details className="space-y-3"><summary className="cursor-pointer text-sm text-cyan">Nguồn gốc, tệp nguồn và SHA-256</summary><p className="text-xs text-ink-dim">Các bản sao được đối chiếu với manifest trước khi cung cấp. Tệp lưu trữ ATTT gốc không bị thay đổi.</p>{Object.entries(data.files).map(([id, file]) => <div key={id} className="rounded-lg border border-edge p-3 min-w-0"><button className="text-cyan text-sm text-left break-all" onClick={() => download(id)}>{file.archive_member}</button><code className="block text-xs text-ink-dim break-all mt-1">{file.sha256}</code></div>)}</details>
    </>}
  </section>;
}
