import type { User } from "../types";

// Presentation only: never change the username or identity stored by the backend.
export function userDisplayName(user: User): string {
  if (user.has_password === false && /^google_[a-f0-9]{32}$/.test(user.username)) {
    return user.email.split("@")[0] || "Tài khoản Google";
  }
  return user.username;
}
