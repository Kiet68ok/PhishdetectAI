import { Link } from "react-router-dom";
import type { ReactNode } from "react";
import { ShieldCheck, Database, Zap, ShieldAlert } from "lucide-react";

const PITCH = [
  { icon: Database, text: "Xem các tín hiệu trong từng kết quả quét" },
  { icon: Zap, text: "Xem lại lịch sử quét URL và email" },
  { icon: ShieldAlert, text: "Báo cáo kết quả chưa chính xác để quản trị viên xem xét" },
];

export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="auth-page min-h-screen flex">
      <div className="auth-story hidden lg:flex w-[42%] shrink-0 relative flex-col justify-between p-12 overflow-hidden  border-r border-edge">
        <div>
          <div className="flex items-center gap-2.5 mb-16">
            <div className="brand-icon">
              <ShieldCheck size={22} />
            </div>
            <span className="font-extrabold text-xl">
              PhishDetect <span className="text-cyan">AI</span>
            </span>
          </div>

          <div className="flex gap-2 mb-5">
            <span className="pill bg-cyan/10 text-cyan">Đồ án tốt nghiệp · PIT490</span>
          </div>
          <h1 className="text-5xl font-extrabold leading-tight tracking-tight mb-5">
            Nhận diện lừa đảo, <span className="text-gradient">an tâm hơn khi truy cập.</span>
          </h1>
          <p className="text-ink-dim text-base leading-relaxed max-w-md">
            Không gian phân tích URL và email. Mỗi kết quả hiển thị phương pháp phân tích, phiên bản mô hình và phần giải thích hiện có.
          </p>
        </div>

        <div className="space-y-4">
          {PITCH.map((p) => (
            <div key={p.text} className="flex items-center gap-3 text-base text-ink-dim">
              <div className="w-10 h-10 shrink-0 rounded-xl bg-cyan/10 border border-cyan/30 flex items-center justify-center">
                <p.icon size={18} className="text-cyan" />
              </div>
              {p.text}
            </div>
          ))}
        </div>
      </div>

      <div className="flex-1 flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-md">
          <div className="flex items-center gap-2.5 justify-center mb-8 lg:hidden">
            <ShieldCheck className="text-cyan" size={28} />
            <span className="font-extrabold text-xl">
              PhishDetect <span className="text-cyan">AI</span>
            </span>
          </div>
          <Link to="/" className="text-sm font-semibold text-cyan hover:underline inline-block mb-5">← Về trang tổng quan</Link>
          {children}
        </div>
      </div>
    </div>
  );
}
