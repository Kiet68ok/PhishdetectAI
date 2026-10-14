import { errorMessage } from "../api/errors";
import { useEffect, useState } from "react";
import { Link, useParams, useLocation } from "react-router-dom";
import { ArrowLeft, SearchX } from "lucide-react";
import { scanApi } from "../api";
import type { ScanResult } from "../types";
import { ScanResultPanel } from "../components/ScanResultPanel";
import { LoadingSpinner, PageHeader } from "../components/ui";

export function ScanDetailPage() {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const from = location.state?.from;
  const back = typeof from === "string" && (from.startsWith("/admin?") || from === "/history" || from.startsWith("/history?") || from === "/reports") ? from : "/history";
  const [result, setResult] = useState<ScanResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!id) return;
    let active = true;
    setResult(null);
    setError(null);
    scanApi
      .getScan(id)
      .then(({ data }) => { if (active) setResult(data); })
      .catch((err) => { if (active) setError(errorMessage(err, "Không tìm thấy lượt quét hoặc bạn không có quyền truy cập.")); });
    return () => { active = false; };
  }, [id, retry]);

  return (
    <div className="p-8 max-w-6xl scan-detail-page">
      <Link to={back} className="inline-flex items-center gap-1.5 text-xs text-ink-dim hover:text-cyan transition-colors mb-5">
        <ArrowLeft size={13} /> {back.startsWith("/history") ? "Quay lại lịch sử quét" : back === "/reports" ? "Quay lại phản hồi của tôi" : "Quay lại trang quản trị"}
      </Link>

      <PageHeader
        icon={<SearchX size={18} className="text-cyan" />}
        title="Chi tiết lượt quét"
        subtitle={id ? <span className="font-mono">Mã lượt quét: {id}</span> : undefined}
      />

      {!result && !error && (
        <div className="panel p-8">
          <LoadingSpinner label="Đang tải bản ghi quét..." />
        </div>
      )}
      {error && (
        <div className="panel p-8 text-center">
          <p role="alert" className="text-sm text-danger">{error}</p>
          <button className="btn-secondary mt-4" onClick={() => setRetry(n => n + 1)}>Thử lại</button>
        </div>
      )}
      {result && <ScanResultPanel key={result.scan_id} result={result} />}
    </div>
  );
}
