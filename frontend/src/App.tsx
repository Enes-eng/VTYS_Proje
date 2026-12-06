import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, BarChart3, Bell, Cpu, History, Pause, Settings } from "lucide-react";
import { api, ApiError, setActiveUserId } from "./api";
import { AlarmsPage } from "./pages/AlarmsPage";
import { LivePanelPage } from "./pages/LivePanelPage";
import { ManagementPage } from "./pages/ManagementPage";
import { MeasurementsPage } from "./pages/MeasurementsPage";
import { ReportsPage } from "./pages/ReportsPage";
import type { EsikKurali, HealthStatus, Kullanici, LiveReading, Sensor } from "./types";

type PageTab = "live" | "measurements" | "alarms" | "management" | "reports";

const PAGE_META: Record<PageTab, { title: string; subtitle: string }> = {
  live: {
    title: "Canlı Sensör Paneli",
    subtitle: "Gerçek zamanlı sensör değerleri, eşik sınırları ve anlık zaman serisi grafiği",
  },
  measurements: {
    title: "Ölçüm Geçmişi ve Sorgulama",
    subtitle: "Sensör, durum ve tarih-saat aralığına göre filtrelenmiş kalıcı ölçümler",
  },
  alarms: {
    title: "Alarmlar ve Eşik Kuralları",
    subtitle: "Otomatik alarm tetikleyicileri ve operatör onay akışı",
  },
  management: {
    title: "Cihaz, Sensör ve Veri Yönetimi",
    subtitle: "Arduino düğümleri, konumlar, kalibrasyon katsayıları ve karantina kayıtları",
  },
  reports: {
    title: "İş Sorguları ve Performans Raporları",
    subtitle: "Sensör güvenilirlik oranları, timeout analizi ve konum bazlı alarm dağılımı",
  },
};

