import { FormEvent, useCallback, useEffect, useState } from "react";
import { AccountDetail, AccountListResponse, fetchAccountDetail, fetchAccounts } from "../api";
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
  formatDate,
  formatDateTime,
  formatMoney,
  rowKeyHandler,
} from "../ui";
import { TransactionTable } from "./Transactions";

const PAGE_SIZE = 25;

function AccountDetailPanel({
  token,
  userId,
  hasPerm,
  onUnauthorized,
  onOpenKycSession,
  onClose,
}: ViewProps & { userId: string; onOpenKycSession: (sessionId: string) => void; onClose: () => void }) {
  const [detail, setDetail] = useState<AccountDetail | null>(null);
  const [error, setError] = useState<LoadError | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setDetail(null);
    setError(null);
    fetchAccountDetail(token, userId, controller.signal)
      .then(setDetail)
      .catch((e) => {
        const err = classifyError(e, onUnauthorized);
        if (err) setError(err);
      });
    return () => controller.abort();
  }, [token, userId, onUnauthorized, reload]);

  return (
    <section className="card detail-panel" aria-label="Account detail">
      <div className="layer-header">
        <h3 style={{ margin: 0 }}>Account detail</h3>
        <button type="button" className="btn btn-secondary" onClick={onClose}>
          Close
        </button>
      </div>
      {error && <ErrorView error={error} onRetry={() => setReload((n) => n + 1)} />}
      {!detail && !error && <Loading label="Loading account..." />}
      {detail && (
        <div>
          <div className="diag-banner">
            <div>
              <strong>{detail.account.full_name ?? "(no name)"}</strong> {detail.account.is_demo && <DemoBadge />}{" "}
              <span className={badgeClass(detail.account.status)}>{detail.account.status}</span>
            </div>
            <div className="muted">
              {detail.account.customer_number} · {detail.account.user_id}
            </div>
          </div>
          <dl className="kv-grid">
            <dt>Phone</dt>
            <dd>{detail.phone_number ?? "-"}</dd>
            <dt>Email</dt>
            <dd>{detail.account.email ?? "-"}</dd>
            <dt>Wallet</dt>
            <dd>
              {formatMoney(detail.account.balance)}{" "}
              {detail.wallet_status && <span className={badgeClass(detail.wallet_status)}>{detail.wallet_status}</span>}
            </dd>
            <dt>KYC state</dt>
            <dd>
              {detail.account.kyc_state ? <span className={badgeClass(detail.account.kyc_state)}>{detail.account.kyc_state}</span> : "-"}
            </dd>
            <dt>Biometric template</dt>
            <dd>{detail.template_enrolled_at ? `Enrolled ${formatDateTime(detail.template_enrolled_at)}` : "Not enrolled"}</dd>
            <dt>Failed biometric logins</dt>
            <dd>{detail.account.failed_biometric_logins}</dd>
            <dt>Created</dt>
            <dd>{formatDateTime(detail.account.created_at)}</dd>
          </dl>

          <h4>KYC dossiers ({detail.sessions.length})</h4>
          {detail.sessions.length === 0 ? (
            <p className="muted">No KYC dossier for this customer.</p>
          ) : (
            <table className="audit-table">
              <thead>
                <tr>
                  <th>Session</th>
                  <th>State</th>
                  <th>Document</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {detail.sessions.map((s) => (
                  <tr key={s.session_id}>
                    <td>
                      {hasPerm("kyc:read") ? (
                        <button
                          type="button"
                          className="btn btn-secondary btn-small"
                          onClick={() => onOpenKycSession(s.session_id)}
                          title="Open in KYC Review & AI Inspector"
                        >
                          {s.session_id}
                        </button>
                      ) : (
                        s.session_id
                      )}
                    </td>
                    <td>
                      <span className={badgeClass(s.state)}>{s.state}</span>
                    </td>
                    <td>{s.document_type ?? "-"}</td>
                    <td>{formatDateTime(s.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {detail.transactions && (
            <>
              <h4>Latest transactions ({detail.transactions.length})</h4>
              <TransactionTable items={detail.transactions} compact />
            </>
          )}

          {detail.evidence && (
            <>
              <h4>Evidence images ({detail.evidence.length})</h4>
              <EvidenceGallery token={token} items={detail.evidence} onUnauthorized={onUnauthorized} />
            </>
          )}
        </div>
      )}
    </section>
  );
}

export default function Accounts({
  token,
  hasPerm,
  onUnauthorized,
  onOpenKycSession,
}: ViewProps & { onOpenKycSession: (sessionId: string) => void }) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("ALL");
  const [applied, setApplied] = useState({ q: "", status: "ALL" });
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<AccountListResponse | null>(null);
  const [error, setError] = useState<LoadError | null>(null);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchAccounts(token, { q: applied.q, status: applied.status, limit: PAGE_SIZE, offset }, controller.signal)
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

  const submit = useCallback(
    (e: FormEvent) => {
      e.preventDefault();
      setOffset(0);
      setApplied({ q: q.trim(), status });
      setReload((n) => n + 1);
    },
    [q, status],
  );

  if (!hasPerm("accounts:read")) return <Forbidden />;

  return (
    <div className={selected ? "split-view" : undefined}>
      <section className="card">
        <form className="filter-bar" onSubmit={submit} role="search">
          <div className="field">
            <label htmlFor="acc-q">Search (name / BEA-# / email / phone / user id)</label>
            <input id="acc-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="BEA-..., KHELIFI, 0555..." maxLength={100} />
          </div>
          <div className="field">
            <label htmlFor="acc-status">Account status</label>
            <select id="acc-status" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="ALL">ALL</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="LOCKED">LOCKED</option>
              <option value="LOCKED_REVERIFY">LOCKED_REVERIFY</option>
            </select>
          </div>
          <button className="btn btn-primary" type="submit">
            Search
          </button>
        </form>

        {error && <ErrorView error={error} onRetry={() => setReload((n) => n + 1)} />}
        {!data && !error && <Loading label="Loading accounts..." />}
        {data && (
          <>
            <div className="muted" style={{ marginBottom: 8 }} aria-live="polite">
              {loading ? "Loading..." : `${formatCount(data.total)} account(s)`}
            </div>
            {data.items.length === 0 ? (
              <p className="muted">No accounts match the current filters.</p>
            ) : (
              <div className="table-scroll">
                <table className="audit-table clickable-rows">
                  <thead>
                    <tr>
                      <th>Customer #</th>
                      <th>Name</th>
                      <th>Phone</th>
                      <th>KYC</th>
                      <th>Enrolled</th>
                      <th className="num">Balance</th>
                      <th className="num">Failed logins</th>
                      <th>Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((a) => {
                      const open = () => setSelected(a.user_id);
                      return (
                        <tr
                          key={a.user_id}
                          tabIndex={0}
                          className={selected === a.user_id ? "selected" : undefined}
                          onClick={open}
                          onKeyDown={rowKeyHandler(open)}
                        >
                          <td>
                            <strong>{a.customer_number}</strong> {a.is_demo && <DemoBadge />}
                            {a.status !== "ACTIVE" && (
                              <div>
                                <span className={badgeClass(a.status)}>{a.status}</span>
                              </div>
                            )}
                          </td>
                          <td>{a.full_name ?? "-"}</td>
                          <td>{a.phone_masked ?? "-"}</td>
                          <td>{a.kyc_state ? <span className={badgeClass(a.kyc_state)}>{a.kyc_state}</span> : "-"}</td>
                          <td>{a.enrolled ? <span className="badge badge-pass">Yes</span> : <span className="badge">No</span>}</td>
                          <td className="num">{formatMoney(a.balance)}</td>
                          <td className="num">{a.failed_biometric_logins}</td>
                          <td>{formatDate(a.created_at)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <Pager total={data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} />
          </>
        )}
      </section>

      {selected && (
        <AccountDetailPanel
          key={selected}
          token={token}
          userId={selected}
          hasPerm={hasPerm}
          onUnauthorized={onUnauthorized}
          onOpenKycSession={onOpenKycSession}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}
