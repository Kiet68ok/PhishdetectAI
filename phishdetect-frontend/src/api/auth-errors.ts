import axios from "axios";

export function retryAfterSeconds(value: unknown, serverDate?: unknown): number {
  if (typeof value !== "string" && typeof value !== "number") return 0;
  const header = String(value).trim();
  if (!header) return 0;
  if (/^\d+(?:\.\d+)?$/.test(header)) {
    const seconds = Math.ceil(Number(header));
    return Number.isSafeInteger(seconds) ? seconds : 0;
  }
  // An HTTP-date is relative to the response Date when available, avoiding a
  // wrong countdown when the browser clock differs from the server clock.
  if (!/^[A-Za-z]/.test(header)) return 0;
  const target = Date.parse(header);
  const responseTime = typeof serverDate === "string" ? Date.parse(serverDate) : NaN;
  const seconds = Math.ceil((target - (Number.isFinite(responseTime) ? responseTime : Date.now())) / 1000);
  return Number.isSafeInteger(seconds) && seconds > 0 ? seconds : 0;
}

export function authError(error: unknown, fallback: string): { message: string; retryAfter: number } {
  if (!axios.isAxiosError(error)) return { message: fallback, retryAfter: 0 };
  const retryAfter = retryAfterSeconds(error.response?.headers["retry-after"], error.response?.headers["date"]);
  if (!error.response) return { message: "Chưa kết nối được máy chủ. Vui lòng kiểm tra kết nối và thử lại.", retryAfter };
  if (error.response.status === 429) return {
    message: retryAfter > 0
      ? `Bạn đã gửi nhiều yêu cầu. Vui lòng thử lại sau ${retryAfter} giây.`
      : "Bạn đã gửi nhiều yêu cầu. Vui lòng chờ một lúc rồi thử lại.",
    retryAfter,
  };
  // A server failure is not evidence that the supplied password is wrong.
  // Keep internal diagnostics and developer-only setup advice out of auth UI.
  if (error.response.status >= 500) return { message: "Dịch vụ xác thực tạm thời không khả dụng. Vui lòng thử lại sau.", retryAfter };
  const detail = error.response.data?.detail;
  const translations: Record<string, string> = {
    "Invalid email or password": "Email hoặc mật khẩu không đúng.",
    "Account is pending": "Tài khoản chưa xác minh email. Hãy kiểm tra hộp thư hoặc gửi lại email xác minh.",
    "Account is locked": "Tài khoản đã bị khóa. Vui lòng liên hệ quản trị viên.",
    "Account is disabled": "Tài khoản đã bị vô hiệu hóa. Vui lòng liên hệ quản trị viên.",
    "Account is not active": "Tài khoản chưa hoạt động hoặc đã bị khóa. Vui lòng liên hệ quản trị viên.",
    "Current password is incorrect": "Mật khẩu hiện tại không đúng.",
    "Not authenticated": "Bạn cần đăng nhập để tiếp tục.",
    "Session expired. Please sign in again.": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
    "Email is already registered": "Email đã được đăng ký. Bạn có thể đăng nhập hoặc gửi lại email xác minh.",
    "Username is already taken": "Tên người dùng đã được sử dụng. Hãy chọn tên khác.",
    "Email or username is already registered": "Email hoặc tên người dùng đã được đăng ký.",
  };
  if (typeof detail === "string") return { message: translations[detail] ?? detail, retryAfter };
  if (error.response.status === 422) return { message: "Thông tin chưa hợp lệ. Hãy kiểm tra các ô nhập hoặc mở lại liên kết trong email.", retryAfter };
  return { message: fallback, retryAfter };
}