export function App() {
  const [tab, setTab] = useState<PageTab>("live");
  const [users, setUsers] = useState<Kullanici[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<number>(1);
  const [sensors, setSensors] = useState<Sensor[]>([]);
  const [rules, setRules] = useState<EsikKurali[]>([]);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [openAlarmsCount, setOpenAlarmsCount] = useState<number>(0);

  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [latestByKey, setLatestByKey] = useState<Record<string, LiveReading>>({});
  const [historyByKey, setHistoryByKey] = useState<Record<string, LiveReading[]>>({});
  const [globalDbError, setGlobalDbError] = useState<string | null>(null);

  // Otomatik akış simülatörü sekme değişse de App seviyesinde çalışmaya devam eder
  const [autoStream, setAutoStream] = useState<boolean>(false);
  const simStateRef = useRef<Record<string, number>>({
    SONAR01: 24.5,
    DHT11_TEMP: 24.0,
    DHT11_HUM: 52.0,
    LDR01: 540,
  });

  const loadBootstrap = useCallback(async () => {
    try {
      const [h, uList, sList, rList, alarms, recentMeasurements] = await Promise.all([
        api.getHealth(),
        api.getUsers(),
        api.getSensors(),
        api.getRules(),
        api.getAlarms("acik"),
        api.getMeasurements({ limit: 160 }),
      ]);
      setHealth(h);
      setUsers(uList);
      setSensors(sList);
      setRules(rList);
      setOpenAlarmsCount(alarms.length);
      setGlobalDbError(null);

      // Veritabanındaki geçmiş kayıtlarla grafik ve kartları doldur (en eski -> en yeni)
      if (recentMeasurements.kayitlar.length > 0) {
        const dbLatest: Record<string, LiveReading> = {};
        const dbHistory: Record<string, LiveReading[]> = {};
        const chronological = [...recentMeasurements.kayitlar].reverse();

        for (const m of chronological) {
          const key = `${m.cihaz_kodu}:${m.sensor_kodu}`;
          const lr: LiveReading = {
            key,
            sensor_id: m.sensor_id,
            cihaz_kodu: m.cihaz_kodu,
            sensor_kodu: m.sensor_kodu,
            sensor_adi: m.sensor_adi,
            olcum_buyuklugu: m.olcum_buyuklugu,
            birim: m.birim,
            sira_no: m.sira_no,
            deger: m.deger,
            durum: m.durum,
            durum_metni: m.durum_metni,
            olcum_zamani: m.olcum_zamani,
            ulasma_zamani: m.olcum_zamani,
          };
          dbLatest[key] = lr;
          if (!dbHistory[key]) dbHistory[key] = [];
          dbHistory[key].push(lr);
        }
        Object.keys(dbHistory).forEach((k) => {
          dbHistory[k] = dbHistory[k].slice(-60);
        });

        setLatestByKey((prev) => ({ ...dbLatest, ...prev }));
        setHistoryByKey((prev) => {
          const merged: Record<string, LiveReading[]> = { ...dbHistory };
          for (const [k, v] of Object.entries(prev)) {
            if (v.length > (merged[k]?.length || 0)) {
              merged[k] = v;
            }
          }
          return merged;
        });
      }

      if (uList.length > 0 && !uList.some((u) => u.kullanici_id === selectedUserId)) {
        setSelectedUserId(uList[0].kullanici_id);
        setActiveUserId(uList[0].kullanici_id);
      }
    } catch (err) {
      setHealth(null);
      if (err instanceof ApiError && err.isDbUnavailable) {
        setGlobalDbError("Veritabanına veya Backend API'ye (127.0.0.1:8000) erişilemiyor");
      } else {
        setGlobalDbError("Backend API sunucusuna bağlanılamadı");
      }
    }
  }, [selectedUserId]);

  useEffect(() => {
    setActiveUserId(selectedUserId);
  }, [selectedUserId]);

  useEffect(() => {
    loadBootstrap();
    const timer = window.setInterval(() => {
      api
        .getHealth()
        .then((h) => {
          setHealth(h);
          if (h.database_connected && sensors.length === 0) {
            loadBootstrap();
          }
        })
        .catch(() => {
          setHealth(null);
          setGlobalDbError("Veritabanına veya Backend API'ye (127.0.0.1:8000) erişilemiyor");
        });
    }, 5000);
    return () => window.clearInterval(timer);
  }, [loadBootstrap, sensors.length]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let unmounted = false;

    const connect = () => {
      if (unmounted) return;
      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      const wsUrl = `${protocol}://${window.location.host}/ws/live`;
      ws = new WebSocket(wsUrl);

      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (!unmounted) {
          reconnectTimer = window.setTimeout(connect, 3000);
        }
      };
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === "snapshot") {
            const latestMap: Record<string, LiveReading> = {};
            for (const r of msg.latest || []) {
              latestMap[r.key] = r;
            }
            if (Object.keys(latestMap).length > 0) {
              setLatestByKey((prev) => ({ ...prev, ...latestMap }));
            }
            if (msg.history && Object.keys(msg.history).length > 0) {
              setHistoryByKey((prev) => ({ ...prev, ...msg.history }));
            }
          } else if (msg.type === "reading" && msg.reading) {
            const r: LiveReading = msg.reading;
            setLatestByKey((prev) => ({ ...prev, [r.key]: r }));
            setHistoryByKey((prev) => {
              const existing = prev[r.key] || [];
              const next = [...existing, r].slice(-60);
              return { ...prev, [r.key]: next };
            });
          } else if (msg.type === "alarm") {
            setOpenAlarmsCount((c) => c + 1);
          }
        } catch {
          // geçersiz mesaj yoksayılır
        }
      };
    };

    connect();
    return () => {
      unmounted = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  const currentUser = users.find((u) => u.kullanici_id === selectedUserId);
  const canAdmin = currentUser?.rol_adi === "admin";
  const canOperate = currentUser?.rol_adi === "admin" || currentUser?.rol_adi === "operator";
  const dbUnavailable = Boolean(globalDbError) || health === null || health.database_connected === false;

  const sendSimulatedTick = useCallback(async () => {
    if (sensors.length === 0) return;
    const baseSira = Date.now();
    for (let i = 0; i < sensors.length; i++) {
      const s = sensors[i];
      const code = s.sensor_kodu;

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
        nextVal =
          Math.random() < 0.15
            ? 11 + Math.random() * 3.5
            : Math.max(8, Math.min(80, prev + (Math.random() - 0.5) * 8));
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

  useEffect(() => {
    if (!autoStream || !canOperate) {
      if (autoStream && !canOperate) setAutoStream(false);
      return;
    }
    let active = true;

    const runTick = async () => {
      if (!active) return;
      try {
        await sendSimulatedTick();
      } catch {
        if (active) setAutoStream(false);
      }
    };

    runTick();
    const id = window.setInterval(runTick, 2000);
    return () => {
      active = false;
      window.clearInterval(id);
    };
  }, [autoStream, canOperate, sendSimulatedTick]);

  return (
    <div className="layout-shell">
      <aside className="sidebar">
        <div>
          <div className="brand">
            <div className="brand-icon">
              <Cpu size={20} />
            </div>
            <div>
              <h1 className="brand-title">Sensör Ağı</h1>
              <p className="brand-sub">YMH303 · İzleme ve Yönetim</p>
            </div>
          </div>

          <nav className="sidebar-nav">
            <button className={`nav-item ${tab === "live" ? "active" : ""}`} onClick={() => setTab("live")}>
              <span className="nav-item-left">
                <Activity size={17} /> Canlı Panel
              </span>
            </button>

            <button
              className={`nav-item ${tab === "measurements" ? "active" : ""}`}
              onClick={() => setTab("measurements")}
            >
              <span className="nav-item-left">
                <History size={17} /> Ölçümler
              </span>
            </button>

            <button className={`nav-item ${tab === "alarms" ? "active" : ""}`} onClick={() => setTab("alarms")}>
              <span className="nav-item-left">
                <Bell size={17} /> Alarmlar
              </span>
              {openAlarmsCount > 0 && <span className="badge-count">{openAlarmsCount}</span>}
            </button>

            <button
              className={`nav-item ${tab === "management" ? "active" : ""}`}
              onClick={() => setTab("management")}
            >
              <span className="nav-item-left">
                <Settings size={17} /> Yönetim
              </span>
            </button>

            <button className={`nav-item ${tab === "reports" ? "active" : ""}`} onClick={() => setTab("reports")}>
              <span className="nav-item-left">
                <BarChart3 size={17} /> Raporlar
              </span>
            </button>
          </nav>
        </div>

        <div className="sidebar-status">
          <div className="sidebar-status-title">Altyapı Durumu</div>
          <div className="status-row">
            <span>Veritabanı</span>
            <span className="status-dot-wrap">
              <span className={`dot ${dbUnavailable ? "err" : "ok"}`} />
              {dbUnavailable ? "Erişilemiyor" : "Bağlı"}
            </span>
          </div>
          <div className="status-row">
            <span>Canlı Akış (WS)</span>
            <span className="status-dot-wrap">
              <span className={`dot ${wsConnected ? "ok" : "warn"}`} />
              {wsConnected ? "Aktif" : "Bağlanıyor"}
            </span>
          </div>
          <div className="status-row">
            <span>RabbitMQ</span>
            <span className="status-dot-wrap">
              <span className={`dot ${health?.rabbitmq_connected ? "ok" : "warn"}`} />
              {health?.rabbitmq_connected ? "Bağlı" : "Bekleniyor"}
            </span>
          </div>
        </div>
      </aside>

      <div className="workspace">
        <header className="page-header">
          <div>
            <h2 className="page-header-title">{PAGE_META[tab].title}</h2>
            <p className="page-header-sub">{PAGE_META[tab].subtitle}</p>
          </div>

          <div className="header-actions">
            {autoStream && (
              <button
                className="btn btn-danger btn-sm"
                onClick={() => setAutoStream(false)}
                title="Arka planda çalışan otomatik veri akışını durdur"
              >
                <Pause size={13} />
                Akış Aktif · Durdur
              </button>
            )}
            <select
              className="select"
              aria-label="Aktif Kullanıcı Rolü"
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(Number(e.target.value))}
            >
              {users.map((u) => (
                <option key={u.kullanici_id} value={u.kullanici_id}>
                  {u.ad_soyad} ({u.rol_adi})
                </option>
              ))}
            </select>
          </div>
        </header>

        <main className="main-content">
          {dbUnavailable && (
            <div className="alert-banner error">
              <span>
                <strong>Bağlantı yok:</strong>{" "}
                {globalDbError || "Veritabanına veya Backend API (127.0.0.1:8000) sunucusuna erişilemiyor."}
              </span>
              <button className="btn btn-sm" onClick={loadBootstrap}>
                Yeniden Dene
              </button>
            </div>
          )}

          {tab === "live" && (
            <LivePanelPage
              sensors={sensors}
              rules={rules}
              latestByKey={latestByKey}
              historyByKey={historyByKey}
              canOperate={canOperate}
              autoStream={autoStream}
              onToggleAutoStream={() => setAutoStream((v) => !v)}
              onSendSingleBurst={sendSimulatedTick}
              onDataMutated={loadBootstrap}
            />
          )}
          {tab === "measurements" && <MeasurementsPage sensors={sensors} />}
          {tab === "alarms" && (
            <AlarmsPage
              sensors={sensors}
              canOperate={canOperate}
              canAdmin={canAdmin}
              onDataMutated={loadBootstrap}
            />
          )}
          {tab === "management" && (
            <ManagementPage canAdmin={canAdmin} canOperate={canOperate} onDataMutated={loadBootstrap} />
          )}
          {tab === "reports" && <ReportsPage />}
        </main>
      </div>
    </div>
  );
}

export default App;
