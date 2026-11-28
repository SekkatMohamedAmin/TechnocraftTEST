export type StaffRole = "ADMIN" | "SUPERVISOR" | "REVIEWER" | "AUDITOR";
export type StaffDepartment = "KYC_OPERATIONS" | "COMPLIANCE" | "FRAUD_RISK" | "IT_ADMIN";

export interface StaffTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  staff_id: string;
  username: string;
  role: StaffRole;
  department: StaffDepartment;
  wilaya_scope: string;
  clearance_level: number;
  permissions: string[];
}

export interface StaffKYCQueueItem {
  session_id: string;
  owner_user_id: string;
  state: string;
  applicant_ref: string | null;
  created_at: string;
  updated_at: string;
  expires_at: string;
  reviewed_by_staff_id: string | null;
  reviewed_at: string | null;
  review_decision_note: string | null;
  verification_result: Record<string, unknown> | null;
  pipeline_result: Record<string, unknown> | null;
}

export interface StaffAuditEvent {
  id: string;
  session_id: string | null;
  actor_user_id: string | null;
  resource_type: string | null;
  resource_id: string | null;
  event_type: string;
  from_state: string | null;
  to_state: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface StaffOwnerProfile {
  user_id: string;
  customer_number: string;
  email: string | null;
  full_name: string | null;
  status: string;
  failed_biometric_logins: number;
}

export interface StaffKYCSessionDetail extends StaffKYCQueueItem {
  document_metadata: Record<string, unknown> | null;
  capture_metadata: Record<string, unknown> | null;
  dossier_id: string | null;
  owner_profile: StaffOwnerProfile | null;
  audit_events: StaffAuditEvent[];
}

export interface StaffDecisionResponse {
  session_id: string;
  state: string;
  reviewed_by_staff_id: string;
  reviewed_at: string;
  review_decision_note: string;
}

export interface StaffAgentItem {
  staff_id: string;
  username: string;
  role: StaffRole;
  department: StaffDepartment;
  wilaya_scope: string;
  clearance_level: number;
  permissions: string[];
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CreateStaffAgentResponse extends StaffAgentItem {
  totp_secret: string;
  otpauth_uri: string;
}

export interface StaffLoginTrackingItem {
  login_verification_id: string;
  user_id: string;
  customer_number: string | null;
  email: string | null;
  full_name: string | null;
  user_status: string | null;
  status: string;
  attempts: number;
  issued_at: string;
  expires_at: string;
  verified_at: string | null;
  result: Record<string, unknown> | null;
}

export interface StaffTelemetrySummary {
  total_sessions: number;
  manual_review_count: number;
  approved_count: number;
  rejected_count: number;
  in_progress_count: number;
  submitted_count: number;
  total_logins_24h: number;
  approved_logins_24h: number;
  rejected_logins_24h: number;
  locked_users_count: number;
}

export interface TelemetryPayload {
  summary: StaffTelemetrySummary;
  recent_sessions: StaffKYCQueueItem[];
  recent_logins: StaffLoginTrackingItem[];
}

export interface KycQueueQuery {
  state?: string;
  q?: string;
  document_type?: string;
  reason?: string;
  min_similarity?: string;
  max_similarity?: string;
  sort_by?: string;
  sort_dir?: string;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

/** Error thrown by `request` for non-2xx responses; `status` lets views handle 401/403/404 explicitly. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;

  constructor(status: number, message: string, code: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function errorFromResponse(res: Response): Promise<ApiError> {
  let message = `HTTP ${res.status}`;
  let code: string | null = null;
  try {
    const data = await res.json();
    message = data?.error?.message || (typeof data?.detail === "string" ? data.detail : null) || message;
    code = typeof data?.error?.code === "string" ? data.error.code : null;
  } catch {
    // ignore non-JSON error body
  }
  return new ApiError(res.status, message, code);
}

async function request<T>(path: string, token?: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type") && init?.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    throw await errorFromResponse(res);
  }
  return (await res.json()) as T;
}

export function staffLogin(username: string, password: string, totpCode: string): Promise<StaffTokenResponse> {
  return request<StaffTokenResponse>("/api/v1/staff/login", undefined, {
    method: "POST",
    body: JSON.stringify({ username, password, totp_code: totpCode }),
  });
}

export function fetchKycQueue(token: string, query: KycQueueQuery): Promise<StaffKYCQueueItem[]> {
  const params = new URLSearchParams({ limit: "100" });
  if (query.state) params.set("state", query.state);
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.document_type && query.document_type !== "ALL") params.set("document_type", query.document_type);
  if (query.reason?.trim()) params.set("reason", query.reason.trim());
  if (query.min_similarity?.trim()) params.set("min_similarity", query.min_similarity.trim());
  if (query.max_similarity?.trim()) params.set("max_similarity", query.max_similarity.trim());
  if (query.sort_by) params.set("sort_by", query.sort_by);
  if (query.sort_dir) params.set("sort_dir", query.sort_dir);
  return request<StaffKYCQueueItem[]>(`/api/v1/staff/kyc/queue?${params.toString()}`, token);
}

export function fetchKycSessionDetail(token: string, sessionId: string): Promise<StaffKYCSessionDetail> {
  return request<StaffKYCSessionDetail>(`/api/v1/staff/kyc/sessions/${encodeURIComponent(sessionId)}`, token);
}

export function submitKycDecision(
  token: string,
  sessionId: string,
  decision: "APPROVE" | "REJECT",
  note: string,
): Promise<StaffDecisionResponse> {
  return request<StaffDecisionResponse>(`/api/v1/staff/kyc/sessions/${encodeURIComponent(sessionId)}/decision`, token, {
    method: "POST",
    body: JSON.stringify({ decision, note }),
  });
}

export function fetchAuditEvents(
  token: string,
  opts: { q?: string; event_type?: string; sort_dir?: string } = {},
): Promise<StaffAuditEvent[]> {
  const params = new URLSearchParams({ limit: "150" });
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.event_type && opts.event_type !== "ALL") params.set("event_type", opts.event_type);
  if (opts.sort_dir) params.set("sort_dir", opts.sort_dir);
  return request<StaffAuditEvent[]>(`/api/v1/staff/audit/events?${params.toString()}`, token);
}

export function fetchLogins(
  token: string,
  opts: { q?: string; status?: string; sort_dir?: string } = {},
): Promise<StaffLoginTrackingItem[]> {
  const params = new URLSearchParams({ limit: "100" });
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.status && opts.status !== "ALL") params.set("status", opts.status);
  if (opts.sort_dir) params.set("sort_dir", opts.sort_dir);
  return request<StaffLoginTrackingItem[]>(`/api/v1/staff/logins?${params.toString()}`, token);
}

export function unlockCustomerAccount(token: string, userId: string): Promise<{ user_id: string; status: string }> {
  return request<{ user_id: string; status: string }>(
    `/api/v1/staff/users/${encodeURIComponent(userId)}/unlock`,
    token,
    { method: "POST" },
  );
}

export function fetchStaffAgents(
  token: string,
  opts: { q?: string; role?: string; department?: string } = {},
): Promise<StaffAgentItem[]> {
  const params = new URLSearchParams();
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.role && opts.role !== "ALL") params.set("role", opts.role);
  if (opts.department && opts.department !== "ALL") params.set("department", opts.department);
  return request<StaffAgentItem[]>(`/api/v1/staff/agents?${params.toString()}`, token);
}

export function createStaffAgent(
  token: string,
  payload: {
    username: string;
    password: string;
    role: StaffRole;
    department: StaffDepartment;
    wilaya_scope: string;
    clearance_level: number;
    permissions: string[];
  },
): Promise<CreateStaffAgentResponse> {
  return request<CreateStaffAgentResponse>("/api/v1/staff/agents", token, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateStaffAgent(
  token: string,
  staffId: string,
  payload: Partial<{
    role: StaffRole;
    department: StaffDepartment;
    wilaya_scope: string;
    clearance_level: number;
    permissions: string[];
    active: boolean;
  }>,
): Promise<StaffAgentItem> {
  return request<StaffAgentItem>(`/api/v1/staff/agents/${encodeURIComponent(staffId)}`, token, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function subscribeTelemetryStream(
  token: string,
  onUpdate: (data: TelemetryPayload) => void,
  onError: (err: string) => void,
): () => void {
  const controller = new AbortController();

  async function connect() {
    try {
      const res = await fetch(`${API_BASE}/api/v1/staff/telemetry/stream`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        onError(`SSE HTTP ${res.status}`);
        return;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (!controller.signal.aborted) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() ?? "";
        for (const rawEvent of events) {
          const lines = rawEvent.split("\n");
          const dataLine = lines.find((line) => line.startsWith("data:"));
          if (dataLine) {
            const payload = dataLine.slice(5).trim();
            if (payload) {
              onUpdate(JSON.parse(payload) as TelemetryPayload);
            }
          }
        }
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        onError(err instanceof Error ? err.message : "SSE disconnected");
      }
    }
  }

  void connect();
  return () => controller.abort();
}

// ---------------------------------------------------------------------------
// Staff portal insights (DEC-026, API_CONTRACT.md section 13). Mirrors backend/app/schemas/staff_insights.py.
// Money amounts are decimal strings; datetimes are ISO-8601 strings; `day` is an ISO date (YYYY-MM-DD).
// ---------------------------------------------------------------------------

export interface SeriesPoint {
  day: string;
  value: number;
}

export interface CountByKey {
  key: string;
  count: number;
  amount?: string | null;
}

export interface DashboardKyc {
  started: number;
  approved: number;
  rejected: number;
  manual_review_backlog: number;
  in_progress: number;
  expired: number;
  approval_rate: number | null;
  started_per_day: SeriesPoint[];
  decided_per_day: SeriesPoint[];
}

export interface DashboardAccounts {
  total: number;
  new_in_period: number;
  locked: number;
  enrolled: number;
  new_per_day: SeriesPoint[];
}

export interface DashboardTransactions {
  count: number;
  volume: string;
  average: string | null;
  by_type: CountByKey[];
  rejected_attempts: number;
  rejection_reasons: CountByKey[];
  top_merchants: CountByKey[];
  volume_per_day: SeriesPoint[];
  count_per_day: SeriesPoint[];
}

export interface DashboardResponse {
  period_days: number;
  generated_at: string;
  currency: string;
  kyc: DashboardKyc;
  accounts: DashboardAccounts;
  transactions?: DashboardTransactions | null; // needs transactions:read
  evidence_images?: number | null; // needs evidence:read
  demo_rows: number;
}

export interface AccountListItem {
  user_id: string;
  customer_number: string;
  full_name: string | null;
  phone_masked: string | null;
  email: string | null;
  status: string;
  created_at: string;
  balance: string | null;
  kyc_state: string | null;
  enrolled: boolean;
  failed_biometric_logins: number;
  is_demo: boolean;
}

export interface AccountListResponse {
  total: number;
  items: AccountListItem[];
}

export type EvidenceKind = "ID_FRONT" | "ID_BACK" | "LIVE_FRAME" | "STEP_UP_FRAME";

export interface EvidenceItem {
  evidence_id: string;
  subject_type: string;
  subject_id: string;
  kind: EvidenceKind | string;
  index: number;
  width: number;
  height: number;
  created_at: string;
  expires_at: string;
}

export interface AccountSession {
  session_id: string;
  state: string;
  document_type: string | null;
  created_at: string;
  updated_at: string;
}

export interface StaffTransactionItem {
  transaction_id: string;
  reference: string;
  type: string;
  created_at: string;
  amount: string;
  currency: string;
  payer_user_id: string;
  payer_name: string;
  payer_customer_number: string | null;
  payee_kind: string;
  payee_id: string;
  payee_name: string;
  note: string | null;
  factors: string[];
  liveness_status: string | null;
  face_match_status: string | null;
  risk_flags: string[];
  is_demo: boolean;
}

export interface AccountDetail {
  account: AccountListItem;
  phone_number: string | null;
  wallet_status: string | null;
  template_enrolled_at: string | null;
  sessions: AccountSession[];
  transactions?: StaffTransactionItem[] | null; // needs transactions:read
  evidence?: EvidenceItem[] | null; // needs evidence:read
}

export interface StaffTransactionListResponse {
  total: number;
  volume: string;
  items: StaffTransactionItem[];
}

export interface LedgerLine {
  wallet_id: string;
  owner_id: string;
  direction: string;
  amount: string;
  balance_after: string;
}

export interface StepUpCheck {
  status: string;
  method?: string | null;
  score?: number | null; // only with ai_scores:read
}

export interface StaffTransactionDetail {
  transaction: StaffTransactionItem;
  intent_id: string;
  intent_created_at: string | null;
  required_factors: string[];
  otp_verified: boolean;
  verification_id: string;
  verification_status: string | null;
  verification_reason: string | null;
  verified_at: string | null;
  checks: Record<string, StepUpCheck>;
  ledger: LedgerLine[];
  evidence?: EvidenceItem[] | null;
}

export type AttemptStatus = "REJECTED" | "CANCELLED" | "EXPIRED" | "PENDING";

export interface AttemptItem {
  intent_id: string;
  type: string;
  status: AttemptStatus | string;
  failure_reason: string | null;
  amount: string;
  currency: string;
  owner_user_id: string;
  owner_name: string;
  counterparty_kind: string;
  counterparty_name: string;
  risk_flags: string[];
  required_factors: string[];
  created_at: string;
}

export interface AttemptListResponse {
  total: number;
  items: AttemptItem[];
}

export interface EvidenceListResponse {
  items: EvidenceItem[];
  retention_days: number;
}

export interface AccountQuery {
  q?: string;
  status?: string;
  limit?: number;
  offset?: number;
}

export interface TransactionQuery {
  q?: string;
  type?: string;
  min_amount?: string;
  max_amount?: string;
  /** ISO-8601 datetime. */
  since?: string;
  limit?: number;
  offset?: number;
}

function setIf(params: URLSearchParams, key: string, value: string | number | undefined | null): void {
  if (value === undefined || value === null) return;
  const v = String(value).trim();
  if (v && v !== "ALL") params.set(key, v);
}

export function fetchDashboard(token: string, days: number, signal?: AbortSignal): Promise<DashboardResponse> {
  return request<DashboardResponse>(`/api/v1/staff/dashboard?days=${encodeURIComponent(String(days))}`, token, {
    signal,
  });
}

export function fetchAccounts(token: string, query: AccountQuery, signal?: AbortSignal): Promise<AccountListResponse> {
  const params = new URLSearchParams();
  setIf(params, "q", query.q);
  setIf(params, "status", query.status);
  setIf(params, "limit", query.limit ?? 50);
  setIf(params, "offset", query.offset ?? 0);
  return request<AccountListResponse>(`/api/v1/staff/accounts?${params.toString()}`, token, { signal });
}

export function fetchAccountDetail(token: string, userId: string, signal?: AbortSignal): Promise<AccountDetail> {
  return request<AccountDetail>(`/api/v1/staff/accounts/${encodeURIComponent(userId)}`, token, { signal });
}

export function fetchTransactions(
  token: string,
  query: TransactionQuery,
  signal?: AbortSignal,
): Promise<StaffTransactionListResponse> {
  const params = new URLSearchParams();
  setIf(params, "q", query.q);
  setIf(params, "type", query.type);
  setIf(params, "min_amount", query.min_amount);
  setIf(params, "max_amount", query.max_amount);
  setIf(params, "since", query.since);
  setIf(params, "limit", query.limit ?? 50);
  setIf(params, "offset", query.offset ?? 0);
  return request<StaffTransactionListResponse>(`/api/v1/staff/transactions?${params.toString()}`, token, { signal });
}

export function fetchTransactionAttempts(
  token: string,
  opts: { status?: string; limit?: number; offset?: number },
  signal?: AbortSignal,
): Promise<AttemptListResponse> {
  const params = new URLSearchParams();
  setIf(params, "status", opts.status);
  setIf(params, "limit", opts.limit ?? 50);
  setIf(params, "offset", opts.offset ?? 0);
  return request<AttemptListResponse>(`/api/v1/staff/transactions/attempts?${params.toString()}`, token, { signal });
}

export function fetchTransactionDetail(
  token: string,
  transactionId: string,
  signal?: AbortSignal,
): Promise<StaffTransactionDetail> {
  return request<StaffTransactionDetail>(`/api/v1/staff/transactions/${encodeURIComponent(transactionId)}`, token, {
    signal,
  });
}

export function fetchEvidenceList(token: string, subjectId: string, signal?: AbortSignal): Promise<EvidenceListResponse> {
  return request<EvidenceListResponse>(`/api/v1/staff/evidence?subject_id=${encodeURIComponent(subjectId)}`, token, {
    signal,
  });
}

/**
 * Fetches one decrypted evidence image with the bearer header (an <img src> cannot carry it).
 * Every successful call is recorded server-side as an EVIDENCE_VIEWED audit event.
 */
export async function fetchEvidenceImage(token: string, evidenceId: string, signal?: AbortSignal): Promise<Blob> {
  const res = await fetch(`${API_BASE}/api/v1/staff/evidence/${encodeURIComponent(evidenceId)}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    signal,
  });
  if (!res.ok) {
    throw await errorFromResponse(res);
  }
  return res.blob();
}
