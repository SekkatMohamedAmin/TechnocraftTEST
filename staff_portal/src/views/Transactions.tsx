import { FormEvent, useEffect, useState } from "react";
import {
  AttemptListResponse,
  StaffTransactionDetail,
  StaffTransactionItem,
  StaffTransactionListResponse,
  TransactionQuery,
  fetchTransactionAttempts,
  fetchTransactionDetail,
  fetchTransactions,
} from "../api";
import { EvidenceGallery } from "../components/EvidenceImage";
import {
  DemoBadge,
  ErrorView,
  Forbidden,
  LoadError,
  Loading,
  Pager,
  ViewProps,
  badgeClass,
  classifyError,
  formatCount,
  formatDateTime,
  formatMoney,
  humanize,
  rowKeyHandler,
} from "../ui";

const PAGE_SIZE = 50;

const TYPE_LABELS: Record<string, string> = { QR_PAYMENT: "QR payment", TRANSFER: "Transfer" };

function TypeBadge({ type }: { type: string }) {
  return <span className={`badge ${type === "QR_PAYMENT" ? "badge-qr" : "badge-info"}`}>{TYPE_LABELS[type] ?? type}</span>;
}

function StatusBadge({ label, status }: { label: string; status: string | null }) {
  if (!status) return null;
  return (
    <span className={badgeClass(status)} title={`${label}: ${status}`}>
      {label}: {status}
    </span>
  );
}

function FlagList({ flags }: { flags: string[] }) {
  if (flags.length === 0) return <span className="muted">-</span>;
  return (
    <span className="badge-list">
      {flags.map((f) => (
        <span key={f} className="badge badge-warn">
          {humanize(f)}
        </span>
      ))}
    </span>
  );
}

