#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
image=begis-sync:1.1.1
tar -cf - Dockerfile main.py settings.py portal.py test.py | docker build -t "$image" -
docker run --rm --init --network none --read-only --cap-drop=ALL --security-opt=no-new-privileges --shm-size=256m --tmpfs /tmp:rw,nosuid,nodev,size=512m,mode=1777 --entrypoint python "$image" test.py
echo "Nur das lokale Image wurde gebaut. In Unraid bei BEGIS-Sync → Edit → Repository begis-sync:1.1.1 eintragen. Appdata beibehalten, Apply wählen."
