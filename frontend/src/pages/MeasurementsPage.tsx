import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Filter, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api";
import type { Olcum, OlcumOzet, Sensor } from "../types";

interface MeasurementsPageProps {
  sensors: Sensor[];
}

export function MeasurementsPage({ sensors }: MeasurementsPageProps) {
  const [sensorId, setSensorId] = useState<string>("");
  const [durum, setDurum] = useState<string>("");
  const [startTime, setStartTime] = useState<string>("");
  const [endTime, setEndTime] = useState<string>("");

  const [rows, setRows] = useState<Olcum[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [summary, setSummary] = useState<OlcumOzet[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [dbError, setDbError] = useState<string | null>(null);

  const fetchMeasurements = useCallback(async () => {
    setLoading(true);
    setDbError(null);
    try {
      const startIso = startTime ? new Date(startTime).toISOString() : undefined;
      const endIso = endTime ? new Date(endTime).toISOString() : undefined;

      const [listRes, sumRes] = await Promise.all([
        api.getMeasurements({
          sensor_id: sensorId || undefined,
          durum: durum || undefined,
          start_time: startIso,
          end_time: endIso,
          limit: 100,
        }),
        api.getMeasurementSummary({
          sensor_id: sensorId || undefined,
          start_time: startIso,
          end_time: endIso,
        }),
      ]);
      setRows(listRes.kayitlar);
      setTotal(listRes.toplam);
      setSummary(sumRes);
    } catch (err) {
      if (err instanceof ApiError && err.isDbUnavailable) {
        setDbError("Veritabanına erişilemiyor");
      } else {
        setDbError(err instanceof Error ? err.message : "Veritabanına erişilemiyor");
      }
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [sensorId, durum, startTime, endTime]);

  useEffect(() => {
    fetchMeasurements();
  }, [fetchMeasurements]);

  const handleClear = () => {
    setSensorId("");
    setDurum("");
    setStartTime("");
    setEndTime("");
  };

  return (
    <div>
      {/* Özet İstatistikler */}
      {!dbError && summary.length > 0 && (
        <div className="grid-cards">
          {summary.map((item) => (
            <div key={item.sensor_id} className="card">
              <div className="sensor-title">{item.sensor_adi}</div>
              <div className="sensor-meta">
                Deneme: {item.toplam_deneme} · Başarılı: {item.basarili_sayisi} · Başarısız: {item.basarisiz_sayisi}
              </div>
              <div className="sensor-reading" style={{ fontSize: "1.2rem" }}>
                Ort:{" "}
                {item.ortalama !== null
                  ? `${item.ortalama.toLocaleString("tr-TR")} ${item.birim}`
                  : "—"}
              </div>
              <div className="sensor-footer">
                <span>Min: {item.minimum !== null ? `${item.minimum} ${item.birim}` : "—"}</span>
                <span>Maks: {item.maksimum !== null ? `${item.maksimum} ${item.birim}` : "—"}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Filtre Paneli */}
      <div className="panel-section">
        <div className="section-title">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <Filter size={18} color="#38bdf8" />
            Ölçüm Geçmişi ve Filtreleme
          </span>
          <span className="sensor-meta">Toplam {total} kayıt</span>
        </div>

        <div className="form-grid" style={{ marginBottom: "1.1rem" }}>
          <div className="field">
            <label>Sensör</label>
            <select className="select" value={sensorId} onChange={(e) => setSensorId(e.target.value)}>
              <option value="">Tüm Sensörler</option>
              {sensors.map((s) => (
                <option key={s.sensor_id} value={s.sensor_id}>
                  {s.cihaz_kodu} · {s.sensor_adi}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Durum</label>
            <select className="select" value={durum} onChange={(e) => setDurum(e.target.value)}>
              <option value="">Tümü</option>
              <option value="OK">Başarılı (OK)</option>
              <option value="TIMEOUT">Yankı alınamadı (TIMEOUT)</option>
              <option value="HATALI">Hatalı veri</option>
            </select>
          </div>

          <div className="field">
            <label>Başlangıç Zamanı</label>
            <input
              className="input"
              type="datetime-local"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
            />
          </div>

          <div className="field">
            <label>Bitiş Zamanı</label>
            <input
              className="input"
              type="datetime-local"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
            />
          </div>

          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button className="btn btn-primary" onClick={fetchMeasurements} disabled={loading}>
              <RefreshCw size={15} />
              Yenile
            </button>
            <button className="btn" onClick={handleClear}>
              Temizle
            </button>
          </div>
        </div>

        {/* Boş Sonuç vs Erişim Hatası Ayrımı */}
        {dbError ? (
          <div className="alert-banner error">
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              <AlertCircle size={18} />
              <strong>{dbError}</strong>
            </span>
            <button className="btn btn-sm" onClick={fetchMeasurements}>
              Tekrar Dene
            </button>
          </div>
        ) : rows.length === 0 ? (
          <div className="empty-state">
            <strong>Bu aralıkta ölçüm yok</strong>
            <div style={{ marginTop: 4, fontSize: "0.84rem" }}>
              Filtreleri değiştirin veya Canlı Panel üzerinden yeni ölçüm gönderin.
            </div>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Ölçüm zamanı</th>
                  <th>Sensör</th>
                  <th>Değer</th>
                  <th>Birim</th>
                  <th>Durum</th>
                  <th>Sıra No</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.olcum_id}>
                    <td className="mono">
                      {new Date(r.olcum_zamani).toLocaleString("tr-TR", {
                        year: "numeric",
                        month: "2-digit",
                        day: "2-digit",
                        hour: "2-digit",
                        minute: "2-digit",
                        second: "2-digit",
                      })}
                    </td>
                    <td>
                      <strong>{r.sensor_adi}</strong>{" "}
                      <span className="sensor-meta">({r.cihaz_kodu})</span>
                    </td>
                    <td className="mono">
                      {r.durum === "OK" && r.deger !== null
                        ? r.deger.toLocaleString("tr-TR", { maximumFractionDigits: 2 })
                        : "—"}
                    </td>
                    <td>{r.birim}</td>
                    <td>
                      <span className={`badge ${r.durum === "OK" ? "badge-ok" : "badge-timeout"}`}>
                        {r.durum === "TIMEOUT" ? "Yankı alınamadı" : r.durum_metni}
                      </span>
                    </td>
                    <td className="mono">{r.sira_no}</td>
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