/** Transaction table shared by the Transactions tab and the account detail panel. */
export function TransactionTable({
  items,
  compact = false,
  selectedId,
  onSelect,
}: {
  items: StaffTransactionItem[];
  compact?: boolean;
  selectedId?: string | null;
  onSelect?: (transactionId: string) => void;
}) {
  if (items.length === 0) return <p className="muted">No transactions.</p>;
  return (
    <div className="table-scroll">
      <table className={`audit-table ${onSelect ? "clickable-rows" : ""}`}>
        <thead>
          <tr>
            <th>Reference</th>
            <th>Date</th>
            <th>Type</th>
            {!compact && <th>Payer</th>}
            <th>Payee</th>
            <th className="num">Amount</th>
            {!compact && <th>Factors</th>}
            <th>Step-up checks</th>
            {!compact && <th>Risk flags</th>}
          </tr>
        </thead>
        <tbody>
          {items.map((t) => {
            const open = onSelect ? () => onSelect(t.transaction_id) : undefined;
            return (
              <tr
                key={t.transaction_id}
                tabIndex={open ? 0 : undefined}
                className={selectedId === t.transaction_id ? "selected" : undefined}
                onClick={open}
                onKeyDown={open ? rowKeyHandler(open) : undefined}
              >
                <td>
                  <strong>{t.reference}</strong> {t.is_demo && <DemoBadge />}
                </td>
                <td>{formatDateTime(t.created_at)}</td>
                <td>
                  <TypeBadge type={t.type} />
                </td>
                {!compact && (
                  <td>
                    <div>{t.payer_name}</div>
                    <div className="muted">{t.payer_customer_number ?? t.payer_user_id}</div>
                  </td>
                )}
                <td>
                  <div>{t.payee_name}</div>
                  <div className="muted">{humanize(t.payee_kind)}</div>
                </td>
                <td className="num">{formatMoney(t.amount, t.currency)}</td>
                {!compact && (
                  <td>
                    <span className="badge-list">
                      {t.factors.length === 0 ? <span className="muted">-</span> : t.factors.map((f) => <span key={f} className="badge">{f}</span>)}
                    </span>
                  </td>
                )}
                <td>
                  <span className="badge-list">
                    <StatusBadge label="Liveness" status={t.liveness_status} />
                    <StatusBadge label="Face match" status={t.face_match_status} />
                    {!t.liveness_status && !t.face_match_status && <span className="muted">-</span>}
                  </span>
                </td>
                {!compact && (
                  <td>
                    <FlagList flags={t.risk_flags} />
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function TransactionDetailPanel({
  token,
  transactionId,
  onUnauthorized,
  onClose,
}: Omit<ViewProps, "hasPerm"> & { transactionId: string; onClose: () => void }) {
  const [detail, setDetail] = useState<StaffTransactionDetail | null>(null);
  const [error, setError] = useState<LoadError | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setDetail(null);
    setError(null);
    fetchTransactionDetail(token, transactionId, controller.signal)
      .then(setDetail)
      .catch((e) => {
        const err = classifyError(e, onUnauthorized);
        if (err) setError(err);
      });
    return () => controller.abort();
  }, [token, transactionId, onUnauthorized, reload]);

  const t = detail?.transaction;
  const checks = detail ? Object.entries(detail.checks) : [];

  return (
    <section className="card detail-panel" aria-label="Transaction detail">
      <div className="layer-header">
        <h3 style={{ margin: 0 }}>{t ? t.reference : "Transaction detail"}</h3>
        <button type="button" className="btn btn-secondary" onClick={onClose}>
          Close
        </button>
      </div>
      {error && <ErrorView error={error} onRetry={() => setReload((n) => n + 1)} />}
      {!detail && !error && <Loading label="Loading transaction..." />}
      {detail && t && (
        <div>
          <div className="diag-banner">
            <div>
              <TypeBadge type={t.type} /> <strong>{formatMoney(t.amount, t.currency)}</strong> {t.is_demo && <DemoBadge />}
            </div>
            <div className="muted">
              {t.payer_name} → {t.payee_name} ({humanize(t.payee_kind)}) · {formatDateTime(t.created_at)}
            </div>
            {t.note && <div className="muted">Note: {t.note}</div>}
          </div>

          <dl className="kv-grid">
            <dt>Transaction id</dt>
            <dd>{t.transaction_id}</dd>
            <dt>Intent</dt>
            <dd>
              {detail.intent_id}
              {detail.intent_created_at && <span className="muted"> · {formatDateTime(detail.intent_created_at)}</span>}
            </dd>
            <dt>Required factors</dt>
            <dd>
              <span className="badge-list">
                {detail.required_factors.length === 0 ? "-" : detail.required_factors.map((f) => <span key={f} className="badge">{f}</span>)}
              </span>
            </dd>
            <dt>OTP</dt>
            <dd>
              <span className={detail.otp_verified ? "badge badge-pass" : "badge"}>{detail.otp_verified ? "Verified" : "Not verified"}</span>
            </dd>
            <dt>Step-up verification</dt>
            <dd>
              {detail.verification_status ? <span className={badgeClass(detail.verification_status)}>{detail.verification_status}</span> : "-"}
              <div className="muted">{detail.verification_id}</div>
              {detail.verification_reason && <div className="muted">Reason: {detail.verification_reason}</div>}
              {detail.verified_at && <div className="muted">At {formatDateTime(detail.verified_at)}</div>}
            </dd>
            <dt>Risk flags</dt>
            <dd>
              <FlagList flags={t.risk_flags} />
            </dd>
          </dl>

          <h4>Checks</h4>
          {checks.length === 0 ? (
            <p className="muted">No step-up checks recorded.</p>
          ) : (
            <div className="diag-grid">
              {checks.map(([name, check]) => (
                <div className="diag-card" key={name}>
                  <div className="diag-label">{humanize(name)}</div>
                  <div>
                    <span className={badgeClass(check.status)}>{check.status}</span>
                  </div>
                  {check.method && <div className="muted">Method: {check.method}</div>}
                  {typeof check.score === "number" && <div>Score: {check.score.toFixed(4)}</div>}
                </div>
              ))}
            </div>
          )}

          <h4>Ledger</h4>
          {detail.ledger.length === 0 ? (
            <p className="muted">No ledger lines.</p>
          ) : (
            <table className="audit-table">
              <thead>
                <tr>
                  <th>Direction</th>
                  <th>Wallet / owner</th>
                  <th className="num">Amount</th>
                  <th className="num">Balance after</th>
                </tr>
              </thead>
              <tbody>
                {detail.ledger.map((l, i) => (
                  <tr key={`${l.wallet_id}-${l.direction}-${i}`}>
                    <td>
                      <span className={badgeClass(l.direction)}>{l.direction}</span>
                    </td>
                    <td>
                      <div>{l.wallet_id}</div>
                      <div className="muted">{l.owner_id}</div>
                    </td>
                    <td className="num">{formatMoney(l.amount, t.currency)}</td>
                    <td className="num">{formatMoney(l.balance_after, t.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {detail.evidence && (
            <>
              <h4>Step-up frame</h4>
              <EvidenceGallery
                token={token}
                items={detail.evidence}
                onUnauthorized={onUnauthorized}
                emptyLabel="No step-up frame is kept for this transaction."
              />
            </>
          )}
        </div>
      )}
    </section>
  );
}

function toIsoStartOfLocalDay(date: string): string | undefined {
  const [y, m, d] = date.split("-").map(Number);
  if (!y || !m || !d) return undefined;
  return new Date(y, m - 1, d).toISOString();
}

function CompletedTransactions({ token, onUnauthorized }: Omit<ViewProps, "hasPerm">) {
  const [form, setForm] = useState({ q: "", type: "ALL", min_amount: "", max_amount: "", since: "" });
  const [applied, setApplied] = useState<TransactionQuery>({});
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<StaffTransactionListResponse | null>(null);
  const [error, setError] = useState<LoadError | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchTransactions(token, { ...applied, limit: PAGE_SIZE, offset }, controller.signal)
      .then(setData)
      .catch((e) => {
        const err = classifyError(e, onUnauthorized);
        if (err) setError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [token, applied, offset, onUnauthorized, reload]);

  function submit(e: FormEvent) {
    e.preventDefault();
    const min = form.min_amount.trim();
    const max = form.max_amount.trim();
    if ((min && !(Number(min) >= 0)) || (max && !(Number(max) >= 0))) {
      setFormError("Amounts must be positive numbers.");
      return;
    }
    if (min && max && Number(min) > Number(max)) {
      setFormError("Minimum amount is greater than maximum amount.");
      return;
    }
    setFormError(null);
    setOffset(0);
    setApplied({
      q: form.q.trim(),
      type: form.type,
      min_amount: min,
      max_amount: max,
      since: form.since ? toIsoStartOfLocalDay(form.since) : undefined,
    });
    setReload((n) => n + 1);
  }

  return (
    <div className={selected ? "split-view" : undefined}>
      <section className="card">
        <form className="filter-bar" onSubmit={submit} role="search">
          <div className="field">
            <label htmlFor="tx-q">Search (reference / name / phone)</label>
            <input id="tx-q" value={form.q} maxLength={100} placeholder="BEA-XXXXXXXX, name, 0555..." onChange={(e) => setForm({ ...form, q: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="tx-type">Type</label>
            <select id="tx-type" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
              <option value="ALL">ALL</option>
              <option value="QR_PAYMENT">QR payment</option>
              <option value="TRANSFER">Transfer</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="tx-min">Min amount (DZD)</label>
            <input id="tx-min" type="number" min={0} step="0.01" inputMode="decimal" value={form.min_amount} onChange={(e) => setForm({ ...form, min_amount: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="tx-max">Max amount (DZD)</label>
            <input id="tx-max" type="number" min={0} step="0.01" inputMode="decimal" value={form.max_amount} onChange={(e) => setForm({ ...form, max_amount: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="tx-since">Since</label>
            <input id="tx-since" type="date" value={form.since} onChange={(e) => setForm({ ...form, since: e.target.value })} />
          </div>
          <button className="btn btn-primary" type="submit">
            Apply Filters
          </button>
        </form>
        {formError && <div className="error-banner" role="alert">{formError}</div>}
        {error && <ErrorView error={error} onRetry={() => setReload((n) => n + 1)} />}
        {!data && !error && <Loading label="Loading transactions..." />}
        {data && (
          <>
            <div className="totals-line" aria-live="polite">
              {loading ? (
                "Loading..."
              ) : (
                <>
                  <strong>{formatCount(data.total)}</strong> transaction(s) · volume <strong>{formatMoney(data.volume)}</strong>
                </>
              )}
            </div>
            {data.items.length === 0 ? (
              <p className="muted">No transactions match the current filters.</p>
            ) : (
              <TransactionTable items={data.items} selectedId={selected} onSelect={setSelected} />
            )}
            <Pager total={data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} />
          </>
        )}
      </section>
      {selected && (
        <TransactionDetailPanel
          key={selected}
          token={token}
          transactionId={selected}
          onUnauthorized={onUnauthorized}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function Attempts({ token, onUnauthorized }: Omit<ViewProps, "hasPerm">) {
  const [status, setStatus] = useState("ALL");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<AttemptListResponse | null>(null);
  const [error, setError] = useState<LoadError | null>(null);
  const [loading, setLoading] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchTransactionAttempts(token, { status, limit: PAGE_SIZE, offset }, controller.signal)
      .then(setData)
      .catch((e) => {
        const err = classifyError(e, onUnauthorized);
        if (err) setError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [token, status, offset, onUnauthorized, reload]);

  return (
    <section className="card">
      <div className="filter-bar">
        <div className="field">
          <label htmlFor="att-status">Attempt status</label>
          <select
            id="att-status"
            value={status}
            onChange={(e) => {
              setOffset(0);
              setStatus(e.target.value);
            }}
          >
            <option value="ALL">ALL</option>
            <option value="REJECTED">REJECTED</option>
            <option value="CANCELLED">CANCELLED</option>
            <option value="EXPIRED">EXPIRED</option>
            <option value="PENDING">PENDING</option>
          </select>
        </div>
        <button className="btn btn-primary" type="button" onClick={() => setReload((n) => n + 1)}>
          Refresh
        </button>
      </div>
      {error && <ErrorView error={error} onRetry={() => setReload((n) => n + 1)} />}
      {!data && !error && <Loading label="Loading attempts..." />}
      {data && (
        <>
          <div className="totals-line" aria-live="polite">
            {loading ? "Loading..." : <><strong>{formatCount(data.total)}</strong> attempt(s) that did not complete</>}
          </div>
          {data.items.length === 0 ? (
            <p className="muted">No failed or abandoned attempts for this filter.</p>
          ) : (
            <div className="table-scroll">
              <table className="audit-table">
                <thead>
                  <tr>
                    <th>Intent</th>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Status</th>
                    <th>Reason</th>
                    <th>Customer</th>
                    <th>Counterparty</th>
                    <th className="num">Amount</th>
                    <th>Required factors</th>
                    <th>Risk flags</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((a) => (
                    <tr key={a.intent_id}>
                      <td>{a.intent_id}</td>
                      <td>{formatDateTime(a.created_at)}</td>
                      <td>
                        <TypeBadge type={a.type} />
                      </td>
                      <td>
                        <span className={badgeClass(a.status)}>{a.status}</span>
                      </td>
                      <td>{a.failure_reason ? humanize(a.failure_reason) : "-"}</td>
                      <td>
                        <div>{a.owner_name}</div>
                        <div className="muted">{a.owner_user_id}</div>
                      </td>
                      <td>
                        <div>{a.counterparty_name}</div>
                        <div className="muted">{humanize(a.counterparty_kind)}</div>
                      </td>
                      <td className="num">{formatMoney(a.amount, a.currency)}</td>
                      <td>
                        <span className="badge-list">
                          {a.required_factors.length === 0 ? "-" : a.required_factors.map((f) => <span key={f} className="badge">{f}</span>)}
                        </span>
                      </td>
                      <td>
                        <FlagList flags={a.risk_flags} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager total={data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} />
        </>
      )}
    </section>
  );
}

export default function Transactions({ token, hasPerm, onUnauthorized }: ViewProps) {
  const [sub, setSub] = useState<"completed" | "attempts">("completed");
  if (!hasPerm("transactions:read")) return <Forbidden />;
  return (
    <div>
      <div className="tabs sub-tabs" role="group" aria-label="Transactions view">
        <button type="button" className={`tab-btn ${sub === "completed" ? "active" : ""}`} aria-pressed={sub === "completed"} onClick={() => setSub("completed")}>
          Completed transactions
        </button>
        <button type="button" className={`tab-btn ${sub === "attempts" ? "active" : ""}`} aria-pressed={sub === "attempts"} onClick={() => setSub("attempts")}>
          Failed &amp; abandoned attempts
        </button>
      </div>
      {sub === "completed" ? (
        <CompletedTransactions token={token} onUnauthorized={onUnauthorized} />
      ) : (
        <Attempts token={token} onUnauthorized={onUnauthorized} />
      )}
    </div>
  );
}
