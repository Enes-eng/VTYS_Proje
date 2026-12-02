import type { EsikKurali, LiveReading } from "../types";

interface LiveChartProps {
  points: LiveReading[];
  sensorLabel: string;
  unit: string;
  rules?: EsikKurali[];
  comparePoints?: LiveReading[];
  compareLabel?: string;
  compareUnit?: string;
}

function isRuleViolated(rule: EsikKurali, value: number): boolean {
  if (!rule.aktif) return false;
  const op = rule.kosul_operatoru;
  if (op === ">") {
    const t = rule.esik_max ?? rule.esik_min;
    return t !== null && value > t;
  }
  if (op === ">=") {
    const t = rule.esik_max ?? rule.esik_min;
    return t !== null && value >= t;
  }
  if (op === "<") {
    const t = rule.esik_min ?? rule.esik_max;
    return t !== null && value < t;
  }
  if (op === "<=") {
    const t = rule.esik_min ?? rule.esik_max;
    return t !== null && value <= t;
  }
  if (op === "disinda") {
    return (
      (rule.esik_min !== null && value < rule.esik_min) ||
      (rule.esik_max !== null && value > rule.esik_max)
    );
  }
  return false;
}

function buildLineAndArea(
  pts: LiveReading[],
  xFor: (idx: number) => number,
  yFor: (val: number) => number,
  baselineY: number,
) {
  const segments: Array<{ line: string; area: string }> = [];
  let currentPts: Array<{ x: number; y: number }> = [];

  const flush = () => {
    if (currentPts.length === 0) return;
    const line = currentPts
      .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
      .join(" ");
    const first = currentPts[0];
    const last = currentPts[currentPts.length - 1];
    const area = `${line} L ${last.x.toFixed(1)} ${baselineY.toFixed(1)} L ${first.x.toFixed(1)} ${baselineY.toFixed(1)} Z`;
    segments.push({ line, area });
    currentPts = [];
  };

  pts.forEach((pt, idx) => {
    if (pt.durum === "OK" && pt.deger !== null) {
      currentPts.push({ x: xFor(idx), y: yFor(pt.deger) });
    } else {
      flush();
    }
  });
  flush();
  return segments;
}

