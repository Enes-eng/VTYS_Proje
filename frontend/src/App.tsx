import { useCallback, useEffect, useState } from "react";
import { Activity, BarChart3, Bell, Cpu, Database, History, Settings, Wifi } from "lucide-react";
import { api, ApiError, setActiveUserId } from "./api";
import { AlarmsPage } from "./pages/AlarmsPage";
import { LivePanelPage } from "./pages/LivePanelPage";
import { ManagementPage } from "./pages/ManagementPage";
import { MeasurementsPage } from "./pages/MeasurementsPage";
import { ReportsPage } from "./pages/ReportsPage";
import type { HealthStatus, Kullanici, LiveReading, Sensor } from "./types";

type PageTab = "live" | "measurements" | "alarms" | "management" | "reports";

export function App() {
  const [tab, setTab] = useState<PageTab>("live");
  const [users, setUsers] = useState<Kullanici[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<number>(1);
  const [sensors, setSensors] = useState<Sensor[]>([]);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [openAlarmsCount, setOpenAlarmsCount] = useState<number>(0);

  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [latestByKey, setLatestByKey] = useState<Record<string, LiveReading>>({});
  const [historyByKey, setHistoryByKey] = useState<Record<string, LiveReading[]>>({});
  const [globalDbError, setGlobalDbError] = useState<string | null>(null);

  const loadBootstrap = useCallback(async () => {
    try {
      const [h, uList, sList, alarms] = await Promise.all([
        api.getHealth().catch(() => null),
        api.getUsers(),
        api.getSensors(),
        api.getAlarms("acik"),
      ]);
      if (h) setHealth(h);
      setUsers(uList);
      setSensors(sList);
      setOpenAlarmsCount(alarms.length);
      setGlobalDbError(null);
      if (uList.length > 0 && !uList.some((u) => u.kullanici_id === selectedUserId)) {
        setSelectedUserId(uList[0].kullanici_id);
        setActiveUserId(uList[0].kullanici_id);
      }
    } catch (err) {
      if (err instanceof ApiError && err.isDbUnavailable) {
        setGlobalDbError("Veritabanına erişilemiyor");
      }
    }
  }, [selectedUserId]);

  useEffect(() => {
    setActiveUserId(selectedUserId);
  }, [selectedUserId]);

  useEffect(() => {
    loadBootstrap();
    const timer = window.setInterval(() => {
      api.getHealth().then(setHealth).catch(() => {});
    }, 10000);
    return () => window.clearInterval(timer);
  }, [loadBootstrap]);

  // WebSocket bağlantısı (FastAPI canlı panel akışı)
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
            setLatestByKey(latestMap);
            setHistoryByKey(msg.history || {});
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

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <Cpu size={20} />
          </div>
          <div>
            <h1>Sensör Ağı İzleme ve Yönetim Sistemi</h1>
            <p>YMH303 Veri Tabanı Yönetim Sistemleri · PostgreSQL + RabbitMQ + FastAPI + React</p>
          </div>
        </div>

        <div className="topbar-right">
          <span className={`status-pill ${globalDbError || health?.database_connected === false ? "err" : "ok"}`}>
            <Database size={14} />
            {globalDbError || health?.database_connected === false ? "Veritabanına erişilemiyor" : "DB Bağlı"}
          </span>

          <span className={`status-pill ${wsConnected ? "ok" : "warn"}`}>
            <Wifi size={14} />
            {wsConnected ? "Canlı Akış Aktif" : "WS Bağlanıyor"}
          </span>

          <span className={`status-pill ${health?.rabbitmq_connected ? "ok" : "warn"}`}>
            {health?.rabbitmq_connected ? "RabbitMQ Bağlı" : "RabbitMQ Bekleniyor"}
          </span>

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

      <nav className="nav-tabs">
        <button className={`nav-tab ${tab === "live" ? "active" : ""}`} onClick={() => setTab("live")}>
          <Activity size={16} /> Canlı Panel
        </button>
        <button
          className={`nav-tab ${tab === "measurements" ? "active" : ""}`}
          onClick={() => setTab("measurements")}
        >
          <History size={16} /> Ölçümler
        </button>
        <button className={`nav-tab ${tab === "alarms" ? "active" : ""}`} onClick={() => setTab("alarms")}>
          <Bell size={16} /> Alarmlar
          {openAlarmsCount > 0 && <span className="badge-count">{openAlarmsCount}</span>}
        </button>
        <button
          className={`nav-tab ${tab === "management" ? "active" : ""}`}
          onClick={() => setTab("management")}
        >
          <Settings size={16} /> Cihaz / Sensör Yönetimi
        </button>
        <button className={`nav-tab ${tab === "reports" ? "active" : ""}`} onClick={() => setTab("reports")}>
          <BarChart3 size={16} /> Raporlar
        </button>
      </nav>

      <main className="main-content">
        {tab === "live" && (
          <LivePanelPage
            sensors={sensors}
            latestByKey={latestByKey}
            historyByKey={historyByKey}
            canOperate={canOperate}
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
  );
}

export default App;
