import { FormEvent, useEffect, useState } from "react";
import {
  StaffAuditEvent,
  StaffKYCQueueItem,
  StaffKYCSessionDetail,
  StaffTokenResponse,
  fetchAuditEvents,
  fetchKycQueue,
  fetchKycSessionDetail,
  staffLogin,
  submitKycDecision,
  subscribeKycQueueStream,
  unlockCustomerAccount,
} from "./api";

type Tab = "queue" | "audit" | "unlock";

interface StageEntry {
  stage?: string;
  status?: string;
  latency_ms?: number;
  reason?: string;
  detail?: string;
  metrics?: Record<string, unknown>;
}

function statusBadgeClass(status: string | undefined): string {
  const s = (status ?? "").toUpperCase();
  if (s === "PASS" || s === "APPROVED" || s === "MATCH" || s === "ACCEPTABLE") return "badge badge-pass";
  if (s === "FAIL" || s === "REJECTED" || s === "FACE_MISMATCH" || s === "RETAKE_REQUIRED") return "badge badge-fail";
  if (s === "WARNING" || s === "MANUAL_REVIEW" || s === "REVIEW" || s === "RETRY") return "badge badge-warn";
  return "badge";
}

function fmtScore(val: unknown): string {
  return typeof val === "number" ? val.toFixed(4) : "N/A";
}

