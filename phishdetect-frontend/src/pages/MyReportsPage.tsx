import { errorMessage } from "../api/errors";
import { RequestError } from "../components/RequestError";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, RefreshCw } from "lucide-react";
import { feedbackApi } from "../api";
import type { FeedbackItem, FeedbackStatus } from "../types";
import { LoadingSpinner, PageHeader, EmptyState } from "../components/ui";

const STATUS_STYLE: Record<FeedbackStatus, string> = {
  new: "bg-warning/15 text-warning",
  reviewed: "bg-cyan/15 text-cyan",
  resolved: "bg-safe/15 text-safe",
};

export function MyReportsPage() {
  const [error, setError] = useState<string | null>(null);
  const [items, setItems] = useState<FeedbackItem[] | null>(null);
  const requestId = useRef(0);

  function load() {
    const request = ++requestId.current;
    setError(null); setItems(null);
    feedbackApi.mine().then(({ data }) => { if (request === requestId.current) setItems(data); }).catch((e) => {
      if (request === requestId.current) { setError(errorMessage(e)); setItems([]); }
    });
  }
  useEffect(() => { load(); return () => { requestId.current++; }; }, []);

  return (
    <div className="p-8 max-w-3xl">
      <PageHeader icon={<FileText size={18} className="text-cyan" />} title="Phản hồi của tôi" subtitle="Theo dõi trạng thái xem xét phản hồi về các lượt quét." />
      <div className="mb-5 flex justify-end"><button className="btn-secondary text-xs" disabled={items === null} onClick={load}><RefreshCw size={14} />Làm mới phản hồi</button></div>

      {error && <RequestError message={error} retry={load} />}
      {items === null && <LoadingSpinner label="Đang tải phản hồi..." />}
      {!error && items?.length === 0 && (
        <EmptyState
          icon={<FileText size={26} />}
          title="Chưa có phản hồi nào"
          hint={'Trong kết quả quét, chọn “Báo cáo cảnh báo nhầm/bỏ sót mối đe dọa” nếu bạn cho rằng kết luận chưa chính xác.'}
        />
      )}

      <div className="space-y-3">
        {items?.map((f) => (
          <div key={f.id} className="panel p-4">
            <div className="flex items-center justify-between flex-wrap gap-2 mb-2">
              <span className={`pill ${STATUS_STYLE[f.status]}`}>{{ new: "Mới", reviewed: "Đã xem xét", resolved: "Đã xử lý" }[f.status]}</span>
              <span className="text-xs text-ink-dim">{new Date(f.created_at).toLocaleString("vi-VN")}</span>
            </div>
            <div className="text-sm text-ink mb-1 flex flex-wrap items-center gap-2">
              <span>{f.feedback_type === "false_positive" ? "Cảnh báo nhầm" : "Bỏ sót mối đe dọa"}</span>
              <Link to={`/scan/${f.scan_id}`} state={{ from: "/reports" }} className="text-xs text-cyan hover:underline ml-auto">
                Xem lượt quét →
              </Link>
            </div>
            {f.comment && <p className="text-sm text-ink-dim mb-2 whitespace-pre-wrap [overflow-wrap:anywhere]">{f.comment}</p>}
            {f.resolution_note && (
              <div className="bg-safe/10 border border-safe/20 rounded-md p-3 text-sm text-safe mt-2 whitespace-pre-wrap [overflow-wrap:anywhere]">
                <span className="font-semibold">Ghi chú xử lý: </span>
                {f.resolution_note}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
