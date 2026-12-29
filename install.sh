#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
image=begis-sync:1.1.0
templates=/boot/config/plugins/dockerMan/templates-user
dest="$templates/my-BEGIS-Sync.xml"
data=/mnt/user/appdata/begis-sync/data
old=/mnt/user/appdata/BEGIS-Sync-1.0.0/data
[[ $EUID == 0 && -d /boot/config/plugins && -d /mnt/user/appdata ]] || { echo "Bitte als root im Unraid-Terminal ausführen."; exit 1; }
docker info >/dev/null
if docker inspect --type container begis-sync >/dev/null 2>&1; then
  echo "Ein Container der Vorversion existiert. Bitte Hinweise zum Umstieg in README.md beachten."; exit 1
fi
if docker inspect --type container BEGIS-Sync >/dev/null 2>&1 || [[ -e "$dest" ]]; then
  echo "Vorlage oder Container vorhanden. Keine Einstellungen überschrieben. Öffne Docker → Edit oder Add Container."; exit 1
fi
if [[ -f "$old/sync.sqlite" ]]; then
  if [[ -e "$data/sync.sqlite" ]]; then echo "Zwei Datenbanken gefunden. Bitte den aktiven Pfad prüfen."; exit 1; fi
  data="$old"
fi
[[ ! -L "$data" ]] || exit 1
if [[ ! -e "$data" ]]; then
  mkdir -p "$data"
  chmod 700 "$data"
  chown 10001:10001 "$data"
fi
[[ $(stat -c '%u:%a' "$data") == 10001:700 ]] || { echo "Datenordner benötigt UID 10001 und Modus 700. Keine Rechte geändert."; exit 1; }
tar -cf - Dockerfile main.py settings.py portal.py test.py | docker build -t "$image" -
docker run --rm --init --network none --read-only --cap-drop=ALL --security-opt=no-new-privileges --shm-size=256m --tmpfs /tmp:rw,nosuid,nodev,size=512m,mode=1777 --entrypoint python "$image" test.py
mkdir -p "$templates"
set -C
sed "s|/mnt/user/appdata/begis-sync/data|$data|g" my-BEGIS-Sync.xml > "$dest"
echo "Vorlage installiert. Importverlauf: $data"
echo "Jetzt Docker → Add Container → Template → BEGIS-Sync wählen, ausfüllen und Apply anklicken."
