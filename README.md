# BEGIS Sync 1.1.1 für Unraid DockerMan

Die Vorlage ist für den Docker-Tab von Unraid gedacht. Zum Erstellen des lokalen Images ist einmal das Unraid-Terminal nötig. Zugangsdaten gibst du ausschließlich über die Unraid-Oberfläche ein. Es wird kein zusätzlicher Webserver gestartet.

## Update von 1.1.0

1. Den Quellordner als /mnt/user/appdata/BEGIS-Sync-1.1.1 ablegen. Der alte Datenordner bleibt an seinem Ort.
2. Im Unraid-Terminal ausführen

       cd /mnt/user/appdata/BEGIS-Sync-1.1.1
       bash update.sh

3. Nach bestandenem Test unter Docker → BEGIS-Sync → Edit nur **Repository** auf `begis-sync:1.1.1` ändern. Dieselben Einstellungen und denselben Appdata-Pfad beibehalten. Apply startet den Dienst neu. Keine zweite Instanz anlegen. Die Vorlageninstallation ist nur für neue Installationen gedacht.
4. Über Logs und `docker exec BEGIS-Sync python main.py status` prüfen. Offene Vorgänge werden beim nächsten Lauf zuerst mit Paperless abgeglichen. Der Abgleich selbst liest nur die Aufträge und aktualisiert die lokale Datenbank. Danach folgt die reguläre Prüfung auf neue Dateien. Bei fehlender oder uneindeutiger Antwort bleibt der Auftrag offen. Keinen Neuimport erzwingen.
5. Für die Rückkehr zur vorherigen Version den Repository-Wert auf `begis-sync:1.1.0` zurückstellen. Das Datenbankschema bleibt unverändert.

## Installation

1. ZIP entpacken und den kompletten Ordner BEGIS-Sync-1.1.1 nach /mnt/user/appdata/ kopieren. Der Ordner der Vorversion bleibt bestehen.
2. Falls der Dienst begis-sync 1.0 bereits existiert, zuerst den Abschnitt „Umstieg“ beachten. Einen noch laufenden Erstimport ganz beenden lassen.
3. Im Unraid-Webterminal als root ausführen

       cd /mnt/user/appdata/BEGIS-Sync-1.1.1
       bash install.sh

4. Nach dem Offline-Test die Seite Docker neu laden. Unter **Add Container → Template** im Abschnitt der Benutzervorlagen **BEGIS-Sync** wählen. Eventuell steht „my-“ vor dem Namen. Das Feld Repository bleibt auf begis-sync:1.1.1.
5. Die Eingaben prüfen, die fünf leeren Felder ausfüllen und die Beispieladressen ersetzen und **Apply** wählen. Damit startet der erste Import sofort. Auf der Docker-Seite für BEGIS-Sync **Autostart** einschalten. Durch Klick auf das Container-Symbol gelangst du zu **Edit** und **Logs**. Das Feld „Version“ kann bei lokalen Images „not available“ anzeigen. Es gibt keine öffentliche Registry, keine automatischen Image-Updates und kein eigenes WebUI.
6. Docker → BEGIS-Sync → Logs öffnen. Oder im Terminal

       docker logs --tail 40 BEGIS-Sync
       docker exec BEGIS-Sync python main.py status

Bei 13 erfolgreichen neuen Importen steht dort „Bestätigt: 13, neu: 13, offen: 0“. Prüfe Zuordnung und Zugriffsrechte in Paperless. Ein grüner Containerstatus allein bestätigt noch keinen Import.

## Eingabefelder

| Feld | Einstellung |
|---|---|
| BEGIS Benutzername und Passwort | Persönlicher Zugang zum BEGIS-Portal |
| Abfrageintervall | Ganze Stunden, Standard 6, zulässig 1 bis 8760 |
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

## Umstieg von 1.0

Existiert nur der Testlauf 0.1, gibt es nichts zu übernehmen. Bei Version 1.0 prüft der Installer auf /mnt/user/appdata/BEGIS-Sync-1.0.0/data/sync.sqlite und verwendet diesen Ordner weiter. Nicht löschen oder verschieben. Vorher im gestoppten Zustand sichern. Die Zugangsdaten der alten local.json werden bewusst nicht in die Vorlage kopiert.

Bei vorhandenem Container namens begis-sync erst dessen Image prüfen und nur für den alten Dienst die folgenden Schritte ausführen

    docker inspect --format '{{.Config.Image}}' begis-sync

Falls begis-sync:1.0.0 angezeigt wird, den alten Dienst nach Abschluss aller Importe stilllegen und als Rückfallmöglichkeit umbenennen

    docker update --restart=no begis-sync
    docker stop -t 60 begis-sync
    docker rename begis-sync begis-sync-v100

Einen gegebenenfalls gesetzten Unraid-Autostart des Altcontainers deaktivieren. Danach installieren. Bei zwei vorhandenen Datenbanken oder abweichenden Pfaden zuerst die richtige Historie ermitteln. Die Installation überschreibt keine ausgefüllte Vorlage.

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

Der Installer baut das Image lokal und startet test.py ohne Netzwerk. Die Tests simulieren 13 Downloads, die asynchrone Verarbeitung durch Paperless, den Wiederanlauf und eine Korrektur. Ein Live-Test erfordert ein eingerichtetes Konto und ein eigenes Archiv.
