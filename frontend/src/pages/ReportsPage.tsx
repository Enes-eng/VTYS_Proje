import { useCallback, useEffect, useState } from "react";
import { BarChart3, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api";
import type { ReportsOverview } from "../types";

export function ReportsPage() {
  const [data, setData] = useState<ReportsOverview | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getReportsOverview();
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Veritabanına erişilemiyor");
    } finally {
      setLoading(false);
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
      <div className="summary-strip">
        <div className="stat-chip">
          <div className="stat-chip-label">Açık Alarm Sayısı</div>
          <div className="stat-chip-val">{data.acik_alarm_sayisi}</div>
          <div className="stat-chip-sub">Operatör onayı bekleyen aktif alarmlar</div>
        </div>
        <div className="stat-chip">
          <div className="stat-chip-label">Bekleyen Karantina Kaydı</div>
          <div className="stat-chip-val">{data.bekleyen_karantina_sayisi}</div>
          <div className="stat-chip-sub">Düzeltilip yeniden işlenebilir</div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">
            <BarChart3 size={18} color="#2563eb" />
            Sensör Güvenilirliği ve Ortalama Analizi
          </h2>
          <button className="btn btn-sm" onClick={load} disabled={loading}>
            <RefreshCw size={14} /> {loading ? "Yenileniyor..." : "Yenile"}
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
                  <td><strong>{r.sensor_adi}</strong></td>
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

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Konum Bazlı Alarm Dağılımı</h2>
        </div>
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
                    <td><strong>{k.konum_adi}</strong></td>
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
