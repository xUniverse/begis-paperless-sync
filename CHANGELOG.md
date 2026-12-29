# Änderungsverlauf

## 1.1.1 · 29.12.2026

- Unterstützt die Paperless-Felder `related_document`, `related_document_ids` und `result_data.document_id`.
- Nur eindeutige erfolgreiche Zuordnungen bestätigen. Mehrdeutige Antworten offen lassen.
- Test für die nachträgliche Bestätigung von 13 gespeicherten Aufträgen ohne erneuten Upload.
- Lokales Update über update.sh und den Repository-Eintrag der bestehenden Unraid-Instanz.

## 1.1.0 · 29.12.2026

- Unraid-Vorlage mit Einstellungen für Portalzugang, Paperless, MQTT und Prüfintervall.
- Übernahme des bisherigen Importverlaufs und konfigurierbare Prüfung des Erstbestands.
- Download und Import in Paperless im Betrieb vom Nutzer bestätigt.
- Für die Sicherung wurden persönliche Vorgaben und lokale Netzwerkadressen durch Beispiele ersetzt.

## 1.0.0

- Mehrfachimport mit SQLite, Duplikatprüfung, Auftragsverfolgung und MQTT Discovery.

## 0.1.0

- Erster Downloadtest mit PDF-Strukturprüfung.
