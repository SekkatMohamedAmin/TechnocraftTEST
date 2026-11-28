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
    let message = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      message = data?.error?.message || data?.detail || message;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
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
