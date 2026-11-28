import { KeyboardEvent } from "react";
import { ApiError } from "./api";

/** Props shared by the DEC-026 views (dashboard, accounts, transactions). */
export interface ViewProps {
  token: string;
  hasPerm: (perm: string) => boolean;
  /** Called on HTTP 401: same behaviour as the Sign Out button. */
  onUnauthorized: () => void;
}

export function badgeClass(status: string | undefined): string {
  const s = (status ?? "").toUpperCase();
  if (["OK", "PASS", "PASSED", "APPROVED", "BIOMETRIC_APPROVED", "MATCH", "ACCEPTABLE", "ACTIVE", "CONSUMED", "PARSED", "COMPLETED", "VERIFIED", "CREDIT"].includes(s)) {
    return "badge badge-pass";
  }
  if (["FAIL", "FAILED", "REJECTED", "BIOMETRIC_REJECTED", "FACE_MISMATCH", "RETAKE_REQUIRED", "LOCKED", "LOCKED_REVERIFY", "ERROR", "SPOOF", "DEBIT"].includes(s)) {
    return "badge badge-fail";
  }
  if (["WARNING", "MANUAL_REVIEW", "REVIEW", "RETRY", "SKIPPED", "PENDING", "EXPIRED", "CANCELLED"].includes(s)) {
    return "badge badge-warn";
  }
  return "badge badge-info";
}

const MONEY_FORMAT = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  useGrouping: true,
});

/** Formats a decimal string / number as "1,234.50 DZD". Returns "-" for missing or non-numeric values. */
export function formatMoney(value: string | number | null | undefined, currency = "DZD"): string {
  if (value === null || value === undefined || value === "") return "-";
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return "-";
  return `${MONEY_FORMAT.format(num)} ${currency}`;
}

export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined) return "-";
  return new Intl.NumberFormat().format(value);
}

/** Local date + time. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "-" : d.toLocaleString();
}

/** Local date only. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "-" : d.toLocaleDateString();
}

/** Formats a `YYYY-MM-DD` series day without a UTC shift (e.g. "28 Nov"). */
export function formatDay(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  if (!y || !m || !d) return day;
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function humanize(key: string): string {
  return key.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
}

export type LoadError = { kind: "forbidden" } | { kind: "not_found"; message: string } | { kind: "error"; message: string };

/**
 * Classifies a failed API call. Returns null for aborted requests and for 401 (after calling `onUnauthorized`),
 * so callers do not render an error for those.
 */
export function classifyError(err: unknown, onUnauthorized: () => void): LoadError | null {
  if (err instanceof DOMException && err.name === "AbortError") return null;
  if (err instanceof ApiError) {
    if (err.status === 401) {
      onUnauthorized();
      return null;
    }
    if (err.status === 403) return { kind: "forbidden" };
    if (err.status === 404) return { kind: "not_found", message: err.message };
  }
  return { kind: "error", message: err instanceof Error ? err.message : String(err) };
}

export function Forbidden() {
  return (
    <div className="diag-banner warn" role="alert">
      You don't have permission for this view.
    </div>
  );
}

export function ErrorView({ error, onRetry }: { error: LoadError; onRetry?: () => void }) {
  if (error.kind === "forbidden") return <Forbidden />;
  return (
    <div className="error-banner" role="alert">
      {error.kind === "not_found" ? `Not found: ${error.message}` : error.message}
      {onRetry && (
        <button type="button" className="btn btn-secondary" style={{ marginLeft: 10, padding: "3px 10px" }} onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Loading({ label = "Loading..." }: { label?: string }) {
  return (
    <p className="muted" role="status" aria-live="polite">
      {label}
    </p>
  );
}

export function DemoBadge() {
  return (
    <span className="badge badge-demo" title="Synthetic demo row created by the dev seed">
      DEMO
    </span>
  );
}

/** Keyboard handler making a clickable table row activatable with Enter / Space. */
export function rowKeyHandler(action: () => void) {
  return (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      action();
    }
  };
}

export function Pager({
  total,
  limit,
  offset,
  onChange,
}: {
  total: number;
  limit: number;
  offset: number;
  onChange: (offset: number) => void;
}) {
  if (total <= limit && offset === 0) return null;
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + limit, total);
  return (
    <nav className="pager" aria-label="Pagination">
      <button type="button" className="btn btn-secondary" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>
        Previous
      </button>
      <span className="muted">
        {from}–{to} of {formatCount(total)}
      </span>
      <button type="button" className="btn btn-secondary" disabled={to >= total} onClick={() => onChange(offset + limit)}>
        Next
      </button>
    </nav>
  );
}
