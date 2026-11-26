import { useCallback, useEffect, useState } from "react";
import { BarChart3, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api";
import type { ReportsOverview } from "../types";

export function ReportsPage() {
  const [data, setData] = useState<ReportsOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await api.getReportsOverview();
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Veritabanına erişilemiyor");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (error) {
    return (
      <div className="alert-banner error">
        <span>{error}</span>
        <button className="btn btn-sm" onClick={load}>Tekrar Dene</button>
      </div>
    );
  }

  if (!data) {
    return <div className="empty-state">Rapor verileri yükleniyor...</div>;
  }

  return (
    <div>
      <div className="grid-cards">
        <div className="card">
          <div className="sensor-meta">Açık Alarm Sayısı</div>
          <div className="sensor-reading">{data.acik_alarm_sayisi}</div>
        </div>
        <div className="card">
          <div className="sensor-meta">Bekleyen Karantina Kaydı</div>
          <div className="sensor-reading">{data.bekleyen_karantina_sayisi}</div>
        </div>
      </div>

      <div className="panel-section">
        <div className="section-title">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <BarChart3 size={18} color="#38bdf8" />
            Sensör Güvenilirliği ve Ortalama Analizi (SQL JOIN + AGGREGATION)
          </span>
          <button className="btn btn-sm" onClick={load}>
            <RefreshCw size={14} /> Yenile
          </button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Cihaz</th>
                <th>Sensör</th>
                <th>Toplam Deneme</th>
                <th>Başarılı (OK)</th>
                <th>Yankı Alınamadı (TIMEOUT)</th>
                <th>Başarı Oranı</th>
                <th>Ortalama (NULL Hariç)</th>
              </tr>
            </thead>
            <tbody>
              {data.sensor_guvenilirligi.map((r) => (
                <tr key={r.sensor_id}>
                  <td className="mono">{r.cihaz_kodu}</td>
                  <td>{r.sensor_adi}</td>
                  <td className="mono">{r.toplam}</td>
                  <td className="mono">{r.basarili}</td>
                  <td className="mono">{r.timeout_sayisi}</td>
                  <td className="mono">
                    {r.basari_orani_yuzde !== null ? `%${r.basari_orani_yuzde}` : "—"}
                  </td>
                  <td className="mono">
                    {r.ortalama !== null ? `${r.ortalama.toLocaleString("tr-TR")} ${r.birim}` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel-section">
        <div className="section-title">Konum Bazlı Alarm Dağılımı</div>
        {data.konum_alarm_ozeti.length === 0 ? (
          <div className="empty-state">Henüz alarm kaydı oluşmamış.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Konum</th>
                  <th>Toplam Alarm</th>
                  <th>Açık Alarm</th>
                  <th>Kritik Alarm</th>
                </tr>
              </thead>
              <tbody>
                {data.konum_alarm_ozeti.map((k) => (
                  <tr key={k.konum_adi}>
                    <td>{k.konum_adi}</td>
                    <td className="mono">{k.toplam_alarm}</td>
                    <td className="mono">{k.acik_alarm}</td>
                    <td className="mono">{k.kritik_alarm}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
