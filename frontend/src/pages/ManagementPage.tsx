import { useCallback, useEffect, useState } from "react";
import { Cpu, MapPin, Plus, RotateCcw, Sliders, Trash2, Wrench } from "lucide-react";
import { api, ApiError } from "../api";
import type { Cihaz, Kalibrasyon, KarantinaKaydi, Konum, Sensor } from "../types";

interface ManagementPageProps {
  canAdmin: boolean;
  canOperate: boolean;
  onDataMutated: () => void;
}

type SubTab = "devices" | "sensors" | "locations" | "calibration" | "quarantine";

export function ManagementPage({ canAdmin, canOperate, onDataMutated }: ManagementPageProps) {
  const [subTab, setSubTab] = useState<SubTab>("devices");
  const [showCreateForm, setShowCreateForm] = useState(false);

  const [locations, setLocations] = useState<Konum[]>([]);
  const [devices, setDevices] = useState<Cihaz[]>([]);
  const [sensors, setSensors] = useState<Sensor[]>([]);
  const [calibrations, setCalibrations] = useState<Kalibrasyon[]>([]);
  const [quarantine, setQuarantine] = useState<KarantinaKaydi[]>([]);
  const [editQuarantine, setEditQuarantine] = useState<Record<number, string>>({});

  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [konumAdi, setKonumAdi] = useState("");
  const [bina, setBina] = useState("");
  const [kat, setKat] = useState("");

  const [cihazKodu, setCihazKodu] = useState("");
  const [cihazAdi, setCihazAdi] = useState("");
  const [cihazKonumId, setCihazKonumId] = useState("");
  const [seriPort, setSeriPort] = useState("COM3");

  const [sensorCihazId, setSensorCihazId] = useState("");
  const [sensorKodu, setSensorKodu] = useState("");
  const [sensorAdi, setSensorAdi] = useState("");
  const [sensorTipi, setSensorTipi] = useState<"mesafe" | "sicaklik" | "nem" | "isik">("mesafe");
  const [buyukluk, setBuyukluk] = useState("Mesafe");
  const [birim, setBirim] = useState("cm");
  const [pinBilgisi, setPinBilgisi] = useState("");
  const [minVal, setMinVal] = useState("");
  const [maxVal, setMaxVal] = useState("");

  const [calSensorId, setCalSensorId] = useState("");
  const [carpan, setCarpan] = useState("1.0");
  const [ofset, setOfset] = useState("0.0");
  const [calNot, setCalNot] = useState("");

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [locs, devs, sens, cals, quar] = await Promise.all([
        api.getLocations(),
        api.getDevices(),
        api.getSensors(),
        api.getCalibrations(),
        api.getQuarantine(),
      ]);
      setLocations(locs);
      setDevices(devs);
      setSensors(sens);
      setCalibrations(cals);
      setQuarantine(quar);
      if (devs.length > 0 && !sensorCihazId) setSensorCihazId(String(devs[0].cihaz_id));
      if (sens.length > 0 && !calSensorId) setCalSensorId(String(sens[0].sensor_id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Veritabanına erişilemiyor");
    }
  }, [sensorCihazId, calSensorId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const showSuccess = (msg: string) => {
    setSuccess(msg);
    setError(null);
    setShowCreateForm(false);
    onDataMutated();
  };

  const handleCreateLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createLocation({ konum_adi: konumAdi, bina: bina || undefined, kat: kat || undefined });
      setKonumAdi("");
      setBina("");
      setKat("");
      await loadAll();
      showSuccess("Konum eklendi.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Konum eklenemedi.");
    }
  };

  const handleCreateDevice = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createDevice({
        konum_id: cihazKonumId ? Number(cihazKonumId) : null,
        cihaz_kodu: cihazKodu,
        cihaz_adi: cihazAdi,
        model: "Arduino Uno R3",
        seri_port: seriPort || undefined,
        durum: "aktif",
      });
      setCihazKodu("");
      setCihazAdi("");
      await loadAll();
      showSuccess("Cihaz eklendi.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cihaz eklenemedi.");
    }
  };

  const handleDeviceStatus = async (dev: Cihaz, durum: "aktif" | "pasif" | "bakim") => {
    try {
      await api.updateDevice(dev.cihaz_id, { durum });
      await loadAll();
      showSuccess(`${dev.cihaz_kodu} durumu '${durum}' olarak güncellendi.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cihaz güncellenemedi.");
    }
  };

  const handleCreateSensor = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createSensor({
        cihaz_id: Number(sensorCihazId),
        sensor_kodu: sensorKodu,
        sensor_adi: sensorAdi,
        sensor_tipi: sensorTipi,
        olcum_buyuklugu: buyukluk,
        birim,
        pin_bilgisi: pinBilgisi || undefined,
        min_gecerli_deger: minVal !== "" ? Number(minVal) : null,
        max_gecerli_deger: maxVal !== "" ? Number(maxVal) : null,
      });
      setSensorKodu("");
      setSensorAdi("");
      await loadAll();
      showSuccess("Sensör eklendi.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sensör eklenemedi.");
    }
  };

  const handleCreateCalibration = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createCalibration({
        sensor_id: Number(calSensorId),
        carpan: Number(carpan),
        ofset: Number(ofset),
        notlar: calNot || undefined,
      });
      setCalNot("");
      await loadAll();
      showSuccess("Yeni kalibrasyon aktif edildi.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Kalibrasyon kaydedilemedi.");
    }
  };

  const handleReprocess = async (q: KarantinaKaydi) => {
    try {
      await api.reprocessQuarantine(q.karantina_id, editQuarantine[q.karantina_id] ?? q.ham_veri);
      await loadAll();
      showSuccess(`Karantina kaydı #${q.karantina_id} yeniden işlendi.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Yeniden işleme başarısız.");
    }
  };

  const handleIgnore = async (q: KarantinaKaydi) => {
    try {
      await api.ignoreQuarantine(q.karantina_id);
      await loadAll();
      showSuccess(`Karantina kaydı #${q.karantina_id} yoksayıldı.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "İşlem başarısız.");
    }
  };

  const switchSubTab = (t: SubTab) => {
    setSubTab(t);
    setShowCreateForm(false);
    setError(null);
  };

  return (
    <div>
      {error && (
        <div className="alert-banner error">
          <span>{error}</span>
          <button className="btn btn-sm" onClick={() => setError(null)}>Kapat</button>
        </div>
      )}
      {success && (
        <div className="alert-banner success">
          <span>{success}</span>
          <button className="btn btn-sm" onClick={() => setSuccess(null)}>Kapat</button>
        </div>
      )}

      <div className="segmented">
        <button className={`segmented-btn ${subTab === "devices" ? "active" : ""}`} onClick={() => switchSubTab("devices")}>
          <Cpu size={15} /> Cihazlar ({devices.length})
        </button>
        <button className={`segmented-btn ${subTab === "sensors" ? "active" : ""}`} onClick={() => switchSubTab("sensors")}>
          <Wrench size={15} /> Sensörler ({sensors.length})
        </button>
        <button className={`segmented-btn ${subTab === "locations" ? "active" : ""}`} onClick={() => switchSubTab("locations")}>
          <MapPin size={15} /> Konumlar ({locations.length})
        </button>
        <button className={`segmented-btn ${subTab === "calibration" ? "active" : ""}`} onClick={() => switchSubTab("calibration")}>
          <Sliders size={15} /> Kalibrasyon
        </button>
        <button className={`segmented-btn ${subTab === "quarantine" ? "active" : ""}`} onClick={() => switchSubTab("quarantine")}>
          <RotateCcw size={15} /> Karantina ({quarantine.filter((q) => q.durum === "bekliyor").length})
        </button>
      </div>

      {subTab === "devices" && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Cihazlar</h2>
            <button className="btn btn-primary btn-sm" disabled={!canAdmin} onClick={() => setShowCreateForm((v) => !v)}>
              <Plus size={14} /> {showCreateForm ? "Kapat" : "Yeni Cihaz"}
            </button>
          </div>
          {showCreateForm && (
            <form onSubmit={handleCreateDevice} className="form-grid" style={{ marginBottom: "1rem", padding: "0.9rem", background: "var(--bg-subtle)", borderRadius: "var(--radius-md)", border: "1px solid var(--border)" }}>
              <div className="field"><label>Cihaz Kodu</label><input className="input" required placeholder="ARD02" value={cihazKodu} onChange={(e) => setCihazKodu(e.target.value)} /></div>
              <div className="field"><label>Cihaz Adı</label><input className="input" required placeholder="Arduino Nano 2" value={cihazAdi} onChange={(e) => setCihazAdi(e.target.value)} /></div>
              <div className="field">
                <label>Konum</label>
                <select className="select" value={cihazKonumId} onChange={(e) => setCihazKonumId(e.target.value)}>
                  <option value="">Konumsuz</option>
                  {locations.map((l) => <option key={l.konum_id} value={l.konum_id}>{l.konum_adi}</option>)}
                </select>
              </div>
              <div className="field"><label>Seri Port</label><input className="input" value={seriPort} onChange={(e) => setSeriPort(e.target.value)} /></div>
              <button className="btn btn-primary" type="submit" disabled={!canAdmin}>Kaydet</button>
            </form>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Kod</th><th>Ad</th><th>Konum</th><th>Port</th><th>Durum</th><th>Son Görülme</th><th>İşlem</th></tr>
              </thead>
              <tbody>
                {devices.map((d) => (
                  <tr key={d.cihaz_id}>
                    <td className="mono"><strong>{d.cihaz_kodu}</strong></td>
                    <td>{d.cihaz_adi}</td>
                    <td>{d.konum_adi || "—"}</td>
                    <td className="mono">{d.seri_port || "—"}</td>
                    <td>
                      <select className="select" value={d.durum} disabled={!canAdmin} onChange={(e) => handleDeviceStatus(d, e.target.value as "aktif" | "pasif" | "bakim")}>
                        <option value="aktif">aktif</option>
                        <option value="pasif">pasif</option>
                        <option value="bakim">bakim</option>
                      </select>
                    </td>
                    <td className="mono">{d.son_gorulme ? new Date(d.son_gorulme).toLocaleString("tr-TR") : "—"}</td>
                    <td>
                      <button className="btn btn-danger btn-sm" disabled={!canAdmin} onClick={() => api.deleteDevice(d.cihaz_id).then(loadAll).then(() => showSuccess("Cihaz silindi.")).catch((e) => setError(e.message))}>
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "sensors" && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Sensörler</h2>
            <button className="btn btn-primary btn-sm" disabled={!canAdmin} onClick={() => setShowCreateForm((v) => !v)}>
              <Plus size={14} /> {showCreateForm ? "Kapat" : "Yeni Sensör"}
            </button>
          </div>
          {showCreateForm && (
            <form onSubmit={handleCreateSensor} className="form-grid" style={{ marginBottom: "1rem", padding: "0.9rem", background: "var(--bg-subtle)", borderRadius: "var(--radius-md)", border: "1px solid var(--border)" }}>
              <div className="field"><label>Cihaz</label><select className="select" value={sensorCihazId} onChange={(e) => setSensorCihazId(e.target.value)}>{devices.map((d) => <option key={d.cihaz_id} value={d.cihaz_id}>{d.cihaz_kodu}</option>)}</select></div>
              <div className="field"><label>Sensör Kodu</label><input className="input" required placeholder="SONAR02" value={sensorKodu} onChange={(e) => setSensorKodu(e.target.value)} /></div>
              <div className="field"><label>Sensör Adı</label><input className="input" required placeholder="HC-SR04 Yedek" value={sensorAdi} onChange={(e) => setSensorAdi(e.target.value)} /></div>
              <div className="field">
                <label>Tip</label>
                <select className="select" value={sensorTipi} onChange={(e) => setSensorTipi(e.target.value as "mesafe" | "sicaklik" | "nem" | "isik")}>
                  <option value="mesafe">mesafe</option><option value="sicaklik">sicaklik</option><option value="nem">nem</option><option value="isik">isik</option>
                </select>
              </div>
              <div className="field"><label>Büyüklük</label><input className="input" required value={buyukluk} onChange={(e) => setBuyukluk(e.target.value)} /></div>
              <div className="field"><label>Birim</label><input className="input" required value={birim} onChange={(e) => setBirim(e.target.value)} /></div>
              <div className="field"><label>Pin</label><input className="input" placeholder="D9, D10" value={pinBilgisi} onChange={(e) => setPinBilgisi(e.target.value)} /></div>
              <div className="field"><label>Min Geçerli</label><input className="input" type="number" step="0.1" value={minVal} onChange={(e) => setMinVal(e.target.value)} /></div>
              <div className="field"><label>Maks Geçerli</label><input className="input" type="number" step="0.1" value={maxVal} onChange={(e) => setMaxVal(e.target.value)} /></div>
              <button className="btn btn-primary" type="submit" disabled={!canAdmin}>Kaydet</button>
            </form>
          )}
          <div className="table-wrap">
            <table>
              <thead><tr><th>Cihaz</th><th>Kod</th><th>Ad</th><th>Büyüklük / Birim</th><th>Pin</th><th>Geçerli Aralık</th><th>İşlem</th></tr></thead>
              <tbody>
                {sensors.map((s) => (
                  <tr key={s.sensor_id}>
                    <td className="mono">{s.cihaz_kodu}</td>
                    <td className="mono">{s.sensor_kodu}</td>
                    <td><strong>{s.sensor_adi}</strong></td>
                    <td>{s.olcum_buyuklugu} ({s.birim})</td>
                    <td className="mono">{s.pin_bilgisi || "—"}</td>
                    <td className="mono">{s.min_gecerli_deger ?? "-"} .. {s.max_gecerli_deger ?? "-"}</td>
                    <td>
                      <button className="btn btn-danger btn-sm" disabled={!canAdmin} onClick={() => api.deleteSensor(s.sensor_id).then(loadAll).then(() => showSuccess("Sensör silindi.")).catch((e) => setError(e.message))}>
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "locations" && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Konumlar</h2>
            <button className="btn btn-primary btn-sm" disabled={!canAdmin} onClick={() => setShowCreateForm((v) => !v)}>
              <Plus size={14} /> {showCreateForm ? "Kapat" : "Yeni Konum"}
            </button>
          </div>
          {showCreateForm && (
            <form onSubmit={handleCreateLocation} className="form-grid" style={{ marginBottom: "1rem", padding: "0.9rem", background: "var(--bg-subtle)", borderRadius: "var(--radius-md)", border: "1px solid var(--border)" }}>
              <div className="field"><label>Konum Adı</label><input className="input" required value={konumAdi} onChange={(e) => setKonumAdi(e.target.value)} /></div>
              <div className="field"><label>Bina</label><input className="input" value={bina} onChange={(e) => setBina(e.target.value)} /></div>
              <div className="field"><label>Kat</label><input className="input" value={kat} onChange={(e) => setKat(e.target.value)} /></div>
              <button className="btn btn-primary" type="submit" disabled={!canAdmin}>Kaydet</button>
            </form>
          )}
          <div className="table-wrap">
            <table>
              <thead><tr><th>Ad</th><th>Bina</th><th>Kat</th><th>İşlem</th></tr></thead>
              <tbody>
                {locations.map((l) => (
                  <tr key={l.konum_id}>
                    <td><strong>{l.konum_adi}</strong></td>
                    <td>{l.bina || "—"}</td>
                    <td>{l.kat || "—"}</td>
                    <td>
                      <button className="btn btn-danger btn-sm" disabled={!canAdmin} onClick={() => api.deleteLocation(l.konum_id).then(loadAll).then(() => showSuccess("Konum silindi.")).catch((e) => setError(e.message))}>
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "calibration" && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Sensör Kalibrasyonu (değer = çarpan × ham + ofset)</h2>
            <button className="btn btn-primary btn-sm" disabled={!canOperate} onClick={() => setShowCreateForm((v) => !v)}>
              <Plus size={14} /> {showCreateForm ? "Kapat" : "Yeni Kalibrasyon"}
            </button>
          </div>
          {showCreateForm && (
            <form onSubmit={handleCreateCalibration} className="form-grid" style={{ marginBottom: "1rem", padding: "0.9rem", background: "var(--bg-subtle)", borderRadius: "var(--radius-md)", border: "1px solid var(--border)" }}>
              <div className="field"><label>Sensör</label><select className="select" value={calSensorId} onChange={(e) => setCalSensorId(e.target.value)}>{sensors.map((s) => <option key={s.sensor_id} value={s.sensor_id}>{s.sensor_adi}</option>)}</select></div>
              <div className="field"><label>Çarpan (&gt; 0)</label><input className="input" type="number" step="0.0001" required value={carpan} onChange={(e) => setCarpan(e.target.value)} /></div>
              <div className="field"><label>Ofset</label><input className="input" type="number" step="0.0001" required value={ofset} onChange={(e) => setOfset(e.target.value)} /></div>
              <div className="field"><label>Not</label><input className="input" placeholder="Referans ölçüm düzeltmesi" value={calNot} onChange={(e) => setCalNot(e.target.value)} /></div>
              <button className="btn btn-primary" type="submit" disabled={!canOperate}>Uygula</button>
            </form>
          )}
          <div className="table-wrap">
            <table>
              <thead><tr><th>Sensör</th><th>Çarpan</th><th>Ofset</th><th>Durum</th><th>Not</th><th>Tarih</th><th>İşlem</th></tr></thead>
              <tbody>
                {calibrations.length === 0 ? (
                  <tr><td colSpan={7} style={{ textAlign: "center", color: "var(--text-muted)" }}>Henüz kalibrasyon kaydı yok (varsayılan 1.0 × ham + 0.0).</td></tr>
                ) : calibrations.map((k) => (
                  <tr key={k.kalibrasyon_id}>
                    <td><strong>{k.sensor_adi}</strong></td>
                    <td className="mono">{k.carpan}</td>
                    <td className="mono">{k.ofset}</td>
                    <td><span className={`badge ${k.aktif ? "badge-ok" : "badge-bilgi"}`}>{k.aktif ? "Aktif" : "Geçmiş"}</span></td>
                    <td>{k.notlar || "—"}</td>
                    <td className="mono">{new Date(k.uygulama_zamani).toLocaleString("tr-TR")}</td>
                    <td>
                      <button
                        className="btn btn-danger btn-sm"
                        disabled={!canOperate}
                        onClick={() =>
                          api
                            .deleteCalibration(k.kalibrasyon_id)
                            .then(loadAll)
                            .then(() => showSuccess("Kalibrasyon silindi."))
                            .catch((e) => setError(e.message))
                        }
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "quarantine" && (
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Karantina / Dead-Letter Kuyruğu</h2>
          </div>
          {quarantine.length === 0 ? (
            <div className="empty-state">Karantinada kayıt bulunmuyor.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>ID</th><th>Ham Veri</th><th>Hata Nedeni</th><th>Durum</th><th>İşlem</th></tr></thead>
                <tbody>
                  {quarantine.map((q) => (
                    <tr key={q.karantina_id}>
                      <td className="mono">#{q.karantina_id}</td>
                      <td>
                        <input
                          className="input mono"
                          style={{ width: "100%", minWidth: 260 }}
                          value={editQuarantine[q.karantina_id] ?? q.ham_veri}
                          disabled={q.durum !== "bekliyor" || !canOperate}
                          onChange={(e) => setEditQuarantine((p) => ({ ...p, [q.karantina_id]: e.target.value }))}
                        />
                      </td>
                      <td>{q.hata_nedeni}</td>
                      <td><span className={`badge badge-${q.durum}`}>{q.durum}</span></td>
                      <td>
                        {q.durum === "bekliyor" && (
                          <div style={{ display: "flex", gap: "0.4rem" }}>
                            <button className="btn btn-success btn-sm" disabled={!canOperate} onClick={() => handleReprocess(q)}>Yeniden İşle</button>
                            <button className="btn btn-sm" disabled={!canOperate} onClick={() => handleIgnore(q)}>Yoksay</button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
