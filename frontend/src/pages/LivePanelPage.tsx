import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Droplets,
  Play,
  Radio,
  Ruler,
  Send,
  Sun,
  Thermometer,
  X,
} from "lucide-react";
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

function sensorIcon(tipi: Sensor["sensor_tipi"]) {
  if (tipi === "mesafe") return <Ruler size={18} />;
  if (tipi === "sicaklik") return <Thermometer size={18} />;
  if (tipi === "nem") return <Droplets size={18} />;
  return <Sun size={18} />;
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
  const [drawerOpen, setDrawerOpen] = useState(false);

  const [selectedSensorId, setSelectedSensorId] = useState<string>("");
  const [siraNo, setSiraNo] = useState<string>(() => String(Math.floor(Date.now() / 1000) % 100000));
  const [deger, setDeger] = useState<string>("24.6");
  const [durum, setDurum] = useState<"OK" | "TIMEOUT">("OK");
  const [rawLine, setRawLine] = useState<string>("ARD01,SONAR01,99001,12500,24.6,OK");
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);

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
      setFeedback({ type: "ok", text: `${sensor.sensor_adi} ölçümü kaydedildi ve canlı panele iletildi.` });
      onDataMutated();
    } catch (err) {
      setFeedback({ type: "err", text: err instanceof ApiError ? err.message : "Ölçüm gönderilemedi." });
    } finally {
      setSubmitting(false);
    }
  };

  const handleQuickDemoBurst = async () => {
    setSubmitting(true);
    setFeedback(null);
    const baseSira = Math.floor(Date.now() / 100) % 1000000;
    const sampleMap: Record<string, number> = {
      SONAR01: Number((18 + Math.random() * 25).toFixed(1)),
      DHT11_TEMP: Number((22 + Math.random() * 6).toFixed(1)),
      DHT11_HUM: Number((45 + Math.random() * 15).toFixed(1)),
      LDR01: Math.round(350 + Math.random() * 400),
    };
    try {
      for (let i = 0; i < sensors.length; i++) {
        const s = sensors[i];
        await api.ingestMeasurement({
          cihaz_kodu: s.cihaz_kodu || "ARD01",
          sensor_kodu: s.sensor_kodu,
          sira_no: baseSira + i,
          deger: sampleMap[s.sensor_kodu] ?? 20,
          durum: "OK",
          cihaz_zamani_ms: Date.now() % 1000000,
        });
      }
      setSiraNo(String(baseSira + sensors.length + 1));
      setFeedback({ type: "ok", text: "Tüm sensörler için örnek canlı ölçüm paketi gönderildi." });
      onDataMutated();
    } catch (err) {
      setFeedback({ type: "err", text: err instanceof ApiError ? err.message : "Demo paketi gönderilemedi." });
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
      setFeedback({ type: "ok", text: "Ham CSV satırı başarıyla işlendi." });
      onDataMutated();
    } catch (err) {
      setFeedback({ type: "err", text: err instanceof ApiError ? err.message : "Ham veri işlenemedi." });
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

      {/* Üst Aksiyon Şeridi */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "0.75rem",
          marginBottom: "1rem",
        }}
      >
        <span className="sensor-meta">
          Grafiği değiştirmek için bir sensör kartına tıklayın · {sensors.length} aktif kanal
        </span>
        <div style={{ display: "flex", gap: "0.55rem" }}>
          <button
            className="btn"
            onClick={handleQuickDemoBurst}
            disabled={!canOperate || submitting || sensors.length === 0}
          >
            <Play size={14} />
            Örnek Veri Gönder
          </button>
          <button className="btn btn-primary" onClick={() => setDrawerOpen(true)}>
            <Radio size={15} />
            Manuel Giriş / Simülatör
          </button>
        </div>
      </div>

      {/* Sensör Kartları */}
      <div className="sensor-grid">
        {sensors.map((sensor) => {
          const key = `${sensor.cihaz_kodu || "ARD01"}:${sensor.sensor_kodu}`;
          const live = latestByKey[key];
          const ageSec = live ? Math.max(0, Math.floor((nowMs - new Date(live.ulasma_zamani).getTime()) / 1000)) : null;
          const isStale = ageSec !== null && ageSec >= 5;

          return (
            <div
              key={sensor.sensor_id}
              className={`sensor-card ${selectedKey === key ? "selected" : ""}`}
              onClick={() => setSelectedKey(key)}
            >
              <div className="sensor-card-top">
                <div className="sensor-identity">
                  <div className={`sensor-icon-box tone-${sensor.sensor_tipi}`}>
                    {sensorIcon(sensor.sensor_tipi)}
                  </div>
                  <div>
                    <div className="sensor-name">{sensor.sensor_adi}</div>
                    <div className="sensor-meta">
                      {sensor.cihaz_kodu} · {sensor.pin_bilgisi || sensor.sensor_kodu}
                    </div>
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

              <div className="sensor-value-block">
                {!live ? (
                  <div className="sensor-reading waiting">İlk ölçüm bekleniyor</div>
                ) : live.durum === "OK" && live.deger !== null ? (
                  <div className="sensor-reading">
                    {sensor.sensor_adi} · {sensor.olcum_buyuklugu} · {formatNumberTr(live.deger)} {sensor.birim}
                  </div>
                ) : (
                  <div className="sensor-reading timeout">
                    <AlertTriangle size={18} />
                    Yankı alınamadı
                  </div>
                )}
              </div>

              <div className="sensor-card-footer">
                <span>
                  {live
                    ? `Ulaşma: ${new Date(live.ulasma_zamani).toLocaleTimeString("tr-TR")}`
                    : "Henüz paket alınmadı"}
                </span>
                <span>{ageSec !== null ? (isStale ? `Son kayıt ${ageSec} saniye önce` : "Güncel") : "—"}</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Canlı Grafik Paneli */}
      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">
            <Activity size={18} color="#2563eb" />
            Canlı Zaman Serisi · {activeSensor?.sensor_adi || "Sensör"}
          </h2>
          <select className="select" value={selectedKey} onChange={(e) => setSelectedKey(e.target.value)}>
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

      {/* Simülatör / Manuel Veri Girişi Çekmecesi */}
      {drawerOpen && (
        <div className="drawer-backdrop" onClick={() => setDrawerOpen(false)}>
          <div className="drawer" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <h3 style={{ margin: 0, fontSize: "1.05rem" }}>Manuel Ölçüm & Simülatör</h3>
                <span className="sensor-meta">Veritabanı, alarm ve canlı akışı test edin</span>
              </div>
              <button className="btn btn-sm" onClick={() => setDrawerOpen(false)}>
                <X size={16} />
              </button>
            </div>

            {!canOperate && (
              <div className="alert-banner error">
                <span>İzleyici rolünde veri girişi kapalıdır.</span>
              </div>
            )}

            <div className="drawer-section">
              <div style={{ fontWeight: 700, fontSize: "0.88rem", marginBottom: "0.75rem" }}>
                Tekil Ölçüm Gönder
              </div>
              <form onSubmit={handleManualIngest} style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                <div className="field">
                  <label>Sensör</label>
                  <select className="select" value={selectedSensorId} onChange={(e) => setSelectedSensorId(e.target.value)}>
                    {sensors.map((s) => (
                      <option key={s.sensor_id} value={s.sensor_id}>
                        {s.cihaz_kodu} - {s.sensor_adi} ({s.birim})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Sıra No (UNIQUE)</label>
                  <input className="input" type="number" min={0} required value={siraNo} onChange={(e) => setSiraNo(e.target.value)} />
                </div>
                <div className="field">
                  <label>Durum</label>
                  <select className="select" value={durum} onChange={(e) => setDurum(e.target.value as "OK" | "TIMEOUT")}>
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
                  Ölçümü Kaydet ve Yayınla
                </button>
              </form>
            </div>

            <div className="drawer-section">
              <div style={{ fontWeight: 700, fontSize: "0.88rem", marginBottom: "0.35rem" }}>
                Ham Arduino CSV Satırı Testi
              </div>
              <p className="sensor-meta" style={{ marginTop: 0 }}>
                Format dışı satır girilirse otomatik olarak Karantina tablosuna düşer.
              </p>
              <form onSubmit={handleRawCsvIngest} style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
                <input
                  className="input mono"
                  value={rawLine}
                  onChange={(e) => setRawLine(e.target.value)}
                  placeholder="ARD01,SONAR01,1050,55000,24.6,OK"
                />
                <button className="btn" type="submit" disabled={!canOperate || submitting}>
                  Ham Satırı İşle
                </button>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
