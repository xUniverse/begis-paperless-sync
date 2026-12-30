# Änderungsverlauf

## Ab 1.2.0

Das fortlaufende [Änderungsprotokoll je Version](https://github.com/xUniverse/begis-paperless-sync/releases) wird aus den Commit-Nachrichten erstellt.

### 1.2.2-beta.4 · Vorabversion

- Vor dem Portalzugriff auf Paperless warten, auch direkt nach einem Containerstart.
- Vorübergehende Lesefehler nach 5, 15 und 30 Minuten erneut prüfen.
- Fehlerursache und Wiederanlauf über MQTT anzeigen. Nach erfolgreicher Synchronisierung Fehlerstatus zurücksetzen.
- Unsichere Uploads nicht wiederholen. Die reguläre Intervallkonfiguration bleibt erhalten.

### 1.2.2-beta.3 · Vorabversion

- Schrägstrich im Titel neuer Gehaltsabrechnungen, etwa „Gehaltsabrechnung 09/2026“ und „Gehaltsabrechnung 12/2026“.

### 1.2.2-beta.2 · Vorabversion

- Neue Gehaltsabrechnungen erhalten den Titel „Gehaltsabrechnung MM-JJJJ“, zum Beispiel „Gehaltsabrechnung 09-2026“.
- Der Abrechnungsmonat kommt weiterhin aus dem Belegdatum. Dokumenttyp, Scan-Datum und bestehende Dokumente bleiben unverändert.

### 1.2.2-beta.1 · Vorabversion

- Standardintervall und Ersatzwert der Überwachung auf 24 Stunden gesetzt. Manuell gespeicherte Intervalle bleiben erhalten.
- Scan-Datum für neue Paperless-Importe und den MQTT-Sensor zum letzten Dokument übernommen. Der Abrechnungsmonat im Titel bleibt erhalten.

### 1.2.1

- Eigenes Icon für die Unraid-Vorlage.
- Konfiguriertes Intervall per MQTT Discovery und Vorlage zur externen Überwachung in Home Assistant.

### 1.2.0

- Updates über die GitHub Container Registry mit latest und festen Versionen.
- Automatische Tests, Versionsnummern und Release-Notizen auf main.
- Unraid-Vorlage und Migrationsanleitung für bestehende Installationen.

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
