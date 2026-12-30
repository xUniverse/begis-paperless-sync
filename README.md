<img src="assets/icon.png" width="72" alt="BEGIS Sync">

# BEGIS Sync für Unraid

Automatischer PDF-Import aus BEGIS PersoCloud (Kliniken Heidenheim) nach Paperless-ngx. Der Container speichert den Importverlauf in SQLite und meldet den Status über MQTT an Home Assistant. Eigenständiges Projekt ohne Verbindung zum Portalbetreiber. Nur für berechtigte Konten nutzen.

## Vorabversion 1.2.2-beta.4

Zum Testen in Unraid das Repository auf `ghcr.io/xuniverse/begis-paperless-sync:1.2.2-beta.4` stellen. `latest` bleibt auf dem stabilen Stand.

Nach dem Start prüft der Dienst sofort und wartet nach jedem Lauf standardmäßig 24 Stunden. Unraid behält explizit gespeicherte Werte auch bei Updates bei. Für den Tagesrhythmus unter **Docker → BEGIS-Sync → Edit → Abfrageintervall (Stunden)** den Wert **24** eintragen und mit **Apply** übernehmen.

Neue Gehaltsabrechnungen erhalten Titel wie `Gehaltsabrechnung 09/2026` und `Gehaltsabrechnung 10/2026`. Der Dokumenttyp bleibt `Gehaltsabrechnung`.

Für neue Importe wird das Scan-Datum aus BEGIS als Dokumentendatum an Paperless übergeben. Der MQTT-Sensor „Letztes Dokumentdatum“ zeigt das neueste Scan-Datum der Portalliste. Der Abrechnungsmonat im Titel richtet sich weiter nach dem ursprünglichen Belegdatum, auch bei späterer Bereitstellung. Bereits archivierte Dokumente bleiben unverändert.

## Wechsel vom lokalen Image

