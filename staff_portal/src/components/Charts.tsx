import { SeriesPoint } from "../api";
import { formatDay } from "../ui";

/*
 * Dependency-free inline SVG charts for the staff dashboard (DEC-026).
 * Each chart is an <svg role="img"> with an aria-label summary and per-point <title> tooltips.
 */

const W = 640;
const PAD = { top: 12, right: 14, bottom: 26, left: 52 };

function niceMax(value: number): number {
  if (value <= 0) return 1;
  const exp = Math.pow(10, Math.floor(Math.log10(value)));
  const f = value / exp;
  const nice = f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10;
  return nice * exp;
}

function compact(value: number): string {
  return new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

/** Indices of x-axis labels to draw (at most ~7, always first and last). */
function labelIndices(n: number): number[] {
  if (n <= 0) return [];
  if (n <= 7) return Array.from({ length: n }, (_, i) => i);
  const step = Math.ceil((n - 1) / 6);
  const out: number[] = [];
  for (let i = 0; i < n - 1; i += step) out.push(i);
  out.push(n - 1);
  return out;
}

function YGrid({ max, height, format }: { max: number; height: number; format: (v: number) => string }) {
  const innerH = height - PAD.top - PAD.bottom;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  return (
    <g aria-hidden="true">
      {ticks.map((t) => {
        const y = PAD.top + innerH * (1 - t);
        return (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} className="chart-grid" />
            <text x={PAD.left - 6} y={y + 3} textAnchor="end" className="chart-axis">
              {format(max * t)}
            </text>
          </g>
        );
      })}
    </g>
  );
}

function XLabels({ days, x, height }: { days: string[]; x: (i: number) => number; height: number }) {
  return (
    <g aria-hidden="true">
      {labelIndices(days.length).map((i) => (
        <text key={days[i]} x={x(i)} y={height - 8} textAnchor="middle" className="chart-axis">
          {formatDay(days[i])}
        </text>
      ))}
    </g>
  );
}

export interface LineSeries {
  label: string;
  /** CSS color, e.g. "var(--chart-1)". */
  color: string;
  points: SeriesPoint[];
}

export function LineChart({
  title,
  series,
  height = 210,
  format = compact,
}: {
  title: string;
  series: LineSeries[];
  height?: number;
  format?: (v: number) => string;
}) {
  const days = series[0]?.points.map((p) => p.day) ?? [];
  if (days.length === 0) return <p className="muted">No data for this period.</p>;
  const innerW = W - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;
  const max = niceMax(Math.max(0, ...series.flatMap((s) => s.points.map((p) => p.value))));
  const x = (i: number) => PAD.left + (days.length === 1 ? innerW / 2 : (innerW * i) / (days.length - 1));
  const y = (v: number) => PAD.top + innerH * (1 - v / max);
  const totals = series.map((s) => `${s.label}: ${format(s.points.reduce((a, p) => a + p.value, 0))}`).join(", ");

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${height}`} role="img" aria-label={`${title}. Totals over ${days.length} days: ${totals}.`}>
        <YGrid max={max} height={height} format={format} />
        {series.map((s, si) => {
          const path = s.points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
          const area = `${path} L${x(s.points.length - 1).toFixed(1)},${y(0)} L${x(0).toFixed(1)},${y(0)} Z`;
          return (
            <g key={s.label}>
              {si === 0 && <path d={area} fill={s.color} opacity={0.12} />}
              <path d={path} fill="none" stroke={s.color} strokeWidth={2.2} strokeLinejoin="round" strokeLinecap="round" />
              {s.points.map((p, i) => (
                <circle key={p.day} cx={x(i)} cy={y(p.value)} r={days.length > 45 ? 1.6 : 3} fill={s.color}>
                  <title>{`${formatDay(p.day)} — ${s.label}: ${format(p.value)}`}</title>
                </circle>
              ))}
            </g>
          );
        })}
        <XLabels days={days} x={x} height={height} />
      </svg>
      <figcaption className="chart-legend">
        {series.map((s) => (
          <span key={s.label}>
            <span className="legend-swatch" style={{ background: s.color }} aria-hidden="true" /> {s.label}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

export function BarChart({
  title,
  points,
  color = "var(--chart-1)",
  height = 210,
  format = compact,
  tooltipFormat,
}: {
  title: string;
  points: SeriesPoint[];
  color?: string;
  height?: number;
  format?: (v: number) => string;
  tooltipFormat?: (v: number) => string;
}) {
  if (points.length === 0) return <p className="muted">No data for this period.</p>;
  const innerW = W - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;
  const max = niceMax(Math.max(0, ...points.map((p) => p.value)));
  const slot = innerW / points.length;
  const barW = Math.max(1, Math.min(28, slot * 0.7));
  const x = (i: number) => PAD.left + slot * i + slot / 2;
  const tip = tooltipFormat ?? format;
  const total = points.reduce((a, p) => a + p.value, 0);

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${height}`} role="img" aria-label={`${title}. Total over ${points.length} days: ${tip(total)}.`}>
        <YGrid max={max} height={height} format={format} />
        {points.map((p, i) => {
          const h = (innerH * p.value) / max;
          return (
            <rect key={p.day} x={x(i) - barW / 2} y={PAD.top + innerH - h} width={barW} height={Math.max(0, h)} rx={2} fill={color}>
              <title>{`${formatDay(p.day)}: ${tip(p.value)}`}</title>
            </rect>
          );
        })}
        <XLabels days={points.map((p) => p.day)} x={x} height={height} />
      </svg>
    </figure>
  );
}

export interface HBarItem {
  label: string;
  value: number;
  /** Text shown at the end of the bar (defaults to the value). */
  valueLabel?: string;
}

export function HBarList({
  title,
  items,
  color = "var(--chart-1)",
  emptyLabel = "Nothing to show for this period.",
}: {
  title: string;
  items: HBarItem[];
  color?: string;
  emptyLabel?: string;
}) {
  if (items.length === 0) return <p className="muted">{emptyLabel}</p>;
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="hbar-list" aria-label={title}>
      {items.map((item) => (
        <li key={item.label} className="hbar-row">
          <span className="hbar-label" title={item.label}>
            {item.label}
          </span>
          <span className="hbar-track" aria-hidden="true">
            <span className="hbar-fill" style={{ width: `${(item.value / max) * 100}%`, background: color }} />
          </span>
          <span className="hbar-value">{item.valueLabel ?? String(item.value)}</span>
        </li>
      ))}
    </ul>
  );
}
