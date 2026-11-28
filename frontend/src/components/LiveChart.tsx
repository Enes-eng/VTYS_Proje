import type { LiveReading } from "../types";

interface LiveChartProps {
  points: LiveReading[];
  sensorLabel: string;
  unit: string;
}

export function LiveChart({ points, sensorLabel, unit }: LiveChartProps) {
  const width = 820;
  const height = 250;
  const padLeft = 54;
  const padRight = 22;
  const padTop = 20;
  const padBottom = 34;

  const validValues = points
    .filter((p) => p.durum === "OK" && p.deger !== null)
    .map((p) => p.deger as number);

  if (points.length === 0) {
    return (
      <div className="empty-state">
        <strong>{sensorLabel}</strong> için henüz canlı grafik verisi yok. İlk ölçüm bekleniyor.
      </div>
    );
  }

  const rawMin = validValues.length > 0 ? Math.min(...validValues) : 0;
  const rawMax = validValues.length > 0 ? Math.max(...validValues) : 100;
  const span = rawMax - rawMin || 10;
  const minY = rawMin - span * 0.12;
  const maxY = rawMax + span * 0.12;

  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;
  const baselineY = padTop + plotH;

  const xFor = (idx: number) =>
    points.length === 1 ? padLeft + plotW / 2 : padLeft + (idx / (points.length - 1)) * plotW;

  const yFor = (val: number) => padTop + ((maxY - val) / (maxY - minY)) * plotH;

  const segments: Array<{ line: string; area: string }> = [];
  let currentPts: Array<{ x: number; y: number }> = [];

  const flushSegment = () => {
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

  points.forEach((pt, idx) => {
    if (pt.durum === "OK" && pt.deger !== null) {
      currentPts.push({ x: xFor(idx), y: yFor(pt.deger) });
    } else {
      flushSegment();
    }
  });
  flushSegment();

  const formatTime = (iso: string) =>
    new Date(iso).toLocaleTimeString("tr-TR", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });

  return (
    <div className="chart-container">
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", maxHeight: 280 }}>
        <defs>
          <linearGradient id="liveAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2563eb" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#2563eb" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const y = padTop + t * plotH;
          const labelVal = maxY - t * (maxY - minY);
          return (
            <g key={t}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
              <text x={padLeft - 10} y={y + 4} textAnchor="end" fontSize="11" fill="#64748b">
                {labelVal.toFixed(1)}
              </text>
            </g>
          );
        })}

        {segments.map((seg, idx) => (
          <g key={idx}>
            <path d={seg.area} fill="url(#liveAreaGrad)" />
            <path d={seg.line} fill="none" stroke="#2563eb" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          </g>
        ))}

        {points.map((pt, idx) => {
          const cx = xFor(idx);
          if (pt.durum === "OK" && pt.deger !== null) {
            const cy = yFor(pt.deger);
            return (
              <circle
                key={`${pt.key}-${idx}`}
                cx={cx}
                cy={cy}
                r="4"
                fill="#2563eb"
                stroke="#ffffff"
                strokeWidth="2"
              >
                <title>
                  {`${pt.sensor_adi}: ${pt.deger.toLocaleString("tr-TR")} ${unit} (${formatTime(pt.ulasma_zamani)})`}
                </title>
              </circle>
            );
          }
          return (
            <circle key={`${pt.key}-${idx}`} cx={cx} cy={baselineY - 6} r="5" fill="#dc2626" stroke="#ffffff" strokeWidth="1.5">
              <title>{`Yankı alınamadı (${formatTime(pt.ulasma_zamani)})`}</title>
            </circle>
          );
        })}

        <text x={padLeft} y={height - 10} fontSize="11" fill="#64748b">
          {formatTime(points[0].ulasma_zamani)}
        </text>
        <text x={width - padRight} y={height - 10} textAnchor="end" fontSize="11" fill="#64748b">
          {formatTime(points[points.length - 1].ulasma_zamani)}
        </text>
      </svg>
    </div>
  );
}
