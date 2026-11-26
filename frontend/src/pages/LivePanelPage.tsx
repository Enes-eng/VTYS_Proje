import { useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, Radio, Send } from "lucide-react";
import { api, ApiError } from "../api";
import { LiveChart } from "../components/LiveChart";
import type { LiveReading, Sensor } from "../types";

interface LivePanelPageProps {
  sensors: Sensor[];
  latestByKey: Record<string, LiveReading>;
  historyByKey: Record<string, LiveReading[]>;
  canOperate: boolean;
  onDataMutated: () => void;
}

function formatNumberTr(value: number): string {
  return value.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
}

export function LivePanelPage({
  sensors,
  latestByKey,
  historyByKey,
  canOperate,
  onDataMutated,
}: LivePanelPageProps) {
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [selectedKey, setSelectedKey] = useState<string>("");

  // Manuel / Simülasyon Ölçüm Girişi Formu
  const [selectedSensorId, setSelectedSensorId] = useState<string>("");
  const [siraNo, setSiraNo] = useState<string>(() => String(Math.floor(Date.now() / 1000) % 100000));
  const [deger, setDeger] = useState<string>("24.6");
  const [durum, setDurum] = useState<"OK" | "TIMEOUT">("OK");
  const [rawLine, setRawLine] = useState<string>("ARD01,SONAR01,99001,12500,24.6,OK");
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // "Son kayıt X saniye önce" yaşını canlı güncelle
  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (sensors.length > 0 && !selectedKey) {
      const s = sensors[0];
      setSelectedKey(`${s.cihaz_kodu || "ARD01"}:${s.sensor_kodu}`);
    }
    if (sensors.length > 0 && !selectedSensorId) {
      setSelectedSensorId(String(sensors[0].sensor_id));
    }
  }, [sensors, selectedKey, selectedSensorId]);

  const activeSensor = useMemo(
    () => sensors.find((s) => `${s.cihaz_kodu || "ARD01"}:${s.sensor_kodu}` === selectedKey) || sensors[0],
    [sensors, selectedKey],
  );

  const chartPoints = selectedKey ? historyByKey[selectedKey] || [] : [];

  const handleManualIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    const sensor = sensors.find((s) => String(s.sensor_id) === selectedSensorId);
    if (!sensor) return;

    setSubmitting(true);
    setFeedback(null);
    try {
      const nextSira = Number(siraNo);
      await api.ingestMeasurement({
        cihaz_kodu: sensor.cihaz_kodu || "ARD01",
        sensor_kodu: sensor.sensor_kodu,
        sira_no: nextSira,
        deger: durum === "OK" ? Number(deger) : null,
        durum,
        cihaz_zamani_ms: Date.now() % 1000000,
      });
      setSiraNo(String(nextSira + 1));
      setFeedback({ type: "ok", text: `${sensor.sensor_adi} için ölçüm kaydedildi ve canlı panele yayınlandı.` });
      onDataMutated();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Ölçüm gönderilemedi.";
      setFeedback({ type: "err", text: msg });
    } finally {
      setSubmitting(false);
    }
  };

  const handleRawCsvIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setFeedback(null);
    try {
      await api.ingestRawCsv(rawLine);
      setFeedback({ type: "ok", text: "Ham CSV satırı başarıyla işlendi ve kaydedildi." });
      onDataMutated();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Ham veri işlenemedi.";
      setFeedback({ type: "err", text: msg });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      {feedback && (
        <div className={`alert-banner ${feedback.type === "err" ? "error" : "success"}`}>
          <span>{feedback.text}</span>
          <button className="btn btn-sm" onClick={() => setFeedback(null)}>
            Kapat
          </button>
        </div>
      )}

      {/* Sensör Canlı Kartları */}
      <div className="grid-cards">
        {sensors.map((sensor) => {
          const key = `${sensor.cihaz_kodu || "ARD01"}:${sensor.sensor_kodu}`;
          const live = latestByKey[key];
          const ageSec = live ? Math.max(0, Math.floor((nowMs - new Date(live.ulasma_zamani).getTime()) / 1000)) : null;
          const isStale = ageSec !== null && ageSec >= 5;

          return (
            <div
              key={sensor.sensor_id}
              className="card"
              onClick={() => setSelectedKey(key)}
              style={{
                cursor: "pointer",
                borderColor: selectedKey === key ? "var(--primary)" : undefined,
              }}
            >
              <div className="card-header">
                <div>
                  <div className="sensor-title">{sensor.sensor_adi}</div>
                  <div className="sensor-meta">
                    {sensor.cihaz_kodu} · {sensor.sensor_kodu} · {sensor.pin_bilgisi || "-"}
                  </div>
                </div>
                {live ? (
                  <span className={`badge ${live.durum === "OK" ? "badge-ok" : "badge-timeout"}`}>
                    {live.durum === "OK" ? "Canlı" : "Yankı alınamadı"}
                  </span>
                ) : (
                  <span className="badge badge-bilgi">Bekleniyor</span>
                )}
              </div>

              {!live ? (
                <div className="sensor-reading waiting">İlk ölçüm bekleniyor</div>
              ) : live.durum === "OK" && live.deger !== null ? (
                <div className="sensor-reading">
                  {sensor.sensor_adi} · {sensor.olcum_buyuklugu} · {formatNumberTr(live.deger)} {sensor.birim}
                </div>
              ) : (
                <div className="sensor-reading timeout">
                  <AlertTriangle size={18} style={{ verticalAlign: "middle", marginRight: 6 }} />
                  Yankı alınamadı
                </div>
              )}

              <div className="sensor-footer">
                <span>
                  {live
                    ? `Ulaşma: ${new Date(live.ulasma_zamani).toLocaleTimeString("tr-TR")}`
                    : "Henüz paket alınmadı"}
                </span>
                <span>
                  {ageSec !== null
                    ? isStale
                      ? `Son kayıt ${ageSec} saniye önce`
                      : "Güncel"
                    : "—"}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Canlı Grafik */}
      <div className="panel-section">
        <div className="section-title">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <Activity size={18} color="#38bdf8" />
            Canlı Zaman Serisi Grafiği
          </span>
          <select
            className="select"
            value={selectedKey}
            onChange={(e) => setSelectedKey(e.target.value)}
          >
            {sensors.map((s) => {
              const k = `${s.cihaz_kodu || "ARD01"}:${s.sensor_kodu}`;
              return (
                <option key={s.sensor_id} value={k}>
                  {s.sensor_adi} ({s.olcum_buyuklugu})
                </option>
              );
            })}
          </select>
        </div>

        <LiveChart
          points={chartPoints}
          sensorLabel={activeSensor?.sensor_adi || "Sensör"}
          unit={activeSensor?.birim || ""}
        />
      </div>

      {/* Manuel Veri Girişi & Karantina Test Paneli */}
      <div className="panel-section">
        <div className="section-title">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <Radio size={18} color="#38bdf8" />
            Manuel Ölçüm Gönderimi ve Simülasyon (Veri Girişi)
          </span>
          {!canOperate && (
            <span className="sensor-meta">İzleyici rolünde veri girişi kapalıdır.</span>
          )}
        </div>

        <form onSubmit={handleManualIngest} className="form-grid" style={{ marginBottom: "1rem" }}>
          <div className="field">
            <label>Sensör</label>
            <select
              className="select"
              value={selectedSensorId}
              onChange={(e) => setSelectedSensorId(e.target.value)}
            >
              {sensors.map((s) => (
                <option key={s.sensor_id} value={s.sensor_id}>
                  {s.cihaz_kodu} - {s.sensor_adi} ({s.birim})
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Sıra No (UNIQUE)</label>
            <input
              className="input"
              type="number"
              min={0}
              required
              value={siraNo}
              onChange={(e) => setSiraNo(e.target.value)}
            />
          </div>
          <div className="field">
            <label>Durum</label>
            <select
              className="select"
              value={durum}
              onChange={(e) => setDurum(e.target.value as "OK" | "TIMEOUT")}
            >
              <option value="OK">OK (Başarılı)</option>
              <option value="TIMEOUT">TIMEOUT (Yankı alınamadı)</option>
            </select>
          </div>
          <div className="field">
            <label>Ölçüm Değeri</label>
            <input
              className="input"
              type="number"
              step="0.1"
              disabled={durum !== "OK"}
              value={durum === "OK" ? deger : ""}
              placeholder={durum === "OK" ? "Örn: 24.6" : "TIMEOUT için boş"}
              onChange={(e) => setDeger(e.target.value)}
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={!canOperate || submitting}>
            <Send size={15} />
            Ölçüm Gönder
          </button>
        </form>

        <form onSubmit={handleRawCsvIngest} className="form-grid">
          <div className="field" style={{ gridColumn: "span 3" }}>
            <label>Ham Arduino CSV Satırı Testi (Hatalı format girilirse Karantina tablosuna düşer)</label>
            <input
              className="input mono"
              value={rawLine}
              onChange={(e) => setRawLine(e.target.value)}
              placeholder="ARD01,SONAR01,1050,55000,24.6,OK"
            />
          </div>
          <button className="btn" type="submit" disabled={!canOperate || submitting}>
            Ham Satırı İşle
          </button>
        </form>
      </div>
    </div>
  );
}
