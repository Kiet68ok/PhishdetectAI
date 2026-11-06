const ITEMS = [
  { tag: "[HỆ THỐNG]", text: "Theo dõi trạng thái sẵn sàng của dịch vụ qua chỉ báo trên thanh điều hướng.", tone: "text-safe" },
  { tag: "[URL]", text: "Mỗi kết quả URL cho biết phương pháp phân tích và các dấu hiệu được ghi nhận.", tone: "text-cyan" },
  { tag: "[EMAIL]", text: "Kết quả email hiển thị kết luận cùng thông tin giải thích khi mô hình cung cấp.", tone: "text-violet" },
  { tag: "[CACHE]", text: "URL lặp lại có thể dùng kết quả trong bộ nhớ đệm; phương pháp trả về luôn được hiển thị trong kết quả.", tone: "text-cyan" },
  { tag: "[QUY TRÌNH]", text: "Gửi nội dung → phân tích → xem kết luận và các dấu hiệu cần lưu ý.", tone: "text-violet" },
  { tag: "[LƯU Ý]", text: "Kết quả là tín hiệu hỗ trợ đánh giá, cần được xác minh trước khi hành động.", tone: "text-warning" },
];

function TickerItems() {
  return <>{ITEMS.map((item) => <span key={item.tag} className={item.tone}><b>{item.tag}</b> {item.text}</span>)}</>;
}

export function ThreatTicker() {
  return (
    <section className="threat-ticker" aria-label="Thông tin phân tích PhishDetect" tabIndex={0}>
      <span className="ticker-label"><span className="ticker-live-dot" />Thông tin phân tích</span>
      <div className="ticker-track">
        <div className="ticker-marquee">
          <span><TickerItems /></span>
          <span aria-hidden="true"><TickerItems /></span>
        </div>
      </div>
    </section>
  );
}
