import { useEffect, useRef, useState } from "react";
import { EvidenceItem, fetchEvidenceList, fetchEvidenceImage } from "../api";
import { ErrorView, LoadError, Loading, classifyError, formatDate, formatDateTime } from "../ui";

const KIND_LABELS: Record<string, string> = {
  ID_FRONT: "ID recto",
  ID_BACK: "ID verso",
  LIVE_FRAME: "Liveness frame",
  STEP_UP_FRAME: "Payment step-up frame",
};

export function evidenceKindLabel(item: EvidenceItem): string {
  const base = KIND_LABELS[item.kind] ?? item.kind;
  return item.kind === "LIVE_FRAME" || item.kind === "STEP_UP_FRAME" ? `${base} ${item.index + 1}` : base;
}

const KIND_ORDER: Record<string, number> = { ID_FRONT: 0, ID_BACK: 1, LIVE_FRAME: 2, STEP_UP_FRAME: 3 };

function sortEvidence(items: EvidenceItem[]): EvidenceItem[] {
  return [...items].sort(
    (a, b) =>
      a.subject_id.localeCompare(b.subject_id) ||
      (KIND_ORDER[a.kind] ?? 9) - (KIND_ORDER[b.kind] ?? 9) ||
      a.index - b.index,
  );
}

/**
 * Loads one encrypted evidence image through the authenticated API (bearer header), shows it from a
 * short-lived object URL (revoked on unmount) and offers a click-to-enlarge lightbox.
 * Each load is written to the audit log server-side (EVIDENCE_VIEWED).
 */
export function EvidenceImage({
  token,
  item,
  onUnauthorized,
}: {
  token: string;
  item: EvidenceItem;
  onUnauthorized: () => void;
}) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<LoadError | null>(null);
  const [open, setOpen] = useState(false);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const label = evidenceKindLabel(item);

  useEffect(() => {
    const controller = new AbortController();
    let objectUrl: string | null = null;
    setUrl(null);
    setError(null);
    fetchEvidenceImage(token, item.evidence_id, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch((e) => {
        const err = classifyError(e, onUnauthorized);
        if (err) setError(err);
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [token, item.evidence_id, onUnauthorized]);

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const alt = `${label} for ${item.subject_id}`;

  return (
    <figure className="evidence-card">
      <div className="evidence-thumb">
        {url ? (
          <button type="button" className="evidence-open" onClick={() => setOpen(true)} aria-label={`Enlarge ${label}`}>
            <img src={url} alt={alt} />
          </button>
        ) : error ? (
          <span className="muted">
            {error.kind === "not_found" ? "Image expired or removed" : error.kind === "forbidden" ? "No permission" : "Failed to load"}
          </span>
        ) : (
          <span className="muted" role="status">
            Loading image...
          </span>
        )}
      </div>
      <figcaption>
        <strong>{label}</strong>
        <div className="muted">
          {item.width}×{item.height} px · expires {formatDate(item.expires_at)}
        </div>
      </figcaption>

      {open && url && (
        <div className="lightbox" role="dialog" aria-modal="true" aria-label={label} onClick={() => setOpen(false)}>
          <div className="lightbox-inner" onClick={(e) => e.stopPropagation()}>
            <div className="layer-header">
              <strong>{label}</strong>
              <button ref={closeRef} type="button" className="btn btn-secondary" onClick={() => setOpen(false)}>
                Close
              </button>
            </div>
            <img src={url} alt={alt} />
            <div className="muted">
              {item.subject_id} · {item.width}×{item.height} px · captured {formatDateTime(item.created_at)} · expires{" "}
              {formatDateTime(item.expires_at)}
            </div>
          </div>
        </div>
      )}
    </figure>
  );
}

export function AuditNotice() {
  return <div className="muted evidence-notice">Viewing an image is recorded in the audit log.</div>;
}

/** Renders a list of evidence items already returned by the API (account / transaction detail). */
export function EvidenceGallery({
  token,
  items,
  onUnauthorized,
  retentionDays,
  emptyLabel = "No evidence images are kept for this record.",
}: {
  token: string;
  items: EvidenceItem[];
  onUnauthorized: () => void;
  retentionDays?: number;
  emptyLabel?: string;
}) {
  if (items.length === 0) return <p className="muted">{emptyLabel}</p>;
  return (
    <div>
      <AuditNotice />
      {retentionDays !== undefined && <div className="muted">Images are kept for {retentionDays} days.</div>}
      <div className="evidence-grid">
        {sortEvidence(items).map((item) => (
          <EvidenceImage key={item.evidence_id} token={token} item={item} onUnauthorized={onUnauthorized} />
        ))}
      </div>
    </div>
  );
}

/** Fetches the evidence list of one subject (KYC session `kyc_sess_…` or step-up `pver_…`) and renders it. */
export function SubjectEvidenceGallery({
  token,
  subjectId,
  onUnauthorized,
}: {
  token: string;
  subjectId: string;
  onUnauthorized: () => void;
}) {
  const [items, setItems] = useState<EvidenceItem[] | null>(null);
  const [retention, setRetention] = useState<number | undefined>(undefined);
  const [error, setError] = useState<LoadError | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setItems(null);
    setError(null);
    fetchEvidenceList(token, subjectId, controller.signal)
      .then((res) => {
        setItems(res.items);
        setRetention(res.retention_days);
      })
      .catch((e) => {
        const err = classifyError(e, onUnauthorized);
        if (err) setError(err);
      });
    return () => controller.abort();
  }, [token, subjectId, onUnauthorized, reload]);

  if (error) return <ErrorView error={error} onRetry={() => setReload((n) => n + 1)} />;
  if (!items) return <Loading label="Loading evidence images..." />;
  return (
    <EvidenceGallery
      token={token}
      items={items}
      onUnauthorized={onUnauthorized}
      retentionDays={retention}
      emptyLabel="No evidence images are kept for this session (not captured yet, or retention expired)."
    />
  );
}
