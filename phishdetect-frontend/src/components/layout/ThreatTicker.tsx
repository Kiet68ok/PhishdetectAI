// Dòng thông báo chạy ngang dưới header (giống "LIVE THREAT RADAR" trong ảnh mẫu).
// Nội dung chỉ mô tả đúng những gì hệ thống đang làm — không bịa cảnh báo giả.
const ITEMS = [
  { tag: "[URL]", text: "Mỗi kết quả URL cho biết phương pháp phân tích và mô hình được sử dụng.", tone: "text-cyan" },
  { tag: "[EMAIL]", text: "Phân tích email bằng C3-Phish cần kết nối tới dịch vụ mô hình.", tone: "text-violet" },
  { tag: "[URL MODEL]", text: "Phân tích URL độc lập sử dụng kênh C3 XGBoost và TreeSHAP.", tone: "text-cyan" },
  { tag: "[CACHE]", text: "Các lượt quét URL lặp lại có thể dùng kết quả trong Redis cache.", tone: "text-cyan" },
  { tag: "[WORKFLOW]", text: "Quét URL → Phân tích email → Giải thích → Phản hồi.", tone: "text-violet" },
];

function TickerItems() {
  return <>{ITEMS.map((item) => <span key={item.tag} className={item.tone}>{item.tag} {item.text}</span>)}</>;
}

export function ThreatTicker() {
  return (
    <div className="demo-notice">
      <span className="notice-label"><span className="live-dot" />BẢN THỬ NGHIỆM NGHIÊN CỨU</span>
      <div className="notice-track">
        {/* Nội dung lặp 2 lần để animation chạy vòng liền mạch; bản thứ 2 ẩn với trình đọc màn hình */}
        <div className="notice-marquee">
          <span><TickerItems /></span>
          <span aria-hidden="true"><TickerItems /></span>
        </div>
      </div>
    </div>
  );
}