export function LiveChart({
  points,
  sensorLabel,
  unit,
  rules = [],
  comparePoints = [],
  compareLabel,
  compareUnit = "",
}: LiveChartProps) {
  const hasCompare = Boolean(compareLabel) && comparePoints.length > 0;
  const width = 840;
  const height = 270;
  const padLeft = 56;
  const padRight = hasCompare ? 56 : 24;
  const padTop = 24;
  const padBottom = 38;

  const validValues = points
    .filter((p) => p.durum === "OK" && p.deger !== null)
    .map((p) => p.deger as number);

  if (points.length === 0 && !hasCompare) {
    return (
      <div className="empty-state">
        <strong>{sensorLabel}</strong> için henüz canlı grafik verisi yok. İlk ölçüm bekleniyor.
      </div>
    );
  }

  // Aktif eşik değerlerini Y ekseni aralığına dahil et ki eşik çizgisi grafikte görünsün
  const activeRules = rules.filter((r) => r.aktif);
  const thresholdValues: number[] = [];
  activeRules.forEach((r) => {
    if (r.esik_min !== null) thresholdValues.push(r.esik_min);
    if (r.esik_max !== null) thresholdValues.push(r.esik_max);
  });

  const combinedPrimary = [...validValues, ...thresholdValues];
  const rawMin = combinedPrimary.length > 0 ? Math.min(...combinedPrimary) : 0;
  const rawMax = combinedPrimary.length > 0 ? Math.max(...combinedPrimary) : 100;
  const span = rawMax - rawMin || 10;
  const minY = rawMin - span * 0.14;
  const maxY = rawMax + span * 0.14;

  // İkinci sensör (kıyaslama) aralığı
  const compareValid = comparePoints
    .filter((p) => p.durum === "OK" && p.deger !== null)
    .map((p) => p.deger as number);
  const cRawMin = compareValid.length > 0 ? Math.min(...compareValid) : 0;
  const cRawMax = compareValid.length > 0 ? Math.max(...compareValid) : 100;
  const cSpan = cRawMax - cRawMin || 10;
  const cMinY = cRawMin - cSpan * 0.14;
  const cMaxY = cRawMax + cSpan * 0.14;

  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;
  const baselineY = padTop + plotH;

  const xForCount = (len: number, idx: number) =>
    len <= 1 ? padLeft + plotW / 2 : padLeft + (idx / (len - 1)) * plotW;

  const yFor = (val: number) => padTop + ((maxY - val) / (maxY - minY)) * plotH;
  const yForCompare = (val: number) => padTop + ((cMaxY - val) / (cMaxY - cMinY)) * plotH;

  const segments = buildLineAndArea(points, (i) => xForCount(points.length, i), yFor, baselineY);
  const compareSegments = hasCompare
    ? buildLineAndArea(comparePoints, (i) => xForCount(comparePoints.length, i), yForCompare, baselineY)
    : [];

  const formatTime = (iso: string) =>
    new Date(iso).toLocaleTimeString("tr-TR", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });

  const timeSource = points.length > 0 ? points : comparePoints;

  return (
    <div className="chart-container">
      {/* Grafik Göstergesi (Legend) */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "1rem",
          alignItems: "center",
          marginBottom: "0.5rem",
          fontSize: "0.78rem",
          color: "var(--text-secondary)",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 12, height: 3, background: "#2563eb", borderRadius: 2 }} />
          <strong>{sensorLabel}</strong> ({unit})
        </span>
        {hasCompare && (
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 12, height: 3, background: "#059669", borderRadius: 2 }} />
            <strong>{compareLabel}</strong> ({compareUnit})
          </span>
        )}
        {activeRules.length > 0 && (
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 14, borderTop: "2px dashed #dc2626" }} />
            Eşik Sınırı
          </span>
        )}
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#dc2626" }} />
          Yankı Alınamadı / Eşik Aşımı
        </span>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", maxHeight: 300 }}>
        <defs>
          <linearGradient id="liveAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2563eb" stopOpacity="0.2" />
            <stop offset="100%" stopColor="#2563eb" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {/* Yatay kılavuz çizgileri ve Y eksenleri */}
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const y = padTop + t * plotH;
          const labelVal = maxY - t * (maxY - minY);
          const cLabelVal = cMaxY - t * (cMaxY - cMinY);
          return (
            <g key={t}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
              <text x={padLeft - 10} y={y + 4} textAnchor="end" fontSize="11" fill="#64748b">
                {labelVal.toFixed(1)}
              </text>
              {hasCompare && (
                <text x={width - padRight + 10} y={y + 4} textAnchor="start" fontSize="11" fill="#059669">
                  {cLabelVal.toFixed(1)}
                </text>
              )}
            </g>
          );
        })}

        {/* Eşik Çizgileri */}
        {activeRules.map((rule) => {
          const lines: Array<{ val: number; tag: string }> = [];
          if (rule.esik_min !== null) {
            lines.push({ val: rule.esik_min, tag: `${rule.esik_min} ${unit}` });
          }
          if (rule.esik_max !== null) {
            lines.push({ val: rule.esik_max, tag: `${rule.esik_max} ${unit}` });
          }
          const color = rule.seviye === "kritik" ? "#dc2626" : "#d97706";
          return lines.map((ln, idx) => {
            const y = yFor(ln.val);
            return (
              <g key={`${rule.kural_id}-${idx}`}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={width - padRight}
                  y2={y}
                  stroke={color}
                  strokeWidth="1.5"
                  strokeDasharray="6 4"
                />
                <text x={padLeft + 6} y={y - 5} fontSize="10.5" fontWeight="600" fill={color}>
                  {`${rule.kural_adi} (${ln.tag})`}
                </text>
              </g>
            );
          });
        })}

        {/* İkinci Sensör Çizgisi (Kıyaslama) */}
        {compareSegments.map((seg, idx) => (
          <path
            key={`cmp-${idx}`}
            d={seg.line}
            fill="none"
            stroke="#059669"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            opacity="0.88"
          />
        ))}
        {hasCompare &&
          comparePoints.map((pt, idx) => {
            if (pt.durum !== "OK" || pt.deger === null) return null;
            const cx = xForCount(comparePoints.length, idx);
            const cy = yForCompare(pt.deger);
            return (
              <circle
                key={`cmp-pt-${idx}`}
                cx={cx}
                cy={cy}
                r="3.2"
                fill="#059669"
                stroke="#ffffff"
                strokeWidth="1.5"
              >
                <title>{`${compareLabel}: ${pt.deger.toLocaleString("tr-TR")} ${compareUnit}`}</title>
              </circle>
            );
          })}

        {/* Ana Sensör Alan + Çizgi */}
        {segments.map((seg, idx) => (
          <g key={`main-${idx}`}>
            <path d={seg.area} fill="url(#liveAreaGrad)" />
            <path
              d={seg.line}
              fill="none"
              stroke="#2563eb"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </g>
        ))}

        {/* Ana Sensör Noktaları ve TIMEOUT / Eşik Aşımı İşaretleri */}
        {points.map((pt, idx) => {
          const cx = xForCount(points.length, idx);
          if (pt.durum === "OK" && pt.deger !== null) {
            const cy = yFor(pt.deger);
            const violated = activeRules.some((r) => isRuleViolated(r, pt.deger as number));
            return (
              <circle
                key={`${pt.key}-${idx}`}
                cx={cx}
                cy={cy}
                r={violated ? "5" : "4"}
                fill={violated ? "#dc2626" : "#2563eb"}
                stroke="#ffffff"
                strokeWidth="2"
              >
                <title>
                  {`${pt.sensor_adi}: ${pt.deger.toLocaleString("tr-TR")} ${unit} (${formatTime(pt.ulasma_zamani)})${
                    violated ? " — EŞİK AŞILDI" : ""
                  }`}
                </title>
              </circle>
            );
          }
          return (
            <circle
              key={`${pt.key}-${idx}`}
              cx={cx}
              cy={baselineY - 6}
              r="5"
              fill="#dc2626"
              stroke="#ffffff"
              strokeWidth="1.5"
            >
              <title>{`Yankı alınamadı (${formatTime(pt.ulasma_zamani)})`}</title>
            </circle>
          );
        })}

        {timeSource.length > 0 && (
          <>
            <text x={padLeft} y={height - 10} fontSize="11" fill="#64748b">
              {formatTime(timeSource[0].ulasma_zamani)}
            </text>
            <text x={width - padRight} y={height - 10} textAnchor="end" fontSize="11" fill="#64748b">
              {formatTime(timeSource[timeSource.length - 1].ulasma_zamani)}
            </text>
          </>
        )}
      </svg>
    </div>
  );
}
