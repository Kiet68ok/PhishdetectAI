import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowDown, ArrowRight, Check, ChevronDown, Chrome, Copy, Download,
  ExternalLink, FileJson, FolderOpen, Globe2, Info, Mail, Pin,
  Puzzle, Server, ShieldCheck, SlidersHorizontal,
} from "lucide-react";
import { PageHeader } from "../components/ui";
import styles from "./ExtensionPage.module.css";

const DRIVE_URL = "https://drive.google.com/drive/folders/12os58wHqxoL9E-8mbc_cJXY5QqwhsDKz";
const EXTENSIONS_ADDRESS = "chrome://extensions";

export function ExtensionPage() {
  const [copyStatus, setCopyStatus] = useState<"copied" | "error" | null>(null);

  async function copyAddress() {
    try {
      await navigator.clipboard.writeText(EXTENSIONS_ADDRESS);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("error");
    }
  }

  const steps = [
    {
      title: "Truy cập Google Drive",
      description: <>Bấm nút tải phía trên hoặc <a href={DRIVE_URL} target="_blank" rel="noopener noreferrer" className={styles.inlineLink}>mở thư mục Google Drive <ExternalLink size={13} aria-label="Mở trong tab mới" /></a> để lấy bộ cài Extension.</>,
    },
    {
      title: "Tải file Extension về máy",
      description: <>Chọn file Extension trong thư mục Drive, sau đó chọn <strong>Tải xuống (Download)</strong> và lưu vào máy tính.</>,
    },
    {
      title: "Giải nén nếu là file ZIP",
      description: <>Nhấp chuột phải vào file ZIP và chọn <strong>Giải nén tất cả (Extract All)</strong>. Giữ thư mục đã giải nén ở vị trí dễ tìm để sử dụng ở bước 6.</>,
    },
    {
      title: "Mở trang quản lý tiện ích Chrome",
      description: <>Sao chép địa chỉ dưới đây, dán vào thanh địa chỉ của Chrome và nhấn <strong>Enter</strong>.</>,
      detail: <>
        <div className={styles.addressBar}>
          <code>{EXTENSIONS_ADDRESS}</code>
          <button type="button" onClick={copyAddress} aria-label="Sao chép chrome://extensions" className={styles.copyButton}>
            {copyStatus === "copied" ? <Check size={15} /> : <Copy size={15} />}
            {copyStatus === "copied" ? "Đã sao chép" : "Sao chép"}
          </button>
        </div>
        <p className={styles.copyStatus} role="status">
          {copyStatus === "copied" ? "Đã sao chép địa chỉ. Dán vào thanh địa chỉ của Chrome để tiếp tục." : copyStatus === "error" ? "Trình duyệt chưa cho phép sao chép. Bạn có thể chọn và sao chép địa chỉ bên trên." : ""}
        </p>
      </>,
    },
    {
      title: "Bật Chế độ nhà phát triển",
      description: <>Bật công tắc <strong>Developer mode</strong> ở góc trên bên phải của trang quản lý tiện ích.</>,
    },
    {
      title: "Chọn Load unpacked và thư mục Extension",
      description: <>Bấm <strong>Tải tiện ích đã giải nén (Load unpacked)</strong>, rồi chọn đúng thư mục chứa trực tiếp tệp <code>manifest.json</code>.</>,
      detail: <div className={styles.folderHint}>
        <span><FolderOpen size={16} />Thư mục Extension đã giải nén</span>
        <span className={styles.manifestFile}><FileJson size={15} /><code>manifest.json</code></span>
      </div>,
    },
    {
      title: "Ghim Extension lên thanh công cụ",
      description: <>Bấm biểu tượng <strong>Tiện ích</strong> trên thanh công cụ Chrome, tìm <strong>PhishDetect</strong> rồi bấm biểu tượng ghim để mở nhanh khi cần. Bước này không bắt buộc.</>,
      detail: <span className={styles.optionalStep}><Pin size={13} />Tùy chọn · Thuận tiện hơn khi sử dụng</span>,
    },
  ];

  return <div className={styles.page}>
    <PageHeader icon={<Puzzle size={20} />} title="Tiện ích trình duyệt" subtitle="Tải PhishDetect AI Extension và bắt đầu sử dụng trên Chrome." />

    <section className={styles.hero} aria-labelledby="extension-intro">
      <div className={styles.heroContent}>
        <div className={styles.heroBadges}>
          <span className={styles.productBadge}><Puzzle size={14} />PHISHDETECT AI EXTENSION</span>
          <span className={styles.betaBadge}>Bản thử nghiệm</span>
        </div>
        <h2 id="extension-intro">Thêm một lớp cảnh báo.<br /><span>Ngay trong trình duyệt.</span></h2>
        <p className={styles.heroDescription}>Nhận cảnh báo khi duyệt web và kiểm tra email đang mở trong Gmail. Bạn chủ động bật từng tính năng và cấp quyền trước khi sử dụng.</p>
        <div className={styles.heroActions}>
          <a href={DRIVE_URL} target="_blank" rel="noopener noreferrer" className={["btn-primary", styles.downloadButton].join(" ")}>
            <Download size={18} aria-hidden="true" /><span>Tải Extension từ Google Drive</span><ExternalLink size={15} aria-hidden="true" />
          </a>
          <a href="#install-extension" className={styles.guideLink}>Xem hướng dẫn cài đặt <ArrowDown size={15} /></a>
        </div>
        <p className={styles.downloadNote}>Mở Google Drive trong tab mới. Tải về và cài đặt thủ công theo hướng dẫn bên dưới.</p>
        <div className={styles.heroMeta}><span><Chrome size={15} />Google Chrome</span><span><SlidersHorizontal size={15} />Bạn kiểm soát quyền truy cập</span></div>
      </div>

      <figure className={styles.preview} aria-label="Minh họa tiện ích PhishDetect AI; không phải trạng thái quét thực tế">
        <div className={styles.browserFrame}>
          <div className={styles.browserToolbar} aria-hidden="true"><div className={styles.windowDots}><i /><i /><i /></div><span><Globe2 size={12} />example.com</span><Puzzle size={15} /></div>
          <div className={styles.browserBody}>
            <div className={styles.pageSkeleton} aria-hidden="true"><span /><span /><span /><div /><span /><span /></div>
            <div className={styles.extensionPreview}>
              <div className={styles.previewBrand}><span><ShieldCheck size={23} /></span><div><strong>PhishDetect <b>AI</b></strong><small>Tiện ích trình duyệt</small></div></div>
              <p className={styles.previewLabel}>CHỌN CHẾ ĐỘ KIỂM TRA</p>
              <div className={styles.previewOption}><Globe2 size={18} /><div><strong>Auto URL Scan</strong><small>Cảnh báo khi duyệt web</small></div><span className={styles.toggleOff} aria-label="Minh họa: đang tắt" /></div>
              <div className={styles.previewOption}><Mail size={18} /><div><strong>Auto Email Scan</strong><small>Kiểm tra Gmail đang mở</small></div><span className={styles.toggleOff} aria-label="Minh họa: đang tắt" /></div>
              <div className={styles.previewNotice}><ShieldCheck size={16} /><p>Chỉ quét sau khi bạn bật tính năng và cấp quyền truy cập.</p></div>
            </div>
          </div>
        </div>
        <figcaption>GIAO DIỆN MINH HỌA <span>·</span> CÁC TÍNH NĂNG TẮT MẶC ĐỊNH</figcaption>
      </figure>
    </section>

    <section className={styles.features} aria-label="Các tính năng của tiện ích">
      <article><span className={styles.featureIcon}><Globe2 size={21} /></span><div><h2>Cảnh báo URL tự động</h2><p>Hiển thị kết quả phân tích khi bạn điều hướng trang web, sau khi bật Auto URL Scan.</p></div></article>
      <article><span className={[styles.featureIcon, styles.violetIcon].join(" ")}><Mail size={21} /></span><div><h2>Kiểm tra Gmail đang mở</h2><p>Phân tích thư bạn đang đọc. Không tự quét toàn bộ hộp thư hay email chưa mở.</p></div></article>
      <article><span className={[styles.featureIcon, styles.greenIcon].join(" ")}><SlidersHorizontal size={21} /></span><div><h2>Quyền truy cập do bạn chọn</h2><p>Bật, tắt riêng URL và Gmail. Tiện ích hiển thị cảnh báo, không tự động chặn trang.</p></div></article>
    </section>

    <div className={styles.installLayout}>
      <section id="install-extension" className={styles.installGuide} aria-labelledby="install-heading">
        <div className={styles.sectionHeading}><span className={styles.eyebrow}>BẮT ĐẦU SỬ DỤNG</span><h2 id="install-heading">Cài đặt trong 7 bước</h2><p>Thực hiện lần lượt trên máy tính với trình duyệt Chrome.</p></div>
        <ol className={styles.steps}>
          {steps.map((step, index) => <li key={step.title}>
            <span className={styles.stepNumber} aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
            <div className={styles.stepContent}><h3>{step.title}</h3><p>{step.description}</p>{step.detail}</div>
          </li>)}
        </ol>
      </section>

      <aside className={styles.installAside} aria-label="Kết nối và lưu ý khi sử dụng">
        <section className={styles.setupCard} aria-labelledby="connection-heading">
          <div className={styles.setupIcon}><Server size={23} /></div>
          <span className={styles.eyebrow}>SAU KHI CÀI ĐẶT</span>
          <h2 id="connection-heading">Kết nối trước khi quét</h2>
          <p>Chức năng quét yêu cầu kết nối đến <strong>Backend PhishDetect AI</strong> đang hoạt động. Cài Extension xong chưa có nghĩa là đã sẵn sàng quét.</p>
          <div className={styles.localEndpoint}><span>Địa chỉ backend cục bộ mặc định</span><code>http://127.0.0.1:18000</code></div>
          <ul className={styles.setupChecklist}>
            <li><Check size={16} /><span>Đảm bảo backend trên máy đã được khởi động.</span></li>
            <li><Check size={16} /><span>Mở Extension, vào <strong>Connection settings</strong> và kiểm tra kết nối API.</span></li>
            <li><Check size={16} /><span>Bật <strong>Auto URL Scan</strong> hoặc <strong>Auto Email Scan</strong> rồi cấp quyền bạn muốn sử dụng.</span></li>
          </ul>
          <p className={styles.setupHelp}>Chưa có backend cục bộ? Liên hệ nhóm PhishDetect AI để được hỗ trợ thiết lập.</p>
        </section>

        <section className={styles.trialNotice} aria-labelledby="trial-heading">
          <Info size={19} /><div><h2 id="trial-heading">Lưu ý về bản thử nghiệm</h2><p>Tiện ích hỗ trợ nhận diện dấu hiệu đáng ngờ; kết quả không bảo đảm website hay email an toàn.</p><p>Khi bật quét Gmail, nội dung thư đang mở được gửi đến backend để phân tích và được lưu theo chính sách của hệ thống. Hãy cân nhắc trước khi cấp quyền.</p></div>
        </section>
      </aside>
    </div>

    <section className={styles.helpSection} aria-labelledby="extension-help">
      <div><span className={styles.eyebrow}>HỖ TRỢ CÀI ĐẶT</span><h2 id="extension-help">Bạn cần thêm hướng dẫn?</h2></div>
      <div className={styles.questions}>
        <details><summary>Không tìm thấy tệp manifest.json? <ChevronDown size={17} /></summary><p>Hãy giải nén file ZIP và kiểm tra các thư mục bên trong. Trong bước Load unpacked, chọn thư mục mà khi mở ra bạn thấy ngay tệp <code>manifest.json</code>.</p></details>
        <details><summary>Đã cài nhưng chưa quét được? <ChevronDown size={17} /></summary><p>Kiểm tra backend đã chạy và địa chỉ API trong Connection settings đã đúng. Sau đó bật tính năng quét cần dùng, chấp nhận quyền Chrome yêu cầu và tải lại trang web hoặc Gmail.</p></details>
      </div>
    </section>

    <div className={styles.webAlternative}><div><Globe2 size={20} /><p>Bạn cũng có thể kiểm tra URL trực tiếp trên website.</p></div><Link to="/url-scan">Mở công cụ quét URL <ArrowRight size={16} /></Link></div>
  </div>;
}
