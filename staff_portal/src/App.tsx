import { FormEvent, useCallback, useEffect, useState } from "react";
import { SubjectEvidenceGallery } from "./components/EvidenceImage";
import { badgeClass } from "./ui";
import Accounts from "./views/Accounts";
import Dashboard from "./views/Dashboard";
import Transactions from "./views/Transactions";
import {
  CreateStaffAgentResponse,
  KycQueueQuery,
  StaffAgentItem,
  StaffAuditEvent,
  StaffDepartment,
  StaffKYCQueueItem,
  StaffKYCSessionDetail,
  StaffLoginTrackingItem,
  StaffRole,
  StaffTelemetrySummary,
  StaffTokenResponse,
  createStaffAgent,
  fetchAuditEvents,
  fetchKycQueue,
  fetchKycSessionDetail,
  fetchLogins,
  fetchStaffAgents,
  staffLogin,
  submitKycDecision,
  subscribeTelemetryStream,
  unlockCustomerAccount,
  updateStaffAgent,
} from "./api";

type Tab = "dashboard" | "accounts" | "transactions" | "telemetry" | "queue" | "logins" | "agents" | "audit";

const ALL_PERMISSIONS = [
  "kyc:read",
  "kyc:decide",
  "ai_scores:read",
  "documents:inspect",
  "logins:read",
  "audit:read",
  "users:unlock",
  "staff:manage",
  "evidence:read",
  "accounts:read",
  "transactions:read",
];

interface StageEntry {
  branch?: string;
  stage?: string;
  status?: string;
  latency_ms?: number;
  detail?: string;
  reason?: string;
  data?: Record<string, unknown>;
}

function fmtScore(val: unknown): string {
  return typeof val === "number" ? val.toFixed(4) : "N/A";
}

