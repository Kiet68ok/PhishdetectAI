import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate, Link } from "react-router-dom";
import { LayoutDashboard, Globe, Mail, History, FileText, ShieldAlert, LogOut, ShieldCheck, UserCircle, LogIn, Puzzle, ArrowUpRight, Search } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { apiClient } from "../../api/client";
import { RoleBadge } from "../ui";
import { ThreatTicker } from "./ThreatTicker";

const sidebarItems = [
  { to: "/", label: "Tổng quan", icon: LayoutDashboard, end: true },
  { to: "/url-scan", label: "Quét URL", icon: Globe },
  { to: "/email-scan", label: "Quét email", icon: Mail },
  { to: "/history", label: "Lịch sử quét", authOnly: true, icon: History },
  { to: "/reports", label: "Phản hồi của tôi", authOnly: true, icon: FileText },
  { to: "/extension", label: "Tiện ích", icon: Puzzle, badge: "CỤC BỘ" },
];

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
  const navigate = useNavigate();
  const online = useApiHealth();
  async function handleLogout() { await logout(); navigate("/login"); }
  return <div className="app-shell">
    <header className="app-topbar">
      <Link to="/" className="brand"><span className="brand-icon"><ShieldCheck size={24} /></span><span><strong>PhishDetect <span className="text-cyan">AI</span><span className="brand-version">RESEARCH</span></strong><small>Explainable URL & email analysis</small></span></Link>
      <nav className="header-nav" aria-label="Điều hướng nhanh">
        <NavLink to="/url-scan"><Search size={16} />Quét URL</NavLink>
        <NavLink to="/email-scan"><Mail size={16} />Email</NavLink>
        {user && <NavLink to="/history"><History size={16} />Lịch sử</NavLink>}
        {user?.role === "admin" && <NavLink to="/admin"><ShieldCheck size={16} />Quản trị</NavLink>}
      </nav>
      {/* /health kiểm tra cả PostgreSQL và Redis, nên "DB + Redis ready" là trạng thái thật */}
      <div className="connection-status">
        <span className={`status-dot ${online === null ? "pending" : online ? "online" : "offline"}`} />
        {online === null ? "Đang kết nối…" : online ? <>API: Đang hoạt động <span className="status-sep">•</span> <span className="text-cyan">Cơ sở dữ liệu + Redis sẵn sàng</span></> : "API: Ngoại tuyến"}
      </div>
      <div className="header-account flex items-center gap-4">
        <div className="hidden sm:block"><RoleBadge role={user?.role ?? "guest"} prefix="Vai trò:" /></div>
        {user ? <><Link to="/profile" aria-label="Hồ sơ của tôi" className="flex items-center gap-3"><span className="account-avatar">{user.username.slice(0, 2).toUpperCase()}</span><span className="hidden min-[1600px]:block whitespace-nowrap"><strong className="block text-sm max-w-44 truncate">{user.username}</strong><small className="text-xs text-ink-dim">{user.role === "admin" ? "Không gian quản trị" : "Không gian cá nhân"}</small></span></Link><button onClick={handleLogout} aria-label="Đăng xuất" className="md:hidden text-ink-dim p-2"><LogOut size={18} /></button></> : <Link to="/login" className="btn-secondary !py-2 !px-4"><LogIn size={15} />Đăng nhập</Link>}
      </div>
    </header>
    <aside className="app-sidebar">
      <div className="nav-caption">ĐIỀU HƯỚNG</div>
      <nav aria-label="Điều hướng chính">
        {sidebarItems.filter((item) => !item.authOnly || user).map(({ to, label, icon: Icon, end, badge }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}><Icon size={18} strokeWidth={1.7} /><span>{label}</span>{badge && <span className="nav-badge">{badge}</span>}</NavLink>)}
        {user?.role === "admin" && <NavLink to="/admin" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}><ShieldAlert size={18} strokeWidth={1.7} /><span>Quản trị hệ thống</span><span className="nav-badge danger">ADMIN</span></NavLink>}
      </nav>
      <div className="sidebar-bottom">
        <div className="sidebar-note">
          <strong>Công cụ phân tích</strong>
          <Link to="/url-scan" className="text-cyan">URL · Kiểm tra dịch vụ phân tích</Link><br /><Link to="/email-scan" className="text-cyan">Email · Kiểm tra kết nối C3</Link>
          {user && <><br />Người dùng: <span className="text-ink">{user.username}</span> ({user.role === "admin" ? "Quản trị viên" : "Người dùng"})</>}
        </div>
        {user ? <><NavLink to="/profile" className="nav-link"><UserCircle size={18} />Tài khoản của tôi</NavLink><button onClick={handleLogout} className="nav-link w-full"><LogOut size={18} />Đăng xuất</button></> : <Link to="/register" className="nav-link"><UserCircle size={18} />Tạo tài khoản<ArrowUpRight size={14} className="ml-auto" /></Link>}
        <div className="sidebar-footer">PIT490 · Bản thử nghiệm nghiên cứu</div>
      </div>
    </aside>
    <div className="app-body">
      <ThreatTicker />
      {online === false && <div role="alert" className="mx-9 mt-4 max-md:mx-4 rounded-xl px-5 py-3 text-sm text-danger bg-danger/10 border border-danger/30">Dịch vụ quét hiện không khả dụng. Hãy khởi động backend (uvicorn); trang sẽ tự kết nối lại.</div>}
      <main className="page-content"><Outlet /></main>
    </div>
  </div>;
}
