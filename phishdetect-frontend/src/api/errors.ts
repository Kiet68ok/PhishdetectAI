import axios from "axios";

export function errorMessage(error: unknown, fallback = "Đã xảy ra lỗi. Vui lòng thử lại."): string {
  if (!axios.isAxiosError(error)) return fallback;
  if (!error.response) return "Không thể kết nối đến máy chủ. Hãy kiểm tra kết nối rồi thử lại.";
  if (error.response.status === 429) return "Bạn đã gửi quá nhiều yêu cầu quét. Vui lòng đợi một phút rồi thử lại.";
  const detail = error.response.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg ?? "Dữ liệu không hợp lệ").join(". ");
  if (error.response.status >= 500) return "Dịch vụ API hiện không khả dụng hoặc đã xảy ra lỗi. Với môi trường chạy cục bộ, hãy khởi động backend FastAPI rồi thử lại.";
  return fallback;
}