function renderAiDiagnostics(detail: StaffKYCSessionDetail) {
  const pipe = detail.pipeline_result as Record<string, unknown> | null;
  const ver = detail.verification_result as Record<string, unknown> | null;
  const thresholds = (pipe?.thresholds as Record<string, unknown> | undefined) ?? {};
  const stages = Array.isArray(pipe?.stages) ? (pipe.stages as StageEntry[]) : [];
  const decision = String(pipe?.decision ?? ver?.overall_status ?? detail.state);
  const reason = String(pipe?.reason ?? ver?.reason ?? "No verification has run yet.");
  const bannerKind =
    decision === "APPROVED" || decision === "MATCH"
      ? "pass"
      : decision === "REJECTED" || decision === "FACE_MISMATCH" || decision.includes("FAIL")
      ? "fail"
      : "warn";

  const mrz = (detail.document_metadata?.mrz_data as Record<string, unknown> | undefined) ?? null;
  const mrzFields = (mrz?.fields as Record<string, unknown> | undefined) ?? null;

  return (
    <div>
      <div className={`diag-banner ${bannerKind}`}>
        <strong>AI Diagnosis:</strong> <span className={statusBadgeClass(decision)}>{decision}</span>{" "}
        <span>— {reason}</span>
      </div>

      {pipe && (
        <div className="diag-grid">
          <div className="diag-card">
            <div className="diag-label">Face Similarity (SFace)</div>
            <div className="diag-value">{fmtScore(pipe.face_similarity)}</div>
            <div className="muted">Threshold: {fmtScore(thresholds.identity_match_threshold ?? 0.363)}</div>
          </div>
          <div className="diag-card">
            <div className="diag-label">Passive Liveness (PAD)</div>
            <div className="diag-value">{fmtScore(pipe.liveness_score)}</div>
            <div className="muted">Threshold: {fmtScore(thresholds.liveness_score_threshold ?? 0.5)}</div>
          </div>
          <div className="diag-card">
            <div className="diag-label">Image Quality</div>
            <div className="diag-value">{fmtScore(pipe.quality_score)}</div>
            <div className="muted">Minimum: {fmtScore(thresholds.minimum_quality_score ?? 0.5)}</div>
          </div>
        </div>
      )}

      {stages.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <h4>Stage-by-Stage AI Execution</h4>
          <table className="audit-table">
            <thead>
              <tr>
                <th>Stage</th>
                <th>Status</th>
                <th>Latency</th>
                <th>Why / Detail</th>
              </tr>
            </thead>
            <tbody>
              {stages.map((st, idx) => (
                <tr key={`${st.stage ?? "stage"}-${idx}`}>
                  <td>
                    <strong>{st.stage ?? `stage_${idx}`}</strong>
                  </td>
                  <td>
                    <span className={statusBadgeClass(st.status)}>{st.status ?? "-"}</span>
                  </td>
                  <td>{typeof st.latency_ms === "number" ? `${st.latency_ms.toFixed(1)} ms` : "-"}</td>
                  <td>{st.reason || st.detail || (st.metrics ? JSON.stringify(st.metrics) : "-")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {mrz && (
        <div className="diag-banner" style={{ marginTop: 12 }}>
          <strong>Document MRZ OCR:</strong> <span className={statusBadgeClass(String(mrz.status))}>{String(mrz.status)}</span>{" "}
          <span>— {String(mrz.detail ?? "")}</span>
          {mrzFields && (
            <div className="muted" style={{ marginTop: 4 }}>
              {String(mrzFields.surname ?? "")} {String(mrzFields.given_names ?? "")} | Doc:{" "}
              {String(mrzFields.document_number ?? "-")} | DOB: {String(mrzFields.date_of_birth ?? "-")} | Checksum:{" "}
              {mrzFields.checksum_valid ? "VALID" : "MISMATCH"}
            </div>
          )}
        </div>
      )}

      <details className="raw-json">
        <summary>Raw Server Pipeline &amp; Verification JSON</summary>
        <h4>Server-Side Pipeline Result (Staff Only)</h4>
        <pre className="json-box">{JSON.stringify(detail.pipeline_result, null, 2)}</pre>
        <h4>Public Verification Result</h4>
        <pre className="json-box">{JSON.stringify(detail.verification_result, null, 2)}</pre>
      </details>
    </div>
  );
}

export default function App() {
  const [session, setSession] = useState<StaffTokenResponse | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);

  const [tab, setTab] = useState<Tab>("queue");
  const [queueStateFilter, setQueueStateFilter] = useState("MANUAL_REVIEW");
  const [queue, setQueue] = useState<StaffKYCQueueItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<StaffKYCSessionDetail | null>(null);
  const [decisionNote, setDecisionNote] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [sseStatus, setSseStatus] = useState<string>("Connecting...");

  const [auditEvents, setAuditEvents] = useState<StaffAuditEvent[]>([]);
  const [unlockUserId, setUnlockUserId] = useState("");

  useEffect(() => {
    if (!session) return;
    setSseStatus("Connecting SSE...");
    const unsubscribe = subscribeKycQueueStream(
      session.access_token,
      queueStateFilter,
      (items) => {
        setQueue(items);
        setSseStatus(`Live SSE (${items.length} items)`);
      },
      (err) => {
        setSseStatus(`SSE fallback: ${err}`);
        void fetchKycQueue(session.access_token, queueStateFilter)
          .then(setQueue)
          .catch((e) => setActionError(e instanceof Error ? e.message : String(e)));
      },
    );
    return unsubscribe;
  }, [session, queueStateFilter]);

  useEffect(() => {
    if (!session || !selectedId) {
      setDetail(null);
      return;
    }
    void fetchKycSessionDetail(session.access_token, selectedId)
      .then(setDetail)
      .catch((e) => setActionError(e instanceof Error ? e.message : String(e)));
  }, [session, selectedId]);

  useEffect(() => {
    if (!session || tab !== "audit") return;
    void fetchAuditEvents(session.access_token)
      .then(setAuditEvents)
      .catch((e) => setActionError(e instanceof Error ? e.message : String(e)));
  }, [session, tab]);

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setLoginError(null);
    setLoggingIn(true);
    try {
      const tok = await staffLogin(username.trim(), password, totpCode.trim());
      setSession(tok);
      setPassword("");
      setTotpCode("");
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoggingIn(false);
    }
  }

  async function handleDecision(decision: "APPROVE" | "REJECT") {
    if (!session || !detail) return;
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await submitKycDecision(session.access_token, detail.session_id, decision, decisionNote.trim());
      setActionMessage(`Session ${res.session_id} transitioned to ${res.state}.`);
      setDecisionNote("");
      const updated = await fetchKycQueue(session.access_token, queueStateFilter);
      setQueue(updated);
      setSelectedId(null);
      setDetail(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Decision failed");
    }
  }

  async function handleUnlock(e: FormEvent) {
    e.preventDefault();
    if (!session) return;
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await unlockCustomerAccount(session.access_token, unlockUserId.trim());
      setActionMessage(`Unlocked user ${res.user_id} (status=${res.status}).`);
      setUnlockUserId("");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Unlock failed");
    }
  }

  if (!session) {
    return (
      <div className="login-shell">
        <form className="card login-card" onSubmit={handleLogin}>
          <h2>BEA Staff Review Portal</h2>
          <p className="muted">Sign in with your CLI-seeded staff credentials and 6-digit TOTP code.</p>
          {loginError && <div className="error-banner">{loginError}</div>}
          <div className="field">
            <label htmlFor="username">Username</label>
            <input id="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="totp">TOTP Code (6 digits)</label>
            <input
              id="totp"
              inputMode="numeric"
              maxLength={6}
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              required
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={loggingIn}>
            {loggingIn ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div>
      <header className="topbar">
        <h1>BEA Biometric KYC — Staff Review Portal</h1>
        <div className="topbar-meta">
          <span>
            {session.username} <span className="badge">{session.role}</span>
          </span>
          <button className="btn btn-ghost" type="button" onClick={() => setSession(null)}>
            Sign Out
          </button>
        </div>
      </header>

      <main className="container">
        <div className="tabs">
          <button className={`tab-btn ${tab === "queue" ? "active" : ""}`} onClick={() => setTab("queue")}>
            KYC Review Queue
          </button>
          <button className={`tab-btn ${tab === "audit" ? "active" : ""}`} onClick={() => setTab("audit")}>
            Audit Log
          </button>
          {session.role === "ADMIN" && (
            <button className={`tab-btn ${tab === "unlock" ? "active" : ""}`} onClick={() => setTab("unlock")}>
              Account Unlock
            </button>
          )}
        </div>

        {actionError && <div className="error-banner">{actionError}</div>}
        {actionMessage && <div className="status-banner">{actionMessage}</div>}

        {tab === "queue" && (
          <div className="grid-2">
            <section className="card">
              <div className="field">
                <label htmlFor="state-filter">Queue State ({sseStatus})</label>
                <select
                  id="state-filter"
                  value={queueStateFilter}
                  onChange={(e) => {
                    setQueueStateFilter(e.target.value);
                    setSelectedId(null);
                  }}
                >
                  <option value="MANUAL_REVIEW">MANUAL_REVIEW</option>
                  <option value="BIOMETRIC_APPROVED">BIOMETRIC_APPROVED</option>
                  <option value="BIOMETRIC_REJECTED">BIOMETRIC_REJECTED</option>
                  <option value="SUBMITTED">SUBMITTED</option>
                  <option value="DOCUMENTS_SUBMITTED">DOCUMENTS_SUBMITTED</option>
                  <option value="BIOMETRIC_PENDING">BIOMETRIC_PENDING</option>
                </select>
              </div>

              {queue.length === 0 ? (
                <p className="muted">No KYC sessions in {queueStateFilter}.</p>
              ) : (
                queue.map((item) => (
                  <button
                    key={item.session_id}
                    type="button"
                    className={`queue-item ${selectedId === item.session_id ? "selected" : ""}`}
                    onClick={() => setSelectedId(item.session_id)}
                  >
                    <div>
                      <strong>{item.session_id}</strong> <span className="badge">{item.state}</span>
                    </div>
                    <div className="muted">User: {item.owner_user_id}</div>
                    <div className="muted">Updated: {new Date(item.updated_at).toLocaleString()}</div>
                  </button>
                ))
              )}
            </section>

            <section className="card">
              {!detail ? (
                <p className="muted">Select a KYC session from the queue to inspect pipeline scores and decide.</p>
              ) : (
                <div>
                  <h3>
                    Session {detail.session_id} <span className="badge">{detail.state}</span>
                  </h3>
                  <p className="muted">
                    Owner: {detail.owner_user_id} | Expires: {new Date(detail.expires_at).toLocaleString()}
                  </p>

                  {renderAiDiagnostics(detail)}

                  {detail.state === "MANUAL_REVIEW" && (
                    <div style={{ marginTop: 16 }}>
                      <div className="field">
                        <label htmlFor="decision-note">Review Decision Note (min 3 chars)</label>
                        <textarea
                          id="decision-note"
                          rows={3}
                          value={decisionNote}
                          onChange={(e) => setDecisionNote(e.target.value)}
                          placeholder="Document inspection and liveness/identity assessment..."
                        />
                      </div>
                      <div className="row-actions">
                        <button
                          className="btn btn-approve"
                          type="button"
                          disabled={decisionNote.trim().length < 3}
                          onClick={() => void handleDecision("APPROVE")}
                        >
                          Approve KYC
                        </button>
                        <button
                          className="btn btn-reject"
                          type="button"
                          disabled={decisionNote.trim().length < 3}
                          onClick={() => void handleDecision("REJECT")}
                        >
                          Reject KYC
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>
        )}

        {tab === "audit" && (
          <section className="card">
            <h3>Recent Audit Events</h3>
            <table className="audit-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Event</th>
                  <th>Actor</th>
                  <th>Session / Resource</th>
                  <th>Transition</th>
                </tr>
              </thead>
              <tbody>
                {auditEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td>{new Date(ev.created_at).toLocaleString()}</td>
                    <td>{ev.event_type}</td>
                    <td>{ev.actor_user_id ?? "-"}</td>
                    <td>{ev.session_id ?? ev.resource_id ?? "-"}</td>
                    <td>{ev.from_state || ev.to_state ? `${ev.from_state ?? "-"} -> ${ev.to_state ?? "-"}` : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {tab === "unlock" && session.role === "ADMIN" && (
          <section className="card" style={{ maxWidth: 480 }}>
            <h3>Unlock Locked Customer Account</h3>
            <p className="muted">Resets failed login attempts and restores ACTIVE status for LOCKED_REVERIFY users.</p>
            <form onSubmit={handleUnlock}>
              <div className="field">
                <label htmlFor="unlock-user-id">Customer User ID</label>
                <input
                  id="unlock-user-id"
                  value={unlockUserId}
                  onChange={(e) => setUnlockUserId(e.target.value)}
                  placeholder="usr_..."
                  required
                />
              </div>
              <button className="btn btn-primary" type="submit">
                Unlock Account
              </button>
            </form>
          </section>
        )}
      </main>
    </div>
  );
}
