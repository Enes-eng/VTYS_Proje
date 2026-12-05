import type {
  Alarm,
  Cihaz,
  EsikKurali,
  HealthStatus,
  Kalibrasyon,
  KarantinaKaydi,
  Konum,
  Kullanici,
  Olcum,
  OlcumListResponse,
  OlcumOzet,
  ReportsOverview,
  Sensor,
} from "./types";

export class ApiError extends Error {
  status: number;
  isDbUnavailable: boolean;

  constructor(message: string, status: number, isDbUnavailable = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isDbUnavailable = isDbUnavailable;
  }
}

let activeUserId: number | null = 1;

export function setActiveUserId(userId: number | null) {
  activeUserId = userId;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (activeUserId !== null) {
    headers.set("X-User-Id", String(activeUserId));
  }

  let response: Response;
  try {
    response = await fetch(path, { ...options, headers });
  } catch {
    throw new ApiError("Veritabanına erişilemiyor", 503, true);
  }

  if (!response.ok) {
    let detail = `İstek hatası (${response.status})`;
    let hasJsonDetail = false;
    try {
      const data = await response.json();
      if (data?.detail) {
        hasJsonDetail = true;
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // JSON parse hatası yoksayılır
    }
    const isProxyOrDbDown =
      response.status === 503 ||
      response.status === 502 ||
      response.status === 504 ||
      (!hasJsonDetail && response.status >= 500) ||
      detail.toLowerCase().includes("veritabanına erişilemiyor");
    throw new ApiError(isProxyOrDbDown ? "Veritabanına erişilemiyor" : detail, response.status, isProxyOrDbDown);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<HealthStatus>("/api/health"),
  getUsers: () => request<Kullanici[]>("/api/auth/users"),

  // Konumlar
  getLocations: () => request<Konum[]>("/api/locations"),
  createLocation: (data: { konum_adi: string; bina?: string; kat?: string; aciklama?: string }) =>
    request<Konum>("/api/locations", { method: "POST", body: JSON.stringify(data) }),
  deleteLocation: (id: number) => request<void>(`/api/locations/${id}`, { method: "DELETE" }),

  // Cihazlar
  getDevices: () => request<Cihaz[]>("/api/devices"),
  createDevice: (data: {
    konum_id: number | null;
    cihaz_kodu: string;
    cihaz_adi: string;
    model: string;
    seri_port?: string;
    durum: "aktif" | "pasif" | "bakim";
  }) => request<Cihaz>("/api/devices", { method: "POST", body: JSON.stringify(data) }),
  updateDevice: (id: number, data: Partial<Cihaz>) =>
    request<Cihaz>(`/api/devices/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteDevice: (id: number) => request<void>(`/api/devices/${id}`, { method: "DELETE" }),

  // Sensörler
  getSensors: (cihazId?: number) =>
    request<Sensor[]>(cihazId ? `/api/sensors?cihaz_id=${cihazId}` : "/api/sensors"),
  createSensor: (data: {
    cihaz_id: number;
    sensor_kodu: string;
    sensor_adi: string;
    sensor_tipi: "mesafe" | "sicaklik" | "nem" | "isik";
    olcum_buyuklugu: string;
    birim: string;
    pin_bilgisi?: string;
    min_gecerli_deger?: number | null;
    max_gecerli_deger?: number | null;
  }) => request<Sensor>("/api/sensors", { method: "POST", body: JSON.stringify(data) }),
  updateSensor: (id: number, data: Partial<Sensor>) =>
    request<Sensor>(`/api/sensors/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteSensor: (id: number) => request<void>(`/api/sensors/${id}`, { method: "DELETE" }),

  // Kalibrasyon
  getCalibrations: (sensorId?: number) =>
    request<Kalibrasyon[]>(sensorId ? `/api/calibrations?sensor_id=${sensorId}` : "/api/calibrations"),
  createCalibration: (data: { sensor_id: number; carpan: number; ofset: number; notlar?: string }) =>
    request<Kalibrasyon>("/api/calibrations", { method: "POST", body: JSON.stringify(data) }),
  deleteCalibration: (id: number) => request<void>(`/api/calibrations/${id}`, { method: "DELETE" }),

  // Ölçümler
  getMeasurements: (params: {
    sensor_id?: number | string;
    cihaz_id?: number | string;
    durum?: string;
    start_time?: string;
    end_time?: string;
    limit?: number;
    offset?: number;
  }) => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") {
        search.set(k, String(v));
      }
    });
    return request<OlcumListResponse>(`/api/measurements?${search.toString()}`);
  },
  getMeasurementSummary: (params: {
    sensor_id?: number | string;
    start_time?: string;
    end_time?: string;
  }) => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") {
        search.set(k, String(v));
      }
    });
    return request<OlcumOzet[]>(`/api/measurements/summary?${search.toString()}`);
  },
  ingestMeasurement: (data: {
    cihaz_kodu: string;
    sensor_kodu: string;
    sira_no: number;
    deger: number | null;
    durum: "OK" | "TIMEOUT" | "HATALI";
    cihaz_zamani_ms?: number;
  }) => request<Olcum>("/api/measurements/ingest", { method: "POST", body: JSON.stringify(data) }),
  ingestRawCsv: (ham_satir: string) =>
    request<Olcum>("/api/measurements/ingest-raw", { method: "POST", body: JSON.stringify({ ham_satir }) }),

  // Eşik Kuralları ve Alarmlar
  getRules: () => request<EsikKurali[]>("/api/rules"),
  createRule: (data: {
    sensor_id: number;
    kural_adi: string;
    kosul_operatoru: ">" | ">=" | "<" | "<=" | "disinda";
    esik_min?: number | null;
    esik_max?: number | null;
    seviye: "bilgi" | "uyari" | "kritik";
  }) => request<EsikKurali>("/api/rules", { method: "POST", body: JSON.stringify(data) }),
  toggleRule: (id: number, aktif: boolean) =>
    request<EsikKurali>(`/api/rules/${id}`, { method: "PUT", body: JSON.stringify({ aktif }) }),
  deleteRule: (id: number) => request<void>(`/api/rules/${id}`, { method: "DELETE" }),

  getAlarms: (durum?: string) =>
    request<Alarm[]>(durum ? `/api/alarms?durum=${encodeURIComponent(durum)}` : "/api/alarms"),
  ackAlarm: (id: number, onay_notu?: string) =>
    request<Alarm>(`/api/alarms/${id}/ack`, { method: "POST", body: JSON.stringify({ onay_notu }) }),
  resolveAlarm: (id: number) => request<Alarm>(`/api/alarms/${id}/resolve`, { method: "POST" }),

  // Karantina
  getQuarantine: (durum?: string) =>
    request<KarantinaKaydi[]>(durum ? `/api/quarantine?durum=${encodeURIComponent(durum)}` : "/api/quarantine"),
  reprocessQuarantine: (id: number, duzeltilmis_veri?: string) =>
    request<KarantinaKaydi>(`/api/quarantine/${id}/reprocess`, {
      method: "POST",
      body: JSON.stringify({ duzeltilmis_veri }),
    }),
  ignoreQuarantine: (id: number) =>
    request<KarantinaKaydi>(`/api/quarantine/${id}/ignore`, { method: "POST" }),

  // Raporlar
  getReportsOverview: () => request<ReportsOverview>("/api/reports/overview"),
};
