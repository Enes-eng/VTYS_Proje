import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCircle2, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { api, ApiError } from "../api";
import type { Alarm, EsikKurali, Sensor } from "../types";

interface AlarmsPageProps {
  sensors: Sensor[];
  canOperate: boolean;
  canAdmin: boolean;
  onDataMutated: () => void;
}

export function AlarmsPage({ sensors, canOperate, canAdmin, onDataMutated }: AlarmsPageProps) {
  const [alarms, setAlarms] = useState<Alarm[]>([]);
  const [rules, setRules] = useState<EsikKurali[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [noteById, setNoteById] = useState<Record<number, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Yeni Kural Formu
  const [sensorId, setSensorId] = useState<string>("");
  const [kuralAdi, setKuralAdi] = useState<string>("");
  const [op, setOp] = useState<">" | ">=" | "<" | "<=" | "disinda">(">");
  const [esikMin, setEsikMin] = useState<string>("");
  const [esikMax, setEsikMax] = useState<string>("30");
  const [seviye, setSeviye] = useState<"bilgi" | "uyari" | "kritik">("uyari");

  useEffect(() => {
    if (sensors.length > 0 && !sensorId) {
      setSensorId(String(sensors[0].sensor_id));
    }
  }, [sensors, sensorId]);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [alarmRes, ruleRes] = await Promise.all([
        api.getAlarms(statusFilter || undefined),
        api.getRules(),
      ]);
      setAlarms(alarmRes);
      setRules(ruleRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Veritabanına erişilemiyor");
    }
  }, [statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAck = async (alarmId: number) => {
    setError(null);
    try {
      await api.ackAlarm(alarmId, noteById[alarmId] || undefined);
      setSuccess(`Alarm #${alarmId} onaylandı.`);
      await loadData();
      onDataMutated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Alarm onaylanamadı.");
    }
  };

  const handleResolve = async (alarmId: number) => {
    setError(null);
    try {
      await api.resolveAlarm(alarmId);
      setSuccess(`Alarm #${alarmId} çözüldü olarak işaretlendi.`);
      await loadData();
      onDataMutated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Alarm güncellenemedi.");
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await api.createRule({
        sensor_id: Number(sensorId),
        kural_adi: kuralAdi,
        kosul_operatoru: op,
        esik_min: esikMin !== "" ? Number(esikMin) : null,
        esik_max: esikMax !== "" ? Number(esikMax) : null,
        seviye,
      });
      setKuralAdi("");
      setSuccess("Eşik kuralı eklendi.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Kural eklenemedi.");
    }
  };

  const handleToggleRule = async (rule: EsikKurali) => {
    try {
      await api.toggleRule(rule.kural_id, !rule.aktif);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Kural güncellenemedi.");
    }
  };

  const handleDeleteRule = async (kuralId: number) => {
    try {
      await api.deleteRule(kuralId);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Kural silinemedi.");
    }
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

      {/* Alarmlar */}
      <div className="panel-section">
        <div className="section-title">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <Bell size={18} color="#f59e0b" />
            Alarm Merkezi ve Onaylama
          </span>
          <select
            className="select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">Tüm Durumlar</option>
            <option value="acik">Açık Alarmlar</option>
            <option value="onaylandi">Onaylananlar</option>
            <option value="cozuldu">Çözülenler</option>
          </select>
        </div>

        {alarms.length === 0 ? (
          <div className="empty-state">Seçili filtrede alarm bulunmuyor.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Zaman</th>
                  <th>Sensör</th>
                  <th>Seviye</th>
                  <th>Mesaj</th>
                  <th>Durum</th>
                  <th>Onay Bilgisi</th>
                  <th>İşlem</th>
                </tr>
              </thead>
              <tbody>
                {alarms.map((a) => (
                  <tr key={a.alarm_id}>
                    <td className="mono">{new Date(a.tetiklenme_zamani).toLocaleString("tr-TR")}</td>
                    <td>
                      <strong>{a.sensor_adi}</strong> <span className="sensor-meta">({a.cihaz_kodu})</span>
                    </td>
                    <td>
                      <span className={`badge badge-${a.seviye}`}>{a.seviye.toUpperCase()}</span>
                    </td>
                    <td>{a.mesaj}</td>
                    <td>
                      <span className={`badge badge-${a.durum}`}>{a.durum}</span>
                    </td>
                    <td>
                      {a.onaylayan_adi
                        ? `${a.onaylayan_adi} (${a.onay_notu || "Not yok"})`
                        : "—"}
                    </td>
                    <td>
                      {a.durum === "acik" && (
                        <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                          <input
                            className="input"
                            style={{ width: 130, padding: "0.28rem 0.5rem" }}
                            placeholder="Onay notu"
                            value={noteById[a.alarm_id] || ""}
                            onChange={(e) =>
                              setNoteById((prev) => ({ ...prev, [a.alarm_id]: e.target.value }))
                            }
                            disabled={!canOperate}
                          />
                          <button
                            className="btn btn-success btn-sm"
                            onClick={() => handleAck(a.alarm_id)}
                            disabled={!canOperate}
                          >
                            <CheckCircle2 size={14} />
                            Onayla
                          </button>
                        </div>
                      )}
                      {a.durum === "onaylandi" && (
                        <button
                          className="btn btn-sm"
                          onClick={() => handleResolve(a.alarm_id)}
                          disabled={!canOperate}
                        >
                          Çözüldü
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Eşik Kuralları */}
      <div className="panel-section">
        <div className="section-title">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <ShieldAlert size={18} color="#38bdf8" />
            Eşik Kuralları (Otomatik Alarm Koşulları)
          </span>
        </div>

        <form onSubmit={handleCreateRule} className="form-grid" style={{ marginBottom: "1rem" }}>
          <div className="field">
            <label>Sensör</label>
            <select className="select" value={sensorId} onChange={(e) => setSensorId(e.target.value)}>
              {sensors.map((s) => (
                <option key={s.sensor_id} value={s.sensor_id}>
                  {s.sensor_adi} ({s.birim})
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Kural Adı</label>
            <input
              className="input"
              required
              placeholder="Örn: Kritik Yakınlık"
              value={kuralAdi}
              onChange={(e) => setKuralAdi(e.target.value)}
            />
          </div>
          <div className="field">
            <label>Operatör</label>
            <select
              className="select"
              value={op}
              onChange={(e) => setOp(e.target.value as ">" | ">=" | "<" | "<=" | "disinda")}
            >
              <option value=">">&gt; (Büyüktür)</option>
              <option value=">=">&gt;= (Büyük Eşit)</option>
              <option value="<">&lt; (Küçüktür)</option>
              <option value="<=">&lt;= (Küçük Eşit)</option>
              <option value="disinda">Aralık Dışında</option>
            </select>
          </div>
          <div className="field">
            <label>Alt Eşik</label>
            <input
              className="input"
              type="number"
              step="0.1"
              value={esikMin}
              onChange={(e) => setEsikMin(e.target.value)}
            />
          </div>
          <div className="field">
            <label>Üst Eşik</label>
            <input
              className="input"
              type="number"
              step="0.1"
              value={esikMax}
              onChange={(e) => setEsikMax(e.target.value)}
            />
          </div>
          <div className="field">
            <label>Seviye</label>
            <select
              className="select"
              value={seviye}
              onChange={(e) => setSeviye(e.target.value as "bilgi" | "uyari" | "kritik")}
            >
              <option value="bilgi">Bilgi</option>
              <option value="uyari">Uyarı</option>
              <option value="kritik">Kritik</option>
            </select>
          </div>
          <button className="btn btn-primary" type="submit" disabled={!canOperate}>
            <Plus size={15} />
            Kural Ekle
          </button>
        </form>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Sensör</th>
                <th>Kural Adı</th>
                <th>Koşul</th>
                <th>Seviye</th>
                <th>Durum</th>
                <th>İşlem</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((r) => (
                <tr key={r.kural_id}>
                  <td>{r.sensor_adi}</td>
                  <td>{r.kural_adi}</td>
                  <td className="mono">
                    {r.kosul_operatoru} {r.esik_min ?? ""} {r.esik_min !== null && r.esik_max !== null ? ".." : ""}{" "}
                    {r.esik_max ?? ""} {r.birim}
                  </td>
                  <td>
                    <span className={`badge badge-${r.seviye}`}>{r.seviye}</span>
                  </td>
                  <td>
                    <button
                      className="btn btn-sm"
                      onClick={() => handleToggleRule(r)}
                      disabled={!canOperate}
                    >
                      {r.aktif ? "Aktif" : "Pasif"}
                    </button>
                  </td>
                  <td>
                    <button
                      className="btn btn-danger btn-sm"
                      onClick={() => handleDeleteRule(r.kural_id)}
                      disabled={!canAdmin}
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
    </div>
  );
}
