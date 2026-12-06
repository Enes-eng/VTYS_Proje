import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Droplets,
  Pause,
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
import type { EsikKurali, LiveReading, Sensor } from "../types";

interface LivePanelPageProps {
  sensors: Sensor[];
  rules: EsikKurali[];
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
  rules,
  latestByKey,
  historyByKey,
  canOperate,
  onDataMutated,
}: LivePanelPageProps) {
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [selectedKey, setSelectedKey] = useState<string>("");
  const [compareKey, setCompareKey] = useState<string>("");
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Otomatik sürekli akış simülatörü durumu
  const [autoStream, setAutoStream] = useState<boolean>(false);
  const simStateRef = useRef<Record<string, number>>({
    SONAR01: 24.5,
    DHT11_TEMP: 24.0,
    DHT11_HUM: 52.0,
    LDR01: 540,
  });

  const [selectedSensorId, setSelectedSensorId] = useState<string>("");
  const [siraNo, setSiraNo] = useState<string>(() => String(Date.now()));
  const [deger, setDeger] = useState<string>("24.6");
  const [durum, setDurum] = useState<"OK" | "TIMEOUT">("OK");
  const [rawLine, setRawLine] = useState<string>(() => `ARD01,SONAR01,${Date.now()},12500,24.6,OK`);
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

  const sendSimulatedTick = useCallback(async () => {
    if (sensors.length === 0) return;
    const baseSira = Date.now();
    for (let i = 0; i < sensors.length; i++) {
      const s = sensors[i];
      const code = s.sensor_kodu;

      // HC-SR04 için ara sıra (~%12) gerçekçi TIMEOUT üret
      if (code === "SONAR01" && Math.random() < 0.12) {
        await api.ingestMeasurement({
          cihaz_kodu: s.cihaz_kodu || "ARD01",
          sensor_kodu: code,
          sira_no: baseSira + i,
          deger: null,
          durum: "TIMEOUT",
          cihaz_zamani_ms: baseSira % 1000000,
        });
        continue;
      }

      const prev = simStateRef.current[code] ?? 25;
      let nextVal = prev;
      if (code === "SONAR01") {
        // Bazen < 15 cm eşiğinin altına insin ki canlı alarm da gözüksün
        nextVal = Math.random() < 0.15 ? 11 + Math.random() * 3.5 : Math.max(8, Math.min(80, prev + (Math.random() - 0.5) * 8));
        nextVal = Number(nextVal.toFixed(1));
      } else if (code === "DHT11_TEMP") {
        nextVal = Math.max(18, Math.min(36, prev + (Math.random() - 0.48) * 1.8));
        nextVal = Number(nextVal.toFixed(1));
      } else if (code === "DHT11_HUM") {
        nextVal = Math.max(30, Math.min(85, prev + (Math.random() - 0.5) * 4));
        nextVal = Number(nextVal.toFixed(1));
      } else if (code === "LDR01") {
        nextVal = Math.round(Math.max(80, Math.min(950, prev + (Math.random() - 0.5) * 120)));
      } else {
        nextVal = Number((prev + (Math.random() - 0.5) * 4).toFixed(1));
      }
      simStateRef.current[code] = nextVal;

      await api.ingestMeasurement({
        cihaz_kodu: s.cihaz_kodu || "ARD01",
        sensor_kodu: code,
        sira_no: baseSira + i,
        deger: nextVal,
        durum: "OK",
        cihaz_zamani_ms: baseSira % 1000000,
      });
    }
  }, [sensors]);

  // Otomatik Akış Döngüsü (2 saniyede bir)
  useEffect(() => {
    if (!autoStream || !canOperate) return;
    let active = true;

    const runTick = async () => {
      if (!active) return;
      try {
        await sendSimulatedTick();
      } catch (err) {
        if (active) {
          setAutoStream(false);
          setFeedback({
            type: "err",
            text: err instanceof ApiError ? err.message : "Otomatik akış durduruldu.",
          });
        }
      }
    };

    runTick();
    const id = window.setInterval(runTick, 2000);
    return () => {
      active = false;
      window.clearInterval(id);
    };
  }, [autoStream, canOperate, sendSimulatedTick]);

  const activeSensor = useMemo(
    () => sensors.find((s) => `${s.cihaz_kodu || "ARD01"}:${s.sensor_kodu}` === selectedKey) || sensors[0],
    [sensors, selectedKey],
  );

  const compareSensor = useMemo(
    () => sensors.find((s) => `${s.cihaz_kodu || "ARD01"}:${s.sensor_kodu}` === compareKey),
    [sensors, compareKey],
  );

  const activeSensorRules = useMemo(
    () => (activeSensor ? rules.filter((r) => r.sensor_id === activeSensor.sensor_id) : []),
    [rules, activeSensor],
  );

  const chartPoints = selectedKey ? historyByKey[selectedKey] || [] : [];
  const comparePoints = compareKey && compareKey !== selectedKey ? historyByKey[compareKey] || [] : [];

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
    try {
      await sendSimulatedTick();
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
      setRawLine(`ARD01,SONAR01,${Date.now()},12500,24.6,OK`);
      onDataMutated();
    } catch (err) {
      setFeedback({ type: "err", text: err instanceof ApiError ? err.message : "Ham veri işlenemedi." });
      setRawLine(`ARD01,SONAR01,${Date.now()},12500,24.6,OK`);
      onDataMutated();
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
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.55rem" }}>
          <button
            className={`btn ${autoStream ? "btn-danger" : "btn-success"}`}
            onClick={() => setAutoStream((v) => !v)}
            disabled={!canOperate || sensors.length === 0}
          >
            {autoStream ? <Pause size={14} /> : <Play size={14} />}
            {autoStream ? "Otomatik Akışı Durdur" : "Otomatik Akış Başlat (2 sn)"}
          </button>

          <button
            className="btn"
            onClick={handleQuickDemoBurst}
            disabled={!canOperate || submitting || sensors.length === 0 || autoStream}
          >
            <Send size={14} />
            Tek Paket Gönder
          </button>

          <button className="btn btn-primary" onClick={() => setDrawerOpen(true)}>
            <Radio size={15} />
            Manuel Giriş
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

      {/* Gelişmiş Canlı Grafik Paneli (Eşik Çizgisi + Kıyaslama) */}
      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">
            <Activity size={18} color="#2563eb" />
            Canlı Zaman Serisi · {activeSensor?.sensor_adi || "Sensör"}
            {autoStream && <span className="badge badge-ok">Otomatik Akış Aktif</span>}
          </h2>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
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

            <select
              className="select"
              aria-label="Karşılaştırılacak 2. Sensör"
              value={compareKey}
              onChange={(e) => setCompareKey(e.target.value)}
            >
              <option value="">Kıyaslama Yok (Tek Sensör)</option>
              {sensors
                .filter((s) => `${s.cihaz_kodu || "ARD01"}:${s.sensor_kodu}` !== selectedKey)
                .map((s) => {
                  const k = `${s.cihaz_kodu || "ARD01"}:${s.sensor_kodu}`;
                  return (
                    <option key={s.sensor_id} value={k}>
                      Kıyasla: {s.sensor_adi} ({s.birim})
                    </option>
                  );
                })}
            </select>
          </div>
        </div>

        <LiveChart
          points={chartPoints}
          sensorLabel={activeSensor?.sensor_adi || "Sensör"}
          unit={activeSensor?.birim || ""}
          rules={activeSensorRules}
          comparePoints={comparePoints}
          compareLabel={compareSensor?.sensor_adi}
          compareUnit={compareSensor?.birim}
        />
      </div>

      {/* Simülatör / Manuel Veri Girişi Çekmecesi */}
      {drawerOpen && (
        <div
          className="drawer-backdrop"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) {
              setDrawerOpen(false);
            }
          }}
        >
          <div className="drawer">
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
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <button className="btn" type="submit" style={{ flex: 1 }} disabled={!canOperate || submitting}>
                    Ham Satırı İşle
                  </button>
                  <button
                    className="btn"
                    type="button"
                    disabled={!canOperate || submitting}
                    onClick={() => setRawLine(`ARD01,SONAR01,${Date.now()},12500,BOZUK,OK`)}
                  >
                    Bozuk Örnek Doldur
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
