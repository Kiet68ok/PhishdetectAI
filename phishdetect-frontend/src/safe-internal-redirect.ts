/**
 * Return a browser-router destination only when it remains on this origin.
 *
 * Navigation state is not a trusted URL source: a crafted history entry can
 * contain protocol-relative or backslash paths which browsers may normalize
 * into an external navigation.  We inspect the path once after decoding for
 * validation, but deliberately return the original value so query strings and
 * fragments are never decoded or rewritten.
 */
const VALIDATION_ORIGIN = "https://phishdetect.invalid";
const CONTROL_CHARACTER = /[\u0000-\u001f\u007f]/u;

export function safeInternalRedirect(value: unknown, fallback = "/"): string {
  if (typeof value !== "string" || value.length === 0 || value !== value.trim()) {
    return fallback;
  }

  const delimiter = value.search(/[?#]/u);
  const rawPath = delimiter === -1 ? value : value.slice(0, delimiter);

  // A router destination must be a root-relative path. Backslashes are
  // rejected before URL normalization because browsers treat them differently.
  if (
    !rawPath.startsWith("/") ||
    rawPath.startsWith("//") ||
    rawPath.includes("\\") ||
    CONTROL_CHARACTER.test(rawPath)
  ) {
    return fallback;
  }

  let decodedPath: string;
  try {
    decodedPath = decodeURIComponent(rawPath);
  } catch {
    // A malformed percent sequence is not a stable client-side destination.
    return fallback;
  }

  if (
    !decodedPath.startsWith("/") ||
    decodedPath !== decodedPath.trim() ||
    decodedPath.includes("\\") ||
    CONTROL_CHARACTER.test(decodedPath)
  ) {
    return fallback;
  }

  try {
    // Check both the original browser value and the once-decoded path. This
    // catches encoded protocol-relative paths without double-decoding input.
    if (
      new URL(value, VALIDATION_ORIGIN).origin !== VALIDATION_ORIGIN ||
      new URL(decodedPath, VALIDATION_ORIGIN).origin !== VALIDATION_ORIGIN
    ) {
      return fallback;
    }
  } catch {
    return fallback;
  }

  return value;
}
