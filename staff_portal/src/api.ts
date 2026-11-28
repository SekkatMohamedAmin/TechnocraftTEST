export interface StaffTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  staff_id: string;
  username: string;
  role: "ADMIN" | "REVIEWER";
}

export interface StaffProfile {
  staff_id: string;
  username: string;
  role: "ADMIN" | "REVIEWER";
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

export interface StaffKYCSessionDetail extends StaffKYCQueueItem {
  document_metadata: Record<string, unknown> | null;
  capture_metadata: Record<string, unknown> | null;
  dossier_id: string | null;
  audit_events: StaffAuditEvent[];
}

export interface StaffDecisionResponse {
  session_id: string;
  state: string;
  reviewed_by_staff_id: string;
  reviewed_at: string;
  review_decision_note: string;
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

export function fetchStaffProfile(token: string): Promise<StaffProfile> {
  return request<StaffProfile>("/api/v1/staff/me", token);
}

export function fetchKycQueue(token: string, state = "MANUAL_REVIEW"): Promise<StaffKYCQueueItem[]> {
  return request<StaffKYCQueueItem[]>(`/api/v1/staff/kyc/queue?state=${encodeURIComponent(state)}&limit=50`, token);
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

export function fetchAuditEvents(token: string, limit = 100): Promise<StaffAuditEvent[]> {
  return request<StaffAuditEvent[]>(`/api/v1/staff/audit/events?limit=${limit}`, token);
}

export function unlockCustomerAccount(token: string, userId: string): Promise<{ user_id: string; status: string }> {
  return request<{ user_id: string; status: string }>(
    `/api/v1/staff/users/${encodeURIComponent(userId)}/unlock`,
    token,
    { method: "POST" },
  );
}

export function subscribeKycQueueStream(
  token: string,
  state: string,
  onUpdate: (items: StaffKYCQueueItem[]) => void,
  onError: (err: string) => void,
): () => void {
  const controller = new AbortController();

  async function connect() {
    try {
      const res = await fetch(`${API_BASE}/api/v1/staff/kyc/queue/stream?state=${encodeURIComponent(state)}`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        onError(`SSE connection failed (HTTP ${res.status})`);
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
              onUpdate(JSON.parse(payload) as StaffKYCQueueItem[]);
            }
          }
        }
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        onError(err instanceof Error ? err.message : "SSE stream disconnected");
      }
    }
  }

  void connect();
  return () => controller.abort();
}
