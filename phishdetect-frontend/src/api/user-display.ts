import type { User } from "../types";

/**
 * Google-only accounts receive an internal, collision-resistant username.
 * Keep that implementation detail out of the header while retaining the
 * chosen username for password-based accounts.
 */
export function userDisplayName(user: Pick<User, "email" | "username">): string {
  const username = user.username.trim();
  if (username && !username.startsWith("google_")) return username;

  const emailLocalPart = user.email.trim().split("@", 1)[0];
  return emailLocalPart || user.email;
}