function ScoreCard({
  label,
  value,
  threshold,
  calibrated,
}: {
  label: string;
  value: unknown;
  threshold: number;
  calibrated?: boolean;
}) {
  const num = typeof value === "number" ? value : null;
  const pct = num !== null ? Math.max(0, Math.min(100, num * 100)) : 0;
  const passed = num !== null && num >= threshold;
  return (
    <div className="diag-card">
      <div className="diag-label">{label}</div>
      <div className="diag-value">{fmtScore(value)}</div>
      <div className="score-bar-track">
        <div
          className="score-bar-fill"
          style={{
            width: `${pct}%`,
            background: num === null ? "#94a3b8" : passed ? "#16a34a" : "#dc2626",
          }}
        />
      </div>
      <div className="muted">
        Threshold: {threshold.toFixed(3)} {calibrated === false ? "(uncalibrated)" : ""}
      </div>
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

  const [tab, setTab] = useState<Tab>("dashboard");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  // Live Telemetry SSE
  const [sseStatus, setSseStatus] = useState("Connecting...");
  const [summary, setSummary] = useState<StaffTelemetrySummary | null>(null);
  const [liveSessions, setLiveSessions] = useState<StaffKYCQueueItem[]>([]);
  const [liveLogins, setLiveLogins] = useState<StaffLoginTrackingItem[]>([]);

  // KYC Queue search/filter/sort
  const [queueFilter, setQueueFilter] = useState<KycQueueQuery>({
    state: "MANUAL_REVIEW",
    q: "",
    document_type: "ALL",
    reason: "",
    min_similarity: "",
    max_similarity: "",
    sort_by: "updated_at",
    sort_dir: "desc",
  });
  const [queue, setQueue] = useState<StaffKYCQueueItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<StaffKYCSessionDetail | null>(null);
  const [decisionNote, setDecisionNote] = useState("");

  // Biometric logins tab
  const [logins, setLogins] = useState<StaffLoginTrackingItem[]>([]);
  const [loginQuery, setLoginQuery] = useState("");
  const [loginStatusFilter, setLoginStatusFilter] = useState("ALL");

  // Agents ABAC tab
  const [agents, setAgents] = useState<StaffAgentItem[]>([]);
  const [agentQuery, setAgentQuery] = useState("");
  const [agentRoleFilter, setAgentRoleFilter] = useState("ALL");
  const [newAgentUsername, setNewAgentUsername] = useState("");
  const [newAgentPassword, setNewAgentPassword] = useState("");
  const [newAgentRole, setNewAgentRole] = useState<StaffRole>("REVIEWER");
  const [newAgentDept, setNewAgentDept] = useState<StaffDepartment>("KYC_OPERATIONS");
  const [newAgentWilaya, setNewAgentWilaya] = useState("ALL");
  const [newAgentClearance, setNewAgentClearance] = useState(2);
  const [newAgentPerms, setNewAgentPerms] = useState<string[]>([
    "kyc:read",
    "kyc:decide",
    "ai_scores:read",
    "documents:inspect",
    "logins:read",
    "audit:read",
  ]);
  const [createdAgent, setCreatedAgent] = useState<CreateStaffAgentResponse | null>(null);

  // Audit tab
  const [auditEvents, setAuditEvents] = useState<StaffAuditEvent[]>([]);
  const [auditQuery, setAuditQuery] = useState("");
  const [auditTypeFilter, setAuditTypeFilter] = useState("ALL");

  const hasPerm = useCallback(
    (perm: string) => Boolean(session && (session.role === "ADMIN" || session.permissions.includes(perm))),
    [session],
  );

  // HTTP 401 from the DEC-026 views: same as Sign Out (token is only held in memory).
  const handleUnauthorized = useCallback(() => {
    setSession(null);
    setLoginError("Your session has expired. Please sign in again.");
  }, []);

  const openKycSession = useCallback((sessionId: string) => {
    setSelectedId(sessionId);
    setTab("queue");
  }, []);

  // Live SSE Telemetry stream
  useEffect(() => {
    if (!session) return;
    setSseStatus("Connecting SSE...");
    const unsubscribe = subscribeTelemetryStream(
      session.access_token,
      (payload) => {
        setSummary(payload.summary);
        setLiveSessions(payload.recent_sessions);
        setLiveLogins(payload.recent_logins);
        setSseStatus("Live SSE Connected");
      },
      (err) => setSseStatus(`SSE warning: ${err}`),
    );
    return unsubscribe;
  }, [session]);

  const loadQueue = useCallback(async () => {
    if (!session) return;
    try {
      const items = await fetchKycQueue(session.access_token, queueFilter);
      setQueue(items);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  }, [session, queueFilter]);

  useEffect(() => {
    if (session && tab === "queue") {
      void loadQueue();
    }
  }, [session, tab, loadQueue]);

  useEffect(() => {
    if (!session || !selectedId) {
      setDetail(null);
      return;
    }
    void fetchKycSessionDetail(session.access_token, selectedId)
      .then(setDetail)
      .catch((e) => setActionError(e instanceof Error ? e.message : String(e)));
  }, [session, selectedId]);

  const loadLogins = useCallback(async () => {
    if (!session || !hasPerm("logins:read")) return;
    try {
      const items = await fetchLogins(session.access_token, { q: loginQuery, status: loginStatusFilter });
      setLogins(items);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  }, [session, hasPerm, loginQuery, loginStatusFilter]);

  useEffect(() => {
    if (session && tab === "logins") void loadLogins();
  }, [session, tab, loadLogins]);

  const loadAgents = useCallback(async () => {
    if (!session || !hasPerm("staff:manage")) return;
    try {
      const items = await fetchStaffAgents(session.access_token, { q: agentQuery, role: agentRoleFilter });
      setAgents(items);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  }, [session, hasPerm, agentQuery, agentRoleFilter]);

  useEffect(() => {
    if (session && tab === "agents") void loadAgents();
  }, [session, tab, loadAgents]);

  const loadAudit = useCallback(async () => {
    if (!session || !hasPerm("audit:read")) return;
    try {
      const items = await fetchAuditEvents(session.access_token, { q: auditQuery, event_type: auditTypeFilter });
      setAuditEvents(items);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  }, [session, hasPerm, auditQuery, auditTypeFilter]);

  useEffect(() => {
    if (session && tab === "audit") void loadAudit();
  }, [session, tab, loadAudit]);

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setLoginError(null);
    setLoggingIn(true);
    try {
      const tok = await staffLogin(username.trim(), password, totpCode.trim());
      setSession(tok);
      setTab(tok.role === "ADMIN" || tok.permissions.includes("kyc:read") ? "dashboard" : "telemetry");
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
      await loadQueue();
      const updated = await fetchKycSessionDetail(session.access_token, detail.session_id);
      setDetail(updated);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Decision failed");
    }
  }

  async function handleUnlockUser(userId: string) {
    if (!session) return;
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await unlockCustomerAccount(session.access_token, userId);
      setActionMessage(`Unlocked user ${res.user_id} (status=${res.status}).`);
      if (detail?.session_id) {
        setDetail(await fetchKycSessionDetail(session.access_token, detail.session_id));
      }
      if (tab === "logins") await loadLogins();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Unlock failed");
    }
  }

  async function handleCreateAgent(e: FormEvent) {
    e.preventDefault();
    if (!session) return;
    setActionError(null);
    setActionMessage(null);
    setCreatedAgent(null);
    try {
      const created = await createStaffAgent(session.access_token, {
        username: newAgentUsername.trim(),
        password: newAgentPassword,
        role: newAgentRole,
        department: newAgentDept,
        wilaya_scope: newAgentWilaya.trim() || "ALL",
        clearance_level: newAgentClearance,
        permissions: newAgentPerms,
      });
      setCreatedAgent(created);
      setActionMessage(`Created staff agent ${created.username} (${created.role}, L${created.clearance_level}).`);
      setNewAgentUsername("");
      setNewAgentPassword("");
      await loadAgents();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Agent creation failed");
    }
  }

  async function handleToggleAgentActive(agent: StaffAgentItem) {
    if (!session) return;
    setActionError(null);
    try {
      await updateStaffAgent(session.access_token, agent.staff_id, { active: !agent.active });
      await loadAgents();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Update failed");
    }
  }

  if (!session) {
    return (
      <div className="login-shell">
        <form className="card login-card" onSubmit={handleLogin}>
          <h2>BEA Staff Operations Portal</h2>
          <p className="muted">ABAC-protected review, AI telemetry, and identity inspection console.</p>
          {loginError && <div className="error-banner">{loginError}</div>}
          <div className="field">
            <label htmlFor="username">Staff Username</label>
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
          <button className="btn btn-primary" type="submit" disabled={loggingIn} style={{ width: "100%" }}>
            {loggingIn ? "Authenticating..." : "Sign In"}
          </button>
        </form>
      </div>
    );
  }

  const pipe = detail?.pipeline_result as Record<string, unknown> | null;
  const ver = detail?.verification_result as Record<string, unknown> | null;
  const thresholds = (pipe?.thresholds as Record<string, unknown> | undefined) ?? {};
  const stages = Array.isArray(pipe?.stages) ? (pipe.stages as StageEntry[]) : [];
  const repro = (pipe?.reproducibility as Record<string, unknown> | undefined) ?? null;
  const totalLatency = typeof pipe?.latency_ms === "number" ? pipe.latency_ms : 0;
  const docMeta = detail?.document_metadata as Record<string, unknown> | null;
  const cardValidations = (docMeta?.card_validations as Record<string, Record<string, unknown>> | undefined) ?? null;
  const mrzData = (docMeta?.mrz_data as Record<string, unknown> | undefined) ?? null;
  const mrzFields = (mrzData?.fields as Record<string, unknown> | undefined) ?? null;

  return (
    <div>
      <header className="topbar">
        <div>
          <h1>BEA Biometric KYC — Staff Operations Portal</h1>
        </div>
        <div className="topbar-meta">
          <span className="badge badge-info">{sseStatus}</span>
          <span>
            <strong>{session.username}</strong> ({session.role} · {session.department} · L{session.clearance_level})
          </span>
          <button className="btn btn-ghost" type="button" onClick={() => setSession(null)}>
            Sign Out
          </button>
        </div>
      </header>

      <main className="container">
        <div className="tabs">
          {hasPerm("kyc:read") && (
            <button className={`tab-btn ${tab === "dashboard" ? "active" : ""}`} onClick={() => setTab("dashboard")}>
              Dashboard
            </button>
          )}
          {hasPerm("accounts:read") && (
            <button className={`tab-btn ${tab === "accounts" ? "active" : ""}`} onClick={() => setTab("accounts")}>
              Accounts
            </button>
          )}
          {hasPerm("transactions:read") && (
            <button className={`tab-btn ${tab === "transactions" ? "active" : ""}`} onClick={() => setTab("transactions")}>
              Transactions
            </button>
          )}
          <button className={`tab-btn ${tab === "telemetry" ? "active" : ""}`} onClick={() => setTab("telemetry")}>
            Live Onboardings &amp; Logins
          </button>
          <button className={`tab-btn ${tab === "queue" ? "active" : ""}`} onClick={() => setTab("queue")}>
            KYC Review &amp; AI Inspector
          </button>
          {hasPerm("logins:read") && (
            <button className={`tab-btn ${tab === "logins" ? "active" : ""}`} onClick={() => setTab("logins")}>
              Biometric Logins
            </button>
          )}
          {hasPerm("staff:manage") && (
            <button className={`tab-btn ${tab === "agents" ? "active" : ""}`} onClick={() => setTab("agents")}>
              Agents &amp; ABAC
            </button>
          )}
          {hasPerm("audit:read") && (
            <button className={`tab-btn ${tab === "audit" ? "active" : ""}`} onClick={() => setTab("audit")}>
              Audit Log
            </button>
          )}
        </div>

        {actionError && <div className="error-banner">{actionError}</div>}
        {actionMessage && <div className="status-banner">{actionMessage}</div>}

        {tab === "dashboard" && (
          <Dashboard
            token={session.access_token}
            hasPerm={hasPerm}
            onUnauthorized={handleUnauthorized}
            onOpenQueue={() => {
              setQueueFilter((f) => ({ ...f, state: "MANUAL_REVIEW" }));
              setTab("queue");
            }}
          />
        )}

        {tab === "accounts" && (
          <Accounts
            token={session.access_token}
            hasPerm={hasPerm}
            onUnauthorized={handleUnauthorized}
            onOpenKycSession={openKycSession}
          />
        )}

        {tab === "transactions" && (
          <Transactions token={session.access_token} hasPerm={hasPerm} onUnauthorized={handleUnauthorized} />
        )}

        {tab === "telemetry" && (
          <div>
            {summary && (
              <div className="kpi-grid">
                <div className="kpi-card">
                  <div className="diag-label">Manual Review Queue</div>
                  <div className="kpi-value">{summary.manual_review_count}</div>
                </div>
                <div className="kpi-card">
                  <div className="diag-label">In Progress</div>
                  <div className="kpi-value">{summary.in_progress_count}</div>
                </div>
                <div className="kpi-card">
                  <div className="diag-label">Approved / Submitted</div>
                  <div className="kpi-value">
                    {summary.approved_count} / {summary.submitted_count}
                  </div>
                </div>
                <div className="kpi-card">
                  <div className="diag-label">Rejected</div>
                  <div className="kpi-value">{summary.rejected_count}</div>
                </div>
                <div className="kpi-card">
                  <div className="diag-label">Biometric Logins (24h)</div>
                  <div className="kpi-value">
                    {summary.total_logins_24h}{" "}
                    <span className="muted">({summary.approved_logins_24h} ok)</span>
                  </div>
                </div>
                <div className="kpi-card">
                  <div className="diag-label">Locked Accounts</div>
                  <div className="kpi-value">{summary.locked_users_count}</div>
                </div>
              </div>
            )}

            <div className="grid-equal">
              <section className="card">
                <h3>Live Onboarding Activity</h3>
                <table className="audit-table">
                  <thead>
                    <tr>
                      <th>Session</th>
                      <th>State</th>
                      <th>AI Decision</th>
                      <th>Updated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {liveSessions.map((s) => (
                      <tr key={s.session_id}>
                        <td>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "3px 8px", fontSize: "0.78rem" }}
                            onClick={() => {
                              setSelectedId(s.session_id);
                              setTab("queue");
                            }}
                          >
                            {s.session_id}
                          </button>
                        </td>
                        <td>
                          <span className={badgeClass(s.state)}>{s.state}</span>
                        </td>
                        <td>{String((s.pipeline_result as Record<string, unknown> | null)?.reason ?? "-")}</td>
                        <td>{new Date(s.updated_at).toLocaleTimeString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>

              <section className="card">
                <h3>Live Biometric Login Activity</h3>
                <table className="audit-table">
                  <thead>
                    <tr>
                      <th>Customer</th>
                      <th>Status</th>
                      <th>Attempts</th>
                      <th>Issued</th>
                    </tr>
                  </thead>
                  <tbody>
                    {liveLogins.map((l) => (
                      <tr key={l.login_verification_id}>
                        <td>
                          <div>
                            <strong>{l.customer_number ?? l.user_id}</strong>
                          </div>
                          <div className="muted">{l.email ?? "-"}</div>
                        </td>
                        <td>
                          <span className={badgeClass(l.status)}>{l.status}</span>
                        </td>
                        <td>{l.attempts}</td>
                        <td>{new Date(l.issued_at).toLocaleTimeString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            </div>
          </div>
        )}

        {tab === "queue" && (
          <div>
            <section className="card" style={{ marginBottom: 14 }}>
              <div className="filter-bar">
                <div className="field">
                  <label>Search (ID / Name / Email / BEA-# / Reason)</label>
                  <input
                    value={queueFilter.q ?? ""}
                    onChange={(e) => setQueueFilter({ ...queueFilter, q: e.target.value })}
                    placeholder="kyc_sess_..., BEA-..., KHELIFI..."
                  />
                </div>
                <div className="field">
                  <label>State</label>
                  <select
                    value={queueFilter.state}
                    onChange={(e) => setQueueFilter({ ...queueFilter, state: e.target.value })}
                  >
                    <option value="ALL">ALL</option>
                    <option value="MANUAL_REVIEW">MANUAL_REVIEW</option>
                    <option value="BIOMETRIC_APPROVED">BIOMETRIC_APPROVED</option>
                    <option value="BIOMETRIC_REJECTED">BIOMETRIC_REJECTED</option>
                    <option value="SUBMITTED">SUBMITTED</option>
                    <option value="DOCUMENTS_SUBMITTED">DOCUMENTS_SUBMITTED</option>
                    <option value="BIOMETRIC_PENDING">BIOMETRIC_PENDING</option>
                    <option value="CREATED">CREATED</option>
                  </select>
                </div>
                <div className="field">
                  <label>Document Type</label>
                  <select
                    value={queueFilter.document_type}
                    onChange={(e) => setQueueFilter({ ...queueFilter, document_type: e.target.value })}
                  >
                    <option value="ALL">ALL</option>
                    <option value="national_id">national_id</option>
                    <option value="passport">passport</option>
                  </select>
                </div>
                <div className="field">
                  <label>Min / Max Similarity</label>
                  <div style={{ display: "flex", gap: 6 }}>
                    <input
                      style={{ width: "50%" }}
                      placeholder="0.0"
                      value={queueFilter.min_similarity ?? ""}
                      onChange={(e) => setQueueFilter({ ...queueFilter, min_similarity: e.target.value })}
                    />
                    <input
                      style={{ width: "50%" }}
                      placeholder="1.0"
                      value={queueFilter.max_similarity ?? ""}
                      onChange={(e) => setQueueFilter({ ...queueFilter, max_similarity: e.target.value })}
                    />
                  </div>
                </div>
                <div className="field">
                  <label>Sort By</label>
                  <select
                    value={queueFilter.sort_by}
                    onChange={(e) => setQueueFilter({ ...queueFilter, sort_by: e.target.value })}
                  >
                    <option value="updated_at">Updated Time</option>
                    <option value="created_at">Created Time</option>
                    <option value="face_similarity">Face Similarity</option>
                    <option value="liveness_score">Liveness Score</option>
                    <option value="quality_score">Quality Score</option>
                  </select>
                </div>
                <div className="field">
                  <label>Direction</label>
                  <select
                    value={queueFilter.sort_dir}
                    onChange={(e) => setQueueFilter({ ...queueFilter, sort_dir: e.target.value })}
                  >
                    <option value="desc">Descending</option>
                    <option value="asc">Ascending</option>
                  </select>
                </div>
                <button className="btn btn-primary" type="button" onClick={() => void loadQueue()}>
                  Apply Filters
                </button>
              </div>
            </section>

            <div className="grid-2">
              <section className="card queue-list">
                <h3>Sessions ({queue.length})</h3>
                {queue.length === 0 ? (
                  <p className="muted">No sessions match current filters.</p>
                ) : (
                  queue.map((item) => (
                    <button
                      key={item.session_id}
                      type="button"
                      className={`queue-item ${selectedId === item.session_id ? "selected" : ""}`}
                      onClick={() => setSelectedId(item.session_id)}
                    >
                      <div>
                        <strong>{item.session_id}</strong> <span className={badgeClass(item.state)}>{item.state}</span>
                      </div>
                      <div className="muted">Owner: {item.owner_user_id}</div>
                      <div className="muted">
                        Reason: {String((item.pipeline_result as Record<string, unknown> | null)?.reason ?? "-")}
                      </div>
                      <div className="muted">{new Date(item.updated_at).toLocaleString()}</div>
                    </button>
                  ))
                )}
              </section>

              <section className="card">
                {!detail ? (
                  <p className="muted">Select a KYC session to inspect documents, MRZ, and every AI pipeline layer.</p>
                ) : (
                  <div>
                    <div className="layer-header">
                      <h3 style={{ margin: 0 }}>
                        {detail.session_id} <span className={badgeClass(detail.state)}>{detail.state}</span>
                      </h3>
                      <span className="muted">Total AI Latency: {totalLatency.toFixed(1)} ms</span>
                    </div>

                    {detail.owner_profile && (
                      <div className="diag-banner" style={{ marginTop: 10 }}>
                        <strong>Customer Account:</strong> {detail.owner_profile.customer_number} |{" "}
                        {detail.owner_profile.full_name ?? "-"} | {detail.owner_profile.email ?? "-"}{" "}
                        <span className={badgeClass(detail.owner_profile.status)}>{detail.owner_profile.status}</span>
                        {detail.owner_profile.status === "LOCKED_REVERIFY" && hasPerm("users:unlock") && (
                          <button
                            type="button"
                            className="btn btn-primary"
                            style={{ marginLeft: 10, padding: "4px 10px" }}
                            onClick={() => void handleUnlockUser(detail.owner_profile!.user_id)}
                          >
                            Unlock Customer
                          </button>
                        )}
                      </div>
                    )}

                    {/* Real AI Scores */}
                    {hasPerm("ai_scores:read") && pipe ? (
                      <>
                        <div className="diag-banner warn">
                          <strong>AI Decision:</strong>{" "}
                          <span className={badgeClass(String(pipe.decision ?? ver?.overall_status))}>
                            {String(pipe.decision ?? ver?.overall_status ?? detail.state)}
                          </span>{" "}
                          — {String(pipe.reason ?? ver?.reason ?? "-")}
                        </div>
                        <div className="diag-grid">
                          <ScoreCard
                            label="Face Similarity (SFace)"
                            value={pipe.face_similarity}
                            threshold={Number(thresholds.match ?? thresholds.identity_match_threshold ?? 0.363)}
                            calibrated={Boolean(pipe.thresholds_calibrated)}
                          />
                          <ScoreCard
                            label="Passive Liveness (MiniFASNet)"
                            value={pipe.liveness_score}
                            threshold={Number(thresholds.liveness ?? thresholds.liveness_score_threshold ?? 0.5)}
                            calibrated={Boolean(pipe.thresholds_calibrated)}
                          />
                          <ScoreCard
                            label="Image Quality"
                            value={pipe.quality_score}
                            threshold={Number(thresholds.quality ?? thresholds.minimum_quality_score ?? 0.5)}
                            calibrated={Boolean(pipe.thresholds_calibrated)}
                          />
                        </div>

                        <h4>In-Depth AI Pipeline Layers ({stages.length} stages)</h4>
                        {stages.map((st, idx) => {
                          const lat = typeof st.latency_ms === "number" ? st.latency_ms : 0;
                          const latPct = totalLatency > 0 ? Math.min(100, (lat / totalLatency) * 100) : 0;
                          return (
                            <div className="layer-card" key={`${st.branch}-${st.stage}-${idx}`}>
                              <div className="layer-header">
                                <div>
                                  <span className="badge">{st.branch ?? "pipeline"}</span>{" "}
                                  <strong>{st.stage ?? `layer_${idx}`}</strong>
                                </div>
                                <div>
                                  <span className={badgeClass(st.status)}>{st.status ?? "-"}</span>{" "}
                                  <span className="muted">{lat.toFixed(2)} ms ({latPct.toFixed(0)}%)</span>
                                </div>
                              </div>
                              <div className="muted" style={{ marginTop: 4 }}>
                                {st.detail || st.reason || "-"}
                              </div>
                              {st.data && Object.keys(st.data).length > 0 && (
                                <pre className="json-box" style={{ marginTop: 6, padding: 8 }}>
                                  {JSON.stringify(st.data, null, 2)}
                                </pre>
                              )}
                            </div>
                          );
                        })}

                        {repro && Boolean(repro.python_version) && (
                          <div className="diag-banner">
                            <strong>Pipeline Reproducibility:</strong> Python {String(repro.python_version)} · OpenCV{" "}
                            {String(repro.opencv_version)} · Models Verified:{" "}
                            <span className={badgeClass(repro.models_verified ? "PASS" : "FAIL")}>
                              {String(repro.models_verified)}
                            </span>
                          </div>
                        )}
                      </>
                    ) : (
                      <div className="diag-banner warn">
                        Raw AI scores are restricted by your ABAC policy (requires <code>ai_scores:read</code>).
                      </div>
                    )}

                    {/* Documents & Inspections */}
                    {hasPerm("documents:inspect") && docMeta && (
                      <div style={{ marginTop: 14 }}>
                        <h4>Document &amp; MRZ Inspection</h4>
                        <div className="diag-grid">
                          <div className="diag-card">
                            <div className="diag-label">Document Metadata</div>
                            <div>Type: {String(docMeta.document_type ?? "-")}</div>
                            <div>Country: {String(docMeta.document_country ?? "-")}</div>
                            <div>Sides: {Array.isArray(docMeta.sides_received) ? docMeta.sides_received.join(", ") : "-"}</div>
                          </div>
                          {cardValidations?.front && (
                            <div className="diag-card">
                              <div className="diag-label">Front Card AI Check</div>
                              <div>Quality: {String(cardValidations.front.quality ?? "-")}</div>
                              <div>Face Score: {fmtScore(cardValidations.front.face_score)}</div>
                              <div className="muted">BBox: {JSON.stringify(cardValidations.front.portrait_bbox)}</div>
                            </div>
                          )}
                          {cardValidations?.back && (
                            <div className="diag-card">
                              <div className="diag-label">Back Card Check</div>
                              <div>Quality: {String(cardValidations.back.quality ?? "-")}</div>
                              <div>Sharpness: {String(cardValidations.back.sharpness ?? "-")}</div>
                              <div>Brightness: {String(cardValidations.back.brightness ?? "-")}</div>
                            </div>
                          )}
                          {mrzData && (
                            <div className="diag-card">
                              <div className="diag-label">MRZ OCR ({String(mrzData.status)})</div>
                              {mrzFields ? (
                                <>
                                  <div>
                                    {String(mrzFields.surname)} {String(mrzFields.given_names)}
                                  </div>
                                  <div>Doc: {String(mrzFields.document_number)}</div>
                                  <div>DOB: {String(mrzFields.date_of_birth)}</div>
                                  <span className={badgeClass(mrzFields.checksum_valid ? "PASS" : "FAIL")}>
                                    {mrzFields.checksum_valid ? "ICAO VALID" : "CHECKSUM MISMATCH"}
                                  </span>
                                </>
                              ) : (
                                <div className="muted">{String(mrzData.detail ?? "-")}</div>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {/* Evidence images kept for this dossier (DEC-026) */}
                    {hasPerm("evidence:read") && (
                      <div style={{ marginTop: 14 }}>
                        <h4>Evidence Images (ID recto / verso &amp; liveness frames)</h4>
                        <SubjectEvidenceGallery
                          key={detail.session_id}
                          token={session.access_token}
                          subjectId={detail.session_id}
                          onUnauthorized={handleUnauthorized}
                        />
                      </div>
                    )}

                    {/* Staff Decision */}
                    {hasPerm("kyc:decide") &&
                      (detail.state === "MANUAL_REVIEW" ||
                        ((session.role === "ADMIN" || session.role === "SUPERVISOR") &&
                          detail.state === "BIOMETRIC_REJECTED")) && (
                        <div style={{ marginTop: 16 }}>
                          <div className="field">
                            <label htmlFor="decision-note">Review Decision Note (min 3 chars)</label>
                            <textarea
                              id="decision-note"
                              rows={3}
                              value={decisionNote}
                              onChange={(e) => setDecisionNote(e.target.value)}
                              placeholder="Document inspection and AI layer assessment..."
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

                    <details className="raw-json">
                      <summary>Raw Session JSON &amp; Audit Events ({detail.audit_events.length})</summary>
                      <pre className="json-box">{JSON.stringify(detail, null, 2)}</pre>
                    </details>
                  </div>
                )}
              </section>
            </div>
          </div>
        )}

        {tab === "logins" && hasPerm("logins:read") && (
          <section className="card">
            <div className="filter-bar">
              <div className="field">
                <label>Search Customer / Verification ID</label>
                <input
                  value={loginQuery}
                  onChange={(e) => setLoginQuery(e.target.value)}
                  placeholder="BEA-..., email, lver_..."
                />
              </div>
              <div className="field">
                <label>Status</label>
                <select value={loginStatusFilter} onChange={(e) => setLoginStatusFilter(e.target.value)}>
                  <option value="ALL">ALL</option>
                  <option value="APPROVED">APPROVED</option>
                  <option value="CONSUMED">CONSUMED</option>
                  <option value="REJECTED">REJECTED</option>
                  <option value="RETRY">RETRY</option>
                  <option value="ISSUED">ISSUED</option>
                </select>
              </div>
              <button className="btn btn-primary" type="button" onClick={() => void loadLogins()}>
                Refresh Logins
              </button>
            </div>

            <table className="audit-table">
              <thead>
                <tr>
                  <th>Verification</th>
                  <th>Customer</th>
                  <th>Login Status</th>
                  <th>Account Status</th>
                  <th>Attempts</th>
                  <th>Issued</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {logins.map((l) => (
                  <tr key={l.login_verification_id}>
                    <td>{l.login_verification_id}</td>
                    <td>
                      <div>
                        <strong>{l.customer_number ?? l.user_id}</strong>
                      </div>
                      <div className="muted">{l.email ?? "-"}</div>
                    </td>
                    <td>
                      <span className={badgeClass(l.status)}>{l.status}</span>
                    </td>
                    <td>
                      <span className={badgeClass(l.user_status ?? undefined)}>{l.user_status ?? "-"}</span>
                    </td>
                    <td>{l.attempts}</td>
                    <td>{new Date(l.issued_at).toLocaleString()}</td>
                    <td>
                      {l.user_status === "LOCKED_REVERIFY" && hasPerm("users:unlock") && (
                        <button
                          type="button"
                          className="btn btn-primary"
                          onClick={() => void handleUnlockUser(l.user_id)}
                        >
                          Unlock
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {tab === "agents" && hasPerm("staff:manage") && (
          <div className="grid-2">
            <section className="card">
              <h3>Create Staff Agent (ABAC)</h3>
              <form onSubmit={handleCreateAgent}>
                <div className="field">
                  <label>Username</label>
                  <input value={newAgentUsername} onChange={(e) => setNewAgentUsername(e.target.value)} required />
                </div>
                <div className="field">
                  <label>Initial Password (min 8 chars)</label>
                  <input
                    type="password"
                    value={newAgentPassword}
                    onChange={(e) => setNewAgentPassword(e.target.value)}
                    minLength={8}
                    required
                  />
                </div>
                <div className="field">
                  <label>Role</label>
                  <select value={newAgentRole} onChange={(e) => setNewAgentRole(e.target.value as StaffRole)}>
                    <option value="REVIEWER">REVIEWER</option>
                    <option value="SUPERVISOR">SUPERVISOR</option>
                    <option value="AUDITOR">AUDITOR</option>
                    <option value="ADMIN">ADMIN</option>
                  </select>
                </div>
                <div className="field">
                  <label>Department</label>
                  <select value={newAgentDept} onChange={(e) => setNewAgentDept(e.target.value as StaffDepartment)}>
                    <option value="KYC_OPERATIONS">KYC_OPERATIONS</option>
                    <option value="COMPLIANCE">COMPLIANCE</option>
                    <option value="FRAUD_RISK">FRAUD_RISK</option>
                    <option value="IT_ADMIN">IT_ADMIN</option>
                  </select>
                </div>
                <div className="field">
                  <label>Wilaya Scope &amp; Clearance (1–3)</label>
                  <div style={{ display: "flex", gap: 8 }}>
                    <input value={newAgentWilaya} onChange={(e) => setNewAgentWilaya(e.target.value)} />
                    <select
                      value={newAgentClearance}
                      onChange={(e) => setNewAgentClearance(Number(e.target.value))}
                    >
                      <option value={1}>L1</option>
                      <option value={2}>L2</option>
                      <option value={3}>L3</option>
                    </select>
                  </div>
                </div>
                <div className="diag-label">ABAC Permissions</div>
                <div className="perm-grid">
                  {ALL_PERMISSIONS.map((perm) => (
                    <label key={perm} className="perm-chip">
                      <input
                        type="checkbox"
                        checked={newAgentPerms.includes(perm)}
                        onChange={(e) =>
                          setNewAgentPerms((prev) =>
                            e.target.checked ? [...prev, perm] : prev.filter((p) => p !== perm),
                          )
                        }
                      />
                      <span>{perm}</span>
                    </label>
                  ))}
                </div>
                <button className="btn btn-primary" type="submit" style={{ width: "100%" }}>
                  Provision Staff Agent
                </button>
              </form>

              {createdAgent && (
                <div className="diag-banner pass" style={{ marginTop: 12 }}>
                  <div>
                    <strong>TOTP Secret (copy once):</strong> <code>{createdAgent.totp_secret}</code>
                  </div>
                  <div className="muted" style={{ wordBreak: "break-all", marginTop: 4 }}>
                    {createdAgent.otpauth_uri}
                  </div>
                </div>
              )}
            </section>

            <section className="card">
              <div className="filter-bar">
                <div className="field">
                  <label>Search Agents</label>
                  <input value={agentQuery} onChange={(e) => setAgentQuery(e.target.value)} placeholder="username, dept..." />
                </div>
                <div className="field">
                  <label>Role</label>
                  <select value={agentRoleFilter} onChange={(e) => setAgentRoleFilter(e.target.value)}>
                    <option value="ALL">ALL</option>
                    <option value="ADMIN">ADMIN</option>
                    <option value="SUPERVISOR">SUPERVISOR</option>
                    <option value="REVIEWER">REVIEWER</option>
                    <option value="AUDITOR">AUDITOR</option>
                  </select>
                </div>
                <button className="btn btn-primary" type="button" onClick={() => void loadAgents()}>
                  Search
                </button>
              </div>

              <table className="audit-table">
                <thead>
                  <tr>
                    <th>Agent</th>
                    <th>ABAC Attributes</th>
                    <th>Permissions</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {agents.map((a) => (
                    <tr key={a.staff_id}>
                      <td>
                        <strong>{a.username}</strong>
                        <div className="muted">{a.staff_id}</div>
                      </td>
                      <td>
                        <div>
                          <span className="badge badge-info">{a.role}</span> L{a.clearance_level}
                        </div>
                        <div className="muted">
                          {a.department} · {a.wilaya_scope}
                        </div>
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                          {a.permissions.map((p) => (
                            <span key={p} className="badge">
                              {p}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td>
                        <span className={badgeClass(a.active ? "ACTIVE" : "FAIL")}>
                          {a.active ? "ACTIVE" : "DISABLED"}
                        </span>
                      </td>
                      <td>
                        {a.staff_id !== session.staff_id && (
                          <button
                            type="button"
                            className="btn btn-secondary"
                            onClick={() => void handleToggleAgentActive(a)}
                          >
                            {a.active ? "Disable" : "Enable"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
        )}

        {tab === "audit" && hasPerm("audit:read") && (
          <section className="card">
            <div className="filter-bar">
              <div className="field">
                <label>Search Audit Log</label>
                <input
                  value={auditQuery}
                  onChange={(e) => setAuditQuery(e.target.value)}
                  placeholder="event, session, actor, details..."
                />
              </div>
              <div className="field">
                <label>Event Type</label>
                <select value={auditTypeFilter} onChange={(e) => setAuditTypeFilter(e.target.value)}>
                  <option value="ALL">ALL</option>
                  <option value="STAFF_LOGIN_SUCCEEDED">STAFF_LOGIN_SUCCEEDED</option>
                  <option value="STAFF_KYC_APPROVED">STAFF_KYC_APPROVED</option>
                  <option value="STAFF_KYC_REJECTED">STAFF_KYC_REJECTED</option>
                  <option value="STAFF_AGENT_CREATED">STAFF_AGENT_CREATED</option>
                  <option value="STAFF_AGENT_UPDATED">STAFF_AGENT_UPDATED</option>
                  <option value="STAFF_ACCOUNT_UNLOCKED">STAFF_ACCOUNT_UNLOCKED</option>
                  <option value="BIOMETRIC_VERIFICATION_RUN">BIOMETRIC_VERIFICATION_RUN</option>
                </select>
              </div>
              <button className="btn btn-primary" type="button" onClick={() => void loadAudit()}>
                Filter Audit
              </button>
            </div>
            <table className="audit-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Event</th>
                  <th>Actor</th>
                  <th>Session / Resource</th>
                  <th>Transition</th>
                  <th>Details</th>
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
                    <td className="muted">{ev.details ? JSON.stringify(ev.details) : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </main>
    </div>
  );
}
