import type { LiveReading } from "../types";

interface LiveChartProps {
  points: LiveReading[];
  sensorLabel: string;
  unit: string;
}

export function LiveChart({ points, sensorLabel, unit }: LiveChartProps) {
  const width = 760;
  const height = 240;
  const padLeft = 52;
  const padRight = 20;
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
  const minY = rawMin - span * 0.1;
  const maxY = rawMax + span * 0.1;

  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const xFor = (idx: number) =>
    points.length === 1 ? padLeft + plotW / 2 : padLeft + (idx / (points.length - 1)) * plotW;

  const yFor = (val: number) => padTop + ((maxY - val) / (maxY - minY)) * plotH;

  // Başarılı ardışık noktaları segmentlere ayır (TIMEOUT boşluk bırakır)
  const segments: string[] = [];
  let currentPath: string[] = [];
  points.forEach((pt, idx) => {
    if (pt.durum === "OK" && pt.deger !== null) {
      const cmd = currentPath.length === 0 ? "M" : "L";
      currentPath.push(`${cmd} ${xFor(idx).toFixed(1)} ${yFor(pt.deger).toFixed(1)}`);
    } else if (currentPath.length > 0) {
      segments.push(currentPath.join(" "));
      currentPath = [];
    }
  });
  if (currentPath.length > 0) {
    segments.push(currentPath.join(" "));
  }

  const formatTime = (iso: string) =>
    new Date(iso).toLocaleTimeString("tr-TR", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });

  return (
    <div className="chart-container">
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", maxHeight: 270 }}>
        {/* Yatay kılavuz çizgileri */}
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const y = padTop + t * plotH;
          const labelVal = maxY - t * (maxY - minY);
          return (
            <g key={t}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} stroke="#334155" strokeDasharray="3 3" />
              <text x={padLeft - 8} y={y + 4} textAnchor="end" fontSize="11" fill="#94a3b8">
                {labelVal.toFixed(1)}
              </text>
            </g>
          );
        })}

        {/* Çizgi segmentleri */}
        {segments.map((d, idx) => (
          <path key={idx} d={d} fill="none" stroke="#38bdf8" strokeWidth="2.5" strokeLinecap="round" />
        ))}

        {/* Veri noktaları ve TIMEOUT işaretleri */}
        {points.map((pt, idx) => {
          const cx = xFor(idx);
          if (pt.durum === "OK" && pt.deger !== null) {
            const cy = yFor(pt.deger);
            return (
              <circle key={`${pt.key}-${idx}`} cx={cx} cy={cy} r="4" fill="#38bdf8" stroke="#0f172a" strokeWidth="1.5">
                <title>
                  {`${pt.sensor_adi}: ${pt.deger.toLocaleString("tr-TR")} ${unit} (${formatTime(pt.ulasma_zamani)})`}
                </title>
              </circle>
            );
          }
          return (
            <g key={`${pt.key}-${idx}`}>
              <circle cx={cx} cy={height - padBottom - 6} r="5" fill="#ef4444">
                <title>{`Yankı alınamadı (${formatTime(pt.ulasma_zamani)})`}</title>
              </circle>
            </g>
          );
        })}

        {/* Başlangıç ve bitiş saatleri */}
        <text x={padLeft} y={height - 10} fontSize="11" fill="#94a3b8">
          {formatTime(points[0].ulasma_zamani)}
        </text>
        <text x={width - padRight} y={height - 10} textAnchor="end" fontSize="11" fill="#94a3b8">
          {formatTime(points[points.length - 1].ulasma_zamani)}
        </text>
      </svg>
    </div>
  );
}
