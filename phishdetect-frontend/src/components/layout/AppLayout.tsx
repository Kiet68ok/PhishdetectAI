import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate, Link } from "react-router-dom";
import { LayoutDashboard, Globe, Mail, History, FileText, ShieldAlert, LogOut, ShieldCheck, LogIn, Puzzle } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { apiClient } from "../../api/client";
import { RoleBadge } from "../ui";
import { ThreatTicker } from "./ThreatTicker";
import { userDisplayName } from "../../api/user-display";

// Hỏi /health định kỳ (giống setInterval trong Node). Khi đang offline thì hỏi dày hơn
// (5 giây) để bật lại backend là giao diện tự nhận ra, không cần F5.
function useApiHealth() {
  const [online, setOnline] = useState<boolean | null>(null);
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function ping() {
      let ok = false;
      try { await apiClient.get("/health", { timeout: 4000 }); ok = true; } catch { ok = false; }
      if (cancelled) return;
      setOnline(ok);
      timer = setTimeout(ping, ok ? 30000 : 5000);
    }
    ping();
    return () => { cancelled = true; clearTimeout(timer); };
  }, []);
  return online;
}

export function AppLayout() {
  const { user, logout } = useAuth();
  const displayName = user ? userDisplayName(user) : "";
  const navigate = useNavigate();
  const online = useApiHealth();
  async function handleLogout() { await logout(); navigate("/login"); }
  return <div className="app-shell">
    <header className="app-topbar">
      <Link to="/" className="brand"><span className="brand-icon"><ShieldCheck size={24} /></span><span><strong>PhishDetect <span className="brand-ai-badge">AI</span></strong><small>Phát hiện dấu hiệu lừa đảo trực tuyến</small></span></Link>
      <nav className="header-nav" aria-label="Điều hướng chính">
        <NavLink to="/" end><LayoutDashboard size={16} /><span>Tổng quan</span></NavLink>
        <NavLink to="/url-scan"><Globe size={16} /><span>Quét URL</span></NavLink>
        <NavLink to="/email-scan"><Mail size={16} /><span>Quét email</span></NavLink>
        {user && <NavLink to="/history"><History size={16} /><span>Lịch sử</span></NavLink>}
        {user && <NavLink to="/reports"><FileText size={16} /><span>Phản hồi</span></NavLink>}
        <NavLink to="/extension"><Puzzle size={16} /><span>Tiện ích</span></NavLink>
        {user?.role === "admin" && <NavLink to="/admin"><ShieldAlert size={16} /><span>Quản trị</span></NavLink>}
      </nav>
      <div className="connection-status" title={online === true ? "Dịch vụ PhishDetect sẵn sàng" : online === false ? "Dịch vụ phân tích tạm thời không khả dụng" : "Đang kiểm tra kết nối dịch vụ"}>
        <span className={`status-dot ${online === null ? "pending" : online ? "online" : "offline"}`} />
        {online === null ? "Đang kiểm tra" : online ? "Dịch vụ sẵn sàng" : "Dịch vụ tạm thời gián đoạn"}
      </div>
      <div className="header-account flex items-center gap-4">
        <div className="hidden sm:block"><RoleBadge role={user?.role ?? "guest"} prefix="Vai trò:" /></div>
        {user ? <><Link to="/profile" aria-label="Hồ sơ của tôi" className="account-profile"><span className="account-avatar">{displayName.slice(0, 2).toUpperCase()}</span><span className="account-name"><strong>{displayName}</strong><small>{user.role === "admin" ? "Không gian quản trị" : "Không gian cá nhân"}</small></span></Link><button onClick={handleLogout} aria-label="Đăng xuất" className="header-logout"><LogOut size={17} /><span>Đăng xuất</span></button></> : <Link to="/login" className="btn-secondary !py-2 !px-4"><LogIn size={15} />Đăng nhập</Link>}
      </div>
    </header>
    <div className="app-body">
      <ThreatTicker />
      {online === false && <div role="alert" className="service-alert">Dịch vụ phân tích đang tạm thời không khả dụng. Trang sẽ tự thử kết nối lại.</div>}
      <main className="page-content"><Outlet /></main>
      <footer className="app-footer">
        <div className="footer-grid">
          <div className="footer-brand"><strong>PhishDetect <span>AI</span></strong><p>Phân tích URL và email để hỗ trợ bạn nhận biết các dấu hiệu cần xác minh trước khi hành động.</p></div>
          <div><h2>Phân tích</h2><Link to="/url-scan">Quét URL</Link><Link to="/email-scan">Quét email</Link><Link to="/extension">Tiện ích trình duyệt</Link></div>
          <div><h2>Tài khoản</h2>{user ? <><Link to="/history">Lịch sử quét</Link><Link to="/reports">Phản hồi của tôi</Link><Link to="/profile">Hồ sơ</Link></> : <><Link to="/login">Đăng nhập</Link><Link to="/register">Tạo tài khoản</Link></>}</div>
        </div>
        <div className="footer-signature">PHISHDETECT <span>AI</span></div>
      </footer>
    </div>
  </div>;
}