1. Den ersten Import abschließen und den bisherigen Appdata-Pfad prüfen. Die Datenbank im gestoppten Zustand sichern.
2. Unter **Docker → BEGIS-Sync → Edit** nur das Feld **Repository** auf `ghcr.io/xuniverse/begis-paperless-sync:latest` ändern. Namen, Variablen und insbesondere den Host-Pfad für `/data` beibehalten.
3. **Apply** wählen und die Logs prüfen. Nur eine Instanz verwenden. Der Container prüft beim Start erneut. Bei vorhandener Datenbank bleibt der Importverlauf erhalten.
4. Spätere Aktualisierungen über **Docker → Check for Updates → Apply Update** installieren. Der Tag latest verweist auf das aktuelle getestete Image. Er startet keine zeitgesteuerte Installation auf dem Host.
5. Für einen festen Stand das numerische Tag aus den [Releases](https://github.com/xUniverse/begis-paperless-sync/releases) einsetzen. Das bisherige lokale Image `begis-sync:1.1.1` bleibt ein Rückweg, solange es auf dem Server vorhanden ist.

## Neuinstallation

Die leere Vorlage im Unraid-Terminal installieren. Vorhandene Vorlagen werden geschützt.

```bash
dest=/boot/config/plugins/dockerMan/templates-user/my-BEGIS-Sync.xml
mkdir -p "$(dirname "$dest")"
if [ ! -e "$dest" ]; then
  curl -fsSL https://raw.githubusercontent.com/xUniverse/begis-paperless-sync/main/my-BEGIS-Sync.xml -o "$dest"
fi
```

Docker → Add Container → Template → BEGIS-Sync wählen. Zugangsdaten ergänzen, Beispieladressen und Stammdaten ersetzen, Erstbestand prüfen. Apply startet den Import. Autostart im Docker-Tab einschalten.

## Versionierung

Solange die Datei `PRE_RELEASE` vorhanden ist, erscheinen Änderungen auf main als nummerierte Beta-Versionen mit eigenem Docker-Tag und GitHub-Pre-Release. Der stabile Kanal bleibt unverändert. Erst nach Freigabe die Datei in einem eigenen Release-Commit entfernen. Der nächste stabile Patch baut auf dem letzten stabilen 1.2.x-Tag auf. Jeder Commit sollte die Änderungen im Titel und Text für das Änderungsprotokoll beschreiben.

## Eingabefelder

| Feld | Einstellung |
|---|---|
| BEGIS Benutzername und Passwort | Persönlicher Zugang zum BEGIS-Portal |
| Abfrageintervall | Ganze Stunden, Standard 24, zulässig 1 bis 8760 |
| Paperless URL | http://paperless.example.invalid:8000 ohne /api |
| Paperless API-Token | Aus dem Benutzerprofil, ohne Präfix |
| Korrespondent und Schlagwort | Arbeitgeber und Personal, frei änderbar |
| Fehlende Stammdaten anlegen | false verwendet nur bereits vorhandene Namen. true erstellt fehlende Typen, Tag und Korrespondent |
| MQTT Broker und Port | mqtt.example.invalid und 1883 |
| MQTT Benutzername und Passwort | Benutzer des MQTT-Brokers |
| Erwartete Dokumente | 13 beim Erstimport. Bei geändertem Bestand erst die tatsächliche Zahl prüfen |
| Appdata | Ordner der SQLite-Datenbank und Diagnose, für dasselbe Konto und Archiv beibehalten |

Bei „Apply“ wird der Container gegebenenfalls neu erstellt. Der Importverlauf bleibt im gemounteten Ordner. Bei einem Wechsel zu einem anderen Portalbenutzer oder Paperless-Archiv zuerst einen separaten Datenordner mit Besitzer 10001 und Rechten 700 vorbereiten. Nur eine Instanz gleichzeitig betreiben.

## Sicherheit

Passwörter und Token werden als maskierte Felder angefordert. Unraid speichert die Werte lesbar auf dem Boot-Stick in der Benutzervorlage und Docker in der Containerkonfiguration. Auch Bildschirmfotos von „Apply“, Docker-Inspektion, Backups oder Diagnosepakete können Geheimnisse enthalten. Keine ausgefüllte XML, keine Konfigurationsdateien und keine Zugangsdaten teilen. Zugriff auf Unraid, Boot-Stick, Appdata und Sicherungen beschränken. HTTP und MQTT übertragen im lokalen Netz unverschlüsselt. Nur in einem vertrauenswürdigen abgeschotteten LAN verwenden. Keine Portfreigaben erforderlich.

Paperless benötigt Rechte zum Anzeigen und Hinzufügen von Dokumenten sowie Lesen der Aufgaben, Tags, Typen und Korrespondenten. Bei Neuanlage zusätzlich passende Schreibrechte. Home Assistant benötigt MQTT Discovery mit Präfix homeassistant. Der Broker muss Publizieren auf begis_sync/# und homeassistant/+/begis_sync/+/config sowie Lesen von begis_sync/run und begis_sync/set_auto erlauben. Nur vertrauenswürdige Clients dürfen Steuerbefehle senden.

## Wiederanlauf bei Verbindungsfehlern

Im Dauerbetrieb prüft der Container vor der BEGIS-Anmeldung, ob Paperless erreichbar ist. Bei vorübergehenden Verbindungsfehlern, Zeitüberschreitungen oder HTTP 408, 500, 502, 503 und 504 bei Leseanfragen folgt ein neuer Versuch nach 5, 15 und 30 Minuten ab dem ersten Fehler. Das gilt auch beim gemeinsamen Start der Container. Der normale Rhythmus von standardmäßig 24 Stunden läuft nach Abschluss weiter.

Während der Wartezeit zeigt MQTT den Fehler und den geplanten Versuch. Der manuelle Start zieht den nächsten Versuch vor. Ausschalten der Automatik beendet das Warten. Nach erfolgreichem Abgleich wechseln die Sensoren zu „Bereit“ und „Kein Fehler“. Bei einer vorübergehenden Störung sendet der Container erst nach Ausschöpfen der Versuche ein Fehlerereignis. Die separate Überwachung in Home Assistant bleibt davon unabhängig.

Keine automatische Schnellwiederholung für Schreibanfragen, unklare Uploads, Zugriffs- und Zertifikatsfehler oder eine fehlgeschlagene BEGIS-Anmeldung. Bei unklarem Upload den Aufgabenstatus in Paperless prüfen. Die Diagnose gibt weder Adressen noch Zugangsdaten aus.

## Betrieb und Diagnose

Der Dienst prüft nach Start und anschließend im eingestellten Abstand. Bei deaktivierter Automatik ist ein manueller Start über MQTT möglich. Bekannte Dateien werden nach sieben Tagen erneut verglichen. Als Korrekturen erkannte PDFs werden separat importiert. Auch geänderte PDF-Metadaten können einen erneuten Import auslösen. Keine automatische Löschung. Die Auftragsnummer allein zählt noch nicht als bestätigter Import.

- Bei „Warte auf MQTT“ Zugangsdaten und Netzwerk prüfen. Änderungen über Edit → Apply speichern.
- Bei Anmeldeproblemen oder unbekannter Listenansicht verhindert eine gespeicherte Pause wiederholte Fehlversuche. Ursache zuerst beheben. Danach im Terminal

      docker exec BEGIS-Sync python main.py unlock
      docker restart BEGIS-Sync

- queued bedeutet noch unbestätigt. Beim nächsten Lauf wird der Status erneut abgefragt. failed oder uncertain bitte zuerst mit dem Aufgabenprotokoll in Paperless vergleichen. Für die folgenden Wartungsbefehle in Home Assistant die Automatik ausschalten und den Zustand „Pausiert“ abwarten. Die zehnstellige Kennung aus status und Dokument-ID ersetzen.
- Bei bereits archiviertem Original kann die Datei anhand der Prüfsumme bestätigt werden

      docker exec BEGIS-Sync python main.py resolve abcdef1234 42

- Nur wenn sicher kein Auftrag läuft und das Dokument fehlt, den erneuten Upload freigeben

      docker exec BEGIS-Sync python main.py retry abcdef1234

Danach die Automatik wieder einschalten. Bei Bedarf die letzten Zeilen von diagnose.log prüfen.

## Home Assistant

Das Gerät BEGIS Sync erscheint nach erfolgreicher MQTT-Verbindung über Discovery. Eine optionale iPhone-Automation liegt als Benachrichtigung.yaml bei. In eine neue leere Automation im YAML-Editor kopieren, notify.mobile_app_dein_iphone ersetzen und das Label „AI ChatGPT generated“ setzen. Für eine Meldung zum Erstimport vor Apply einrichten.

## Wiederherstellung

Die Sicherung enthält die Software, eine leere Unraid-Vorlage und Tests mit synthetischen Daten. Vor der ersten Anwendung die Beispieladressen, das Schlagwort, den Korrespondenten und die Anzahl der erwarteten Dokumente anpassen. Der Portalpfad ist in portal.py fest hinterlegt. Bei einer Wiederherstellung den alten Appdata-Ordner mit sync.sqlite einbinden. Andernfalls startet ein frischer Erstimport. Zugangsdaten separat sicher verwahren und in Unraid erneut eingeben.

## Prüfungen

GitHub Actions startet test.py ohne Netzwerk. Die Tests simulieren 13 Downloads, die asynchrone Verarbeitung durch Paperless, den Wiederanlauf und eine Korrektur. Ein Live-Test erfordert ein eingerichtetes Konto und ein eigenes Archiv.

## Icon und Kontrolle des Abgleichs

Bei bestehenden Unraid-Containern unter **Edit → Advanced View → Icon URL** diese Adresse eintragen und mit Apply übernehmen. Die Vorlage enthält sie bei Neuinstallationen bereits.

```text
https://raw.githubusercontent.com/xUniverse/begis-paperless-sync/main/assets/icon.png
```

Der Dienst übermittelt ab 1.2.1 das konfigurierte Intervall in Stunden unter `begis_sync/interval`. Home Assistant erkennt es als Diagnosesensor. Die optionale Vorlage in `monitoring.yaml` überwacht den letzten erfolgreichen Abgleich unabhängig vom Container. Vor dem Einsatz die Entitätsnamen und die Benachrichtigungsaktion prüfen. Bei älteren Installationen ohne Intervallwert verwendet die Vorlage 24 Stunden. Der letzte Erfolg muss mindestens einmal vorliegen. Eine bewusste Pause unterdrückt Meldungen.
