import { Link } from "react-router-dom";
import { ArrowUpRight, Check, FolderOpen, Globe2, MousePointerClick, Puzzle, ShieldCheck } from "lucide-react";
import { PageHeader } from "../components/ui";

export function ExtensionPage() {
  return <div className="p-4 sm:p-8 max-w-6xl mx-auto space-y-6">
    <PageHeader icon={<Puzzle size={18} />} title="Tiện ích trình duyệt" subtitle="Tự động kiểm tra URL và email Gmail với Chrome hoặc Edge" />
    <section className="panel overflow-hidden grid lg:grid-cols-2">
      <div className="p-6 sm:p-9 space-y-5">
        <span className="pill bg-cyan/10 text-cyan">Manifest V3 · Cài đặt cục bộ</span>
        <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight leading-tight">Tự động cảnh báo.<br /><span className="text-cyan">Bạn luôn kiểm soát quyền truy cập.</span></h2>
        <p className="text-ink-dim leading-relaxed">Tùy chọn tự động quét URL khi điều hướng và email Gmail đang mở. Mỗi tính năng tắt mặc định, cần bật riêng và xin quyền truy cập trong Chrome.</p>
        <div className="flex flex-wrap gap-2 text-xs text-ink-dim">{["Chrome và Edge", "Bật/tắt riêng URL và Gmail", "Không tự động chặn"].map(text => <span className="flex items-center gap-1.5 rounded-full border border-edge px-3 py-2" key={text}><Check size={13} className="text-safe" />{text}</span>)}</div>
        <a href="#install-extension" className="btn-primary inline-flex items-center gap-2">Cài đặt cục bộ <ArrowUpRight size={17} /></a>
      </div>
      <div className="bg-cyan/5 p-6 sm:p-9 border-t lg:border-t-0 lg:border-l border-edge flex items-center justify-center">
        <div className="rounded-2xl border border-edge bg-bg shadow-2xl w-full max-w-sm p-6 space-y-5" aria-label="Hình minh họa tiện ích; không hiển thị kết quả dự đoán">
          <div className="flex items-center gap-3"><span className="p-2.5 rounded-xl bg-cyan/10 text-cyan"><ShieldCheck size={23} /></span><div><h3 className="font-semibold">PhishDetect</h3><p className="text-[10px] tracking-widest text-ink-dim mt-1">KIỂM TRA TRANG NÀY</p></div><Puzzle size={19} className="ml-auto text-ink-dim" /></div>
          <div><p className="text-xs text-ink-dim mb-2">Tự động kiểm tra</p><div className="rounded-lg bg-surface2 border border-edge p-3 text-sm font-mono break-all">URL hiện tại · Gmail đang mở (tùy chọn)</div></div>
          <div className="rounded-lg bg-cyan/10 border border-cyan/20 text-cyan p-3 flex justify-between items-center text-sm font-semibold"><span>Cho phép quét URL / Gmail</span><ArrowUpRight size={18} /></div>
          <p className="text-xs text-ink-dim leading-relaxed">Bật riêng trong popup. Auto Email gửi nội dung email đang mở đến backend/C3 sau khi xác nhận.</p>
          <div className="border-t border-edge pt-3 flex items-center gap-2 text-xs text-safe"><MousePointerClick size={15} />Tùy chọn · Không tự động chặn</div>
        </div>
      </div>
    </section>
    <section id="install-extension" className="panel p-6 sm:p-8 space-y-6 scroll-mt-5">
      <div><span className="eyebrow">CÀI ĐẶT / KHOẢNG 2 PHÚT</span><h2 className="text-xl font-semibold mt-2">Tải tiện ích từ thư mục dự án</h2><p className="text-sm text-ink-dim mt-2">Trước tiên, hãy khởi động Docker stack ở thư mục gốc hoặc backend PhishDetect cùng dịch vụ mô hình đã cấu hình. Mã nguồn tiện ích có trong dự án nhưng chưa được phát hành trên cửa hàng trình duyệt.</p></div>
      <ol className="space-y-5">{[
        { title: "Mở trang quản lý tiện ích của trình duyệt", text: <>Nhập <code className="text-cyan">chrome://extensions</code> trong Chrome hoặc <code className="text-cyan">edge://extensions</code> trong Edge, sau đó bật <strong>Chế độ nhà phát triển</strong>.</> },
        { title: "Chọn Tải tiện ích đã giải nén", text: <>Chọn thư mục <code className="text-cyan">phishdetect-extension</code> trong dự án, nơi có tệp <code>manifest.json</code>. Thư mục này nằm cạnh các thư mục frontend và backend.</> },
        { title: "Bật tự động quét theo quyền muốn cấp", text: <>Mở popup, bật <strong>Auto URL Scan</strong> để theo dõi trang HTTP/HTTPS, hoặc bật <strong>Auto Email Scan</strong> để phân tích email Gmail đang mở. Cả hai đều tắt mặc định và có thể tắt bất kỳ lúc nào.</> },
        { title: "Đọc lưu ý quyền riêng tư trước khi bật Gmail", text: <>Email đang mở sẽ được gửi tới API PhishDetect/C3 và nội dung được lưu theo chính sách backend. Tiện ích không quét inbox, email chưa mở hay tệp đính kèm; không bật nếu bạn chưa đồng ý.</> },
        { title: "Điều chỉnh kết nối cục bộ nếu cần", text: <>API và website mặc định của Docker stack là <code className="text-cyan">http://127.0.0.1:18000</code>. Nếu chạy riêng các dịch vụ, hãy cấu hình đúng địa chỉ API và origin website trong phần Connection settings của popup.</> },
      ].map((step, i) => <li key={step.title} className="flex gap-4"><span className="shrink-0 w-8 h-8 rounded-full border border-cyan/30 bg-cyan/10 grid place-items-center text-cyan text-sm font-semibold">{i + 1}</span><div className="min-w-0"><h3 className="font-semibold text-sm">{step.title}</h3><p className="text-sm text-ink-dim leading-relaxed mt-1 break-words">{step.text}</p></div></li>)}</ol>
      <p className="flex items-center gap-2 text-xs text-ink-dim border-t border-edge pt-4"><FolderOpen size={16} className="shrink-0" />Hướng dẫn cài đặt và quyền riêng tư đầy đủ: phishdetect-extension/README.md</p>
    </section>
    <div className="grid md:grid-cols-2 gap-5">
      <section className="panel p-6 space-y-3"><ShieldCheck size={23} className="text-safe" /><h2 className="font-semibold">Quyền là tùy chọn riêng</h2><p className="text-sm text-ink-dim leading-relaxed">Auto URL loại bỏ query/fragment và bỏ qua đường dẫn trông như chứa token. Chrome yêu cầu quyền theo dõi URL HTTP/HTTPS khi bật. Auto Email chỉ hoạt động trên Gmail Web và chỉ đọc thư đang mở sau khi bạn xác nhận.</p><p className="text-xs text-ink-dim leading-relaxed">Kết quả guest có link chia sẻ read-only hết hạn sau 15 phút; bản chia sẻ không hiển thị URL đầy đủ hay nội dung email.</p></section>
      <section className="panel p-6 space-y-3"><Globe2 size={23} className="text-cyan" /><h2 className="font-semibold">Một dịch vụ, nguồn gốc rõ ràng</h2><p className="text-sm text-ink-dim leading-relaxed">Popup gọi API URL của PhishDetect và hiển thị phương pháp phân tích. Tiện ích không thay đổi mô hình ATTT, huấn luyện lại trọng số hoặc áp dụng độ chính xác được báo cáo của mô hình email cho URL độc lập.</p><Link to="/url-scan" className="text-sm text-cyan inline-flex items-center gap-2">Mở công cụ quét URL trên web <ArrowUpRight size={15} /></Link></section>
    </div>
  </div>;
}
