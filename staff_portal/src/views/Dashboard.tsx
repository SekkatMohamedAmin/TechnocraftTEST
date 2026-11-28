import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { DashboardResponse, fetchDashboard } from "../api";
import { BarChart, HBarList, LineChart } from "../components/Charts";
import {
  ErrorView,
  Forbidden,
  LoadError,
  Loading,
  ViewProps,
  classifyError,
  formatCount,
  formatDateTime,
  formatMoney,
  humanize,
} from "../ui";

const PERIODS = [7, 14, 30, 90] as const;
const REFRESH_MS = 30_000;

const TYPE_LABELS: Record<string, string> = { QR_PAYMENT: "QR payments", TRANSFER: "Transfers" };

function Kpi({ label, value, sub }: { label: string; value: string; sub?: ReactNode }) {
  return (
    <div className="kpi-card">
      <div className="diag-label">{label}</div>
      <div className="kpi-value">{value}</div>
      {sub && <div className="muted">{sub}</div>}
    </div>
  );
}

export default function Dashboard({ token, hasPerm, onUnauthorized, onOpenQueue }: ViewProps & { onOpenQueue: () => void }) {
  const [days, setDays] = useState<number>(14);
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [error, setError] = useState<LoadError | null>(null);
  const [loading, setLoading] = useState(false);
  const controllerRef = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setLoading(true);
    try {
      const res = await fetchDashboard(token, days, controller.signal);
      if (!controller.signal.aborted) {
        setData(res);
        setError(null);
      }
    } catch (e) {
      const err = classifyError(e, onUnauthorized);
      if (err && !controller.signal.aborted) setError(err);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [token, days, onUnauthorized]);

  // Initial load + whenever the period changes.
  useEffect(() => {
    void load();
    return () => controllerRef.current?.abort();
  }, [load]);

  // Auto-refresh every 30 s while this tab is mounted and the browser tab is visible.
  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, REFRESH_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [load]);

  if (!hasPerm("kyc:read")) return <Forbidden />;

  const kyc = data?.kyc;
  const acc = data?.accounts;
  const tx = data?.transactions ?? null;
  const currency = data?.currency ?? "DZD";

  return (
    <div>
      <section className="card" style={{ marginBottom: 14 }}>
        <div className="layer-header">
          <div className="period-select" role="group" aria-label="Dashboard period">
            {PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                className={`tab-btn ${days === p ? "active" : ""}`}
                aria-pressed={days === p}
                onClick={() => setDays(p)}
              >
                {p} days
              </button>
            ))}
          </div>
          <span className="muted" aria-live="polite">
            {loading ? "Refreshing..." : data ? `Updated ${formatDateTime(data.generated_at)} · auto-refresh every 30 s` : ""}
          </span>
        </div>
      </section>

      {error && <ErrorView error={error} onRetry={() => void load()} />}
      {!data && !error && <Loading label="Loading dashboard..." />}

      {data && kyc && acc && (
        <>
          {data.demo_rows > 0 && (
            <div className="diag-banner warn demo-banner" role="note">
              <strong>Includes {formatCount(data.demo_rows)} synthetic demo rows (dev seed) — not real customers.</strong>
            </div>
          )}

          <h3 className="section-title">Customers &amp; KYC — last {data.period_days} days</h3>
          <div className="kpi-grid">
            <Kpi label="Customers" value={formatCount(acc.total)} sub={`+${formatCount(acc.new_in_period)} new · ${formatCount(acc.enrolled)} enrolled · ${formatCount(acc.locked)} locked`} />
            <Kpi label="KYC Started" value={formatCount(kyc.started)} sub={`${formatCount(kyc.in_progress)} in progress · ${formatCount(kyc.expired)} expired`} />
            <Kpi label="KYC Approved" value={formatCount(kyc.approved)} />
            <Kpi label="KYC Rejected" value={formatCount(kyc.rejected)} />
            <Kpi
              label="Approval Rate"
              value={kyc.approval_rate === null ? "-" : `${(kyc.approval_rate * 100).toFixed(1)}%`}
              sub={kyc.approval_rate === null ? "Nothing decided in this period" : "approved / decided"}
            />
            <Kpi
              label="Manual Review Backlog"
              value={formatCount(kyc.manual_review_backlog)}
              sub={
                <button type="button" className="link-btn" onClick={onOpenQueue}>
                  Open review queue →
                </button>
              }
            />
            {data.evidence_images !== null && data.evidence_images !== undefined && (
              <Kpi label="Evidence Images Kept" value={formatCount(data.evidence_images)} />
            )}
          </div>

          <div className="grid-equal" style={{ marginBottom: 16 }}>
            <section className="card">
              <h3>Onboardings per day</h3>
              <LineChart
                title="KYC onboardings started versus decided per day"
                series={[
                  { label: "Started", color: "var(--chart-1)", points: kyc.started_per_day },
                  { label: "Decided", color: "var(--chart-2)", points: kyc.decided_per_day },
                ]}
              />
            </section>
            <section className="card">
              <h3>New customers per day</h3>
              <BarChart title="New customer accounts per day" points={acc.new_per_day} color="var(--chart-2)" />
            </section>
          </div>

          {tx && (
            <>
              <h3 className="section-title">Transactions — last {data.period_days} days</h3>
              <div className="kpi-grid">
                <Kpi label="Transactions" value={formatCount(tx.count)} />
                <Kpi label="Volume" value={formatMoney(tx.volume, currency)} />
                <Kpi label="Average Amount" value={formatMoney(tx.average, currency)} />
                <Kpi label="Rejected Attempts" value={formatCount(tx.rejected_attempts)} />
              </div>

              <div className="grid-equal" style={{ marginBottom: 16 }}>
                <section className="card">
                  <h3>Volume per day ({currency})</h3>
                  <BarChart
                    title={`Transaction volume per day in ${currency}`}
                    points={tx.volume_per_day}
                    tooltipFormat={(v) => formatMoney(v, currency)}
                  />
                </section>
                <section className="card">
                  <h3>By type</h3>
                  <HBarList
                    title="Transactions by type"
                    items={tx.by_type.map((t) => ({
                      label: TYPE_LABELS[t.key] ?? humanize(t.key),
                      value: Number(t.amount ?? 0),
                      valueLabel: `${formatCount(t.count)} · ${formatMoney(t.amount, currency)}`,
                    }))}
                    emptyLabel="No completed transactions in this period."
                  />
                  <h3 style={{ marginTop: 18 }}>Top merchants</h3>
                  <HBarList
                    title="Top merchants by volume"
                    color="var(--chart-2)"
                    items={tx.top_merchants.map((m) => ({
                      label: m.key,
                      value: Number(m.amount ?? m.count),
                      valueLabel: `${formatCount(m.count)} · ${formatMoney(m.amount, currency)}`,
                    }))}
                    emptyLabel="No merchant payments in this period."
                  />
                  <h3 style={{ marginTop: 18 }}>Rejection reasons</h3>
                  <HBarList
                    title="Rejected transaction attempts by reason"
                    color="var(--reject)"
                    items={tx.rejection_reasons.map((r) => ({ label: humanize(r.key), value: r.count }))}
                    emptyLabel="No rejected attempts in this period."
                  />
                </section>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
