import { errorMessage } from "../api/errors";
import { RequestError } from "../components/RequestError";
import { useEffect, useState, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { History, Trash2, ChevronRight } from "lucide-react";
import { historyApi } from "../api";
import type { ResultLabel, ScanHistoryItem, ScanType } from "../types";
import { ResultPill, LoadingSpinner, PageHeader, Pagination, EmptyState } from "../components/ui";

const PAGE_SIZE = 20;

function validDate(value: string | null) {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return "";
  const date = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value ? value : "";
}

export function ScanHistoryPage() {
  const [params, setParams] = useSearchParams();
  const requestId = useRef(0);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [items, setItems] = useState<ScanHistoryItem[] | null>(null);
  const scanType = (["url", "email"].includes(params.get("type") ?? "") ? params.get("type") : "") as ScanType | "";
  const resultLabel = (["safe", "suspicious", "phishing", "malicious"].includes(params.get("verdict") ?? "") ? params.get("verdict") : "") as ResultLabel | "";
  const appliedKeyword = params.get("q") ?? "";
  const appliedStart = validDate(params.get("from"));
  const appliedEnd = validDate(params.get("to"));
  const requestedPage = Number(params.get("page") ?? 1);
  const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  const [keyword, setKeyword] = useState(appliedKeyword);
  const [startDate, setStartDate] = useState(appliedStart);
  const [endDate, setEndDate] = useState(appliedEnd);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [total, setTotal] = useState(0);
  const [reload, setReload] = useState(0);
  const search = params.toString();
  const returnTo = `/history${search ? `?${search}` : ""}`;
  const hasFilters = !!(scanType || resultLabel || appliedKeyword || appliedStart || appliedEnd);

  useEffect(() => {
    setKeyword(appliedKeyword);
    setStartDate(appliedStart);
    setEndDate(appliedEnd);
  }, [appliedKeyword, appliedStart, appliedEnd]);

  function updateFilters(values: Record<string, string>, replace = false) {
    const next = new URLSearchParams(search);
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value); else next.delete(key);
    }
    setParams(next, { replace });
  }

  function applySearch() {
    if (startDate && endDate && startDate > endDate) { setError("Ngày bắt đầu phải trước hoặc trùng ngày kết thúc."); return; }
    updateFilters({ q: keyword.trim(), from: startDate, to: endDate, page: "" });
    // Reapplying the same query should also retry a failed request.
    setReload(previous => previous + 1);
  }

  useEffect(() => {
    const request = ++requestId.current;
    setError(null);
    setItems(null);
    setSelected(new Set());
    if (appliedStart && appliedEnd && appliedStart > appliedEnd) {
      setError("Ngày bắt đầu phải trước hoặc trùng ngày kết thúc."); setItems([]); setTotal(0); return;
    }
    historyApi.list({
      scan_type: scanType || undefined,
      result_label: resultLabel || undefined,
      keyword: appliedKeyword || undefined,
      start_date: appliedStart ? new Date(`${appliedStart}T00:00:00`).toISOString() : undefined,
      end_date: appliedEnd ? new Date(`${appliedEnd}T23:59:59.999`).toISOString() : undefined,
      page,
      page_size: PAGE_SIZE,
    }).then(({ data }) => {
      if (request !== requestId.current) return;
      const lastPage = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
      if (data.items.length === 0 && page > lastPage) {
        updateFilters({ page: lastPage === 1 ? "" : String(lastPage) }, true);
        return;
      }
      setItems(data.items);
      setTotal(data.total);
    }).catch(e => {
      if (request === requestId.current) { setError(errorMessage(e)); setItems([]); setTotal(0); }
    });
    return () => { requestId.current++; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scanType, resultLabel, appliedKeyword, appliedStart, appliedEnd, page, reload]);

  async function handleDelete(id: string) {
    if (deleting || !window.confirm("Xóa lượt quét này cùng phản hồi liên quan? Thao tác này không thể hoàn tác.")) return;
    setDeleting(id);
    try { await historyApi.remove(id); setReload(previous => previous + 1); }
    catch (e) { setError(errorMessage(e)); }
    finally { setDeleting(null); }
  }

  async function deleteSelected() {
    if (deleting || !selected.size || !window.confirm(`Xóa ${selected.size} lượt quét đã chọn cùng phản hồi liên quan? Thao tác này không thể hoàn tác.`)) return;
    setDeleting("bulk");
    try { await historyApi.bulkRemove([...selected]); setReload(previous => previous + 1); }
    catch (e) { setError(errorMessage(e)); }
    finally { setDeleting(null); }
  }

  function toggleSelection(id: string) {
    setSelected(previous => { const next = new Set(previous); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  }

  return (
    <div className="p-8 max-w-5xl">
      <PageHeader
        icon={<History size={18} className="text-cyan" />}
        title="Lịch sử quét cá nhân"
        subtitle={`Có ${total.toLocaleString()} lượt quét`}
      />

      <div className="flex gap-2 mb-3 flex-wrap">
        <input
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && applySearch()}
          placeholder="Tìm theo URL / nội dung email..."
          aria-label="Tìm trong lịch sử quét"
          className="input-field max-w-xs"
        />
        <select aria-label="Loại lượt quét" value={scanType} onChange={(e) => updateFilters({ type: e.target.value, page: "" })} className="input-field w-auto">
          <option value="">Tất cả loại</option>
          <option value="url">URL</option>
          <option value="email">Email</option>
        </select>
        <select
          value={resultLabel}
          aria-label="Kết luận quét"
          onChange={(e) => updateFilters({ verdict: e.target.value, page: "" })}
          className="input-field w-auto"
        >
          <option value="">Tất cả kết luận</option>
          <option value="phishing">Lừa đảo</option>
          <option value="malicious">Email độc hại</option>
          <option value="suspicious">Đáng ngờ</option>
          <option value="safe">An toàn</option>
        </select>
        <button onClick={applySearch} className="btn-secondary">
          Tìm kiếm
        </button>
      </div>

      <div className="flex flex-wrap items-end gap-3 mb-5">
        <label className="text-xs text-ink-dim">Từ ngày<input aria-label="Từ ngày" className="input-field block mt-1" type="date" value={startDate} max={endDate || undefined} onChange={e => setStartDate(e.target.value)} /></label>
        <label className="text-xs text-ink-dim">Đến ngày<input aria-label="Đến ngày" className="input-field block mt-1" type="date" value={endDate} min={startDate || undefined} onChange={e => setEndDate(e.target.value)} /></label>
        <button className="btn-secondary" onClick={applySearch}>Áp dụng ngày</button>
        {hasFilters && <button className="btn-secondary" onClick={() => { setParams({}); setKeyword(""); setStartDate(""); setEndDate(""); }}>Xóa bộ lọc</button>}
        <span className="text-xs text-ink-dim pb-3">Ngày giờ theo múi giờ địa phương của bạn.</span>
      </div>

      {error && <RequestError message={error} retry={() => setReload(previous => previous + 1)} />}
      {!!items?.length && <div className="flex items-center justify-between flex-wrap gap-3 mb-3">
        <label className="inline-flex items-center gap-2 text-xs text-ink-dim"><input type="checkbox" aria-label="Chọn tất cả lượt quét trên trang này" disabled={deleting !== null} checked={items.length > 0 && items.every(item => selected.has(item.id))} onChange={e => setSelected(e.target.checked ? new Set(items.map(item => item.id)) : new Set())} />Chọn trang này <span>({selected.size} đã chọn)</span></label>
        <button type="button" className="btn-secondary !text-danger !py-2 text-xs" disabled={deleting !== null || selected.size === 0} onClick={deleteSelected}><Trash2 size={14} />Xóa mục đã chọn</button>
      </div>}
      <div className="panel divide-y divide-edge">
        {items === null && (
          <div className="p-5">
            <LoadingSpinner label="Đang tải lịch sử..." />
          </div>
        )}
        {!error && items?.length === 0 && (
          <EmptyState icon={<History size={28} />} title="Không có lượt quét phù hợp" hint="Hãy xóa bộ lọc hoặc tạo lượt quét mới từ thanh điều hướng." />
        )}
        {items?.map((item) => (
          <div key={item.id} className="p-4 flex items-center gap-4 hover:bg-surface2/60 transition-colors group">
            <input type="checkbox" className="shrink-0" aria-label={`Select scan ${item.id}`} checked={selected.has(item.id)} disabled={deleting !== null} onChange={() => toggleSelection(item.id)} />
            <Link to={`/scan/${item.id}`} state={{ from: returnTo }} className="flex items-center gap-4 flex-1 min-w-0">
            <ResultPill label={item.result_label} modelVersion={item.model_version} />
            <div className="flex-1 min-w-0">
              <div className="text-sm font-mono text-ink truncate">{item.input_preview}</div>
              <div className="text-xs text-ink-dim mt-0.5">
                {new Date(item.created_at).toLocaleString("vi-VN")} · {item.scan_type === "url" ? "URL" : "Email"} · {item.model_version?.startsWith("mock-") ? "quy tắc demo" : ({ ml: "Mô hình", cache: "Bộ nhớ đệm", threat_feed: "Nguồn dữ liệu cũ" } as Record<string, string>)[item.detection_method] ?? item.detection_method} ·{" "}
                {item.processing_time_ms}ms
              </div>
              {item.model_version && <div className="text-[11px] text-ink-dim font-mono truncate mt-1">{item.model_version}</div>}
            </div>
            </Link>
            <button
              disabled={deleting !== null}
              onClick={(e) => {
                e.preventDefault();
                handleDelete(item.id);
              }}
              className="text-ink-dim hover:text-danger transition-colors p-1.5"
              aria-label="Xóa lượt quét"
            >
              <Trash2 size={15} />
            </button>
            <ChevronRight size={15} className="text-ink-dim/50 group-hover:text-cyan transition-colors" />
          </div>
        ))}
      </div>

      {items && items.length > 0 && (
        <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPageChange={(p) => updateFilters({ page: p === 1 ? "" : String(p) })} />
      )}
    </div>
  );
}
