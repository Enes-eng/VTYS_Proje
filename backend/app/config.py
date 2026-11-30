from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Uygulama yapılandırma ayarları."""

    database_url: str = "postgresql+psycopg://sensor_user:sensor_pass@localhost:5432/sensor_db"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"
    rabbitmq_exchange: str = "sensor.topic"
    rabbitmq_live_queue: str = "canli_panel"
    rabbitmq_routing_key: str = "islenmis.#"
    rabbitmq_writer_queue: str = "veritabani_yazici"
    rabbitmq_alarm_queue: str = "alarm_kontrol"
    rabbitmq_quarantine_queue: str = "karantina"
    rabbitmq_enabled: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
