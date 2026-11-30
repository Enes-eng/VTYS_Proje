# Sensör Ağı — ER diyagramı

```mermaid
erDiagram
    rol ||--o{ kullanici : yetkilendirir
    konum o|--o{ cihaz : barindirir
    cihaz ||--o{ sensor : icerir
    sensor ||--o{ kalibrasyon : kalibre_edilir
    kullanici o|--o{ kalibrasyon : uygular
    sensor ||--o{ olcum : uretir
    sensor ||--o{ esik_kurali : izlenir
    kullanici o|--o{ esik_kurali : olusturur
    sensor ||--o{ alarm : uretir
    esik_kurali o|--o{ alarm : tetikler
    olcum o|--o{ alarm : neden_olur
    kullanici o|--o{ alarm : onaylar
    kullanici o|--o{ karantina_kaydi : isler
    olcum {
        bigint olcum_id PK
        int sensor_id FK
        varchar oturum_id "sensör ve sıra ile benzersiz"
        bigint sira_no
        numeric ham_deger
        numeric deger
        varchar durum
        timestamptz olcum_zamani
    }
    alarm {
        bigint alarm_id PK
        bigint olcum_id FK "kural ile benzersiz"
        int kural_id FK
        int sensor_id FK
        varchar durum
    }
    karantina_kaydi {
        bigint karantina_id PK
        varchar mesaj_kimligi UK
        text ham_veri
        text hata_nedeni
        varchar durum
    }
    giden_mesaj {
        varchar mesaj_id PK
        varchar routing_key
        text govde
        timestamptz olusturulma_zamani
        timestamptz yayin_zamani "NULL ise gönderim bekliyor"
    }
```

`giden_mesaj`ın iş tablolarına yabancı anahtarı yoktur: ölçüm, alarm ve karantina gibi
farklı olayları taşır. İlgili iş kaydı ile aynı transaction'da oluşturulması uygulama
servisinde sağlanır. Toplam tablo sayısı bu eklemeyle 11'dir.
