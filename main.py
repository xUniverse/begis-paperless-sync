import os, sys, json, sqlite3, hashlib, time, signal, threading, uuid, fcntl
from collections import Counter
from pathlib import Path
from datetime import datetime, timezone
import requests
import paho.mqtt.client as mqtt
import portal
from portal import Stop

ROOT = Path("/data")
from settings import load
VERSION = os.getenv("BEGIS_VERSION","dev")
TOP = "begis_sync/"
os.umask(0o077)


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def log(message):
    line = stamp() + " " + message
    print(line, flush=True)
    file = ROOT / "diagnose.log"
    if file.exists() and file.stat().st_size > 1000000:
        file.replace(ROOT / "diagnose.alt.log")
    with file.open('a') as f:
        print(line, file=f)


def dbopen(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("CREATE TABLE IF NOT EXISTS docs (hash TEXT PRIMARY KEY, state TEXT, task TEXT, doc INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY, hash TEXT, checked REAL)")
    db.execute("CREATE TABLE IF NOT EXISTS vars (key TEXT PRIMARY KEY, value TEXT)")
    return db


def put(db, k, v):
    db.execute("REPLACE INTO vars VALUES (?,?)", (k,str(v)))


def get(db, k, default=''):
    r = db.execute("SELECT value FROM vars WHERE key=?", (k,)).fetchone()
    return r[0] if r else default


class TemporaryPaperError(Stop):
    """Retry only after a failed read. Never replay a POST."""


def connection_reason(exc):
    # Never log raw request exceptions, which can include addresses or tokens.
    if isinstance(exc, requests.exceptions.SSLError):
        return "TLS-Fehler – Zertifikat und Hostnamen prüfen"
    if isinstance(exc, requests.ConnectTimeout):
        return "Zeitüberschreitung beim Verbindungsaufbau"
    if isinstance(exc, requests.Timeout):
        return "Zeitüberschreitung beim Warten auf die Antwort"
    detail = str(exc).lower()
    if any(t in detail for t in ("name resolution", "getaddrinfo", "name or service not known")):
        return "DNS – Hostname nicht auflösbar"
    if "connection refused" in detail:
        return "Verbindung abgelehnt – Dienst und Port prüfen"
    if "unreachable" in detail or "no route to host" in detail:
        return "Netzwerkziel nicht erreichbar"
    if "reset by peer" in detail:
        return "Verbindung von der Gegenstelle zurückgesetzt"
    return "Verbindung fehlgeschlagen – Paperless und Netzwerk prüfen"


class Paper:
    def __init__(self, cfg):
        self.base = cfg['url'].rstrip('/')+'/api/'
        self.http = requests.Session()
        self.http.trust_env = False
        self.http.headers['Authorization'] = 'Token '+cfg['token']
        self.cache = {}
        self.create = cfg['create']
        self.tag = cfg.get('tag','Personal')
        self.correspondent = cfg.get('correspondent','Arbeitgeber')

    def api(self, path, **kw):
        method = 'POST' if kw else 'GET'
        transient = TemporaryPaperError if method == 'GET' else Stop
        try:
            r = self.http.request(method, self.base+path,
                                  timeout=(6,45), allow_redirects=False, **kw)
        except requests.exceptions.SSLError as exc:
            raise Stop(connection_reason(exc)) from None
        except (requests.ConnectionError, requests.Timeout) as exc:
            raise transient(connection_reason(exc)) from None
        if r.status_code in (408, 500, 502, 503, 504):
            raise transient(f"Paperless HTTP {r.status_code} – Dienst nicht verfügbar")
        if r.status_code in (401, 403):
            raise Stop(f"Paperless HTTP {r.status_code} – Token und Rechte prüfen")
        if not 200 <= r.status_code < 300:
            raise Stop("Paperless HTTP "+str(r.status_code))
        return r.json()

    def meta(self, kind, name):
        if (kind,name) in self.cache:
            return self.cache[kind,name]
        ids = []
        for n in range(1,101):
            page = self.api(f"{kind}/?page_size=100&page={n}")
            items = page if isinstance(page,list) else page["results"]
            ids.extend(i['id'] for i in items if i['name'].strip().casefold()==name.casefold())
            if isinstance(page,list) or not page.get('next'):
                break
        else:
            raise Stop("Stammdaten unvollständig")
        if not ids and self.create:
            ids = [self.api(kind+'/', json={'name':name})['id']]
        if len(ids)>1:
            raise Stop("Mehrdeutige Stammdaten")
        if not ids:
            log("Stammdaten fehlen in "+kind+" – Zuordnung ausgelassen")
        self.cache[kind,name] = ids[0] if ids else None
        return self.cache[kind,name]

    def fields(self,e):
        fields = dict(title=e.title, created=e.scanned.isoformat())
        for field,kind,name in [('correspondent','correspondents',self.correspondent),
                                ('document_type','document_types',e.kind),('tags','tags',self.tag)]:
            value = self.meta(kind,name)
            if value:
                fields[field] = value
        return fields

    def send(self,data,fields,digest):
        result = self.api("documents/post_document/",data=fields,
                          files={"document":("BEGIS-"+digest[:16]+".pdf",data,"application/pdf")})
        return str(uuid.UUID(result['task_id'] if isinstance(result,dict) else result))

    def status(self,task):
        result = self.api('tasks/?task_id='+task)
        for t in (result if isinstance(result,list) else result['results']):
            if str(t.get("task_id")) != task:
                continue
            status = t['status'].upper()
            if status == 'SUCCESS':
                # Older API responses use a scalar. Newer versions use a list
                # and/or result_data.document_id. Never guess between documents.
                result_data = t.get('result_data') or {}
                ids = t.get('related_document_ids') or []
                if not isinstance(result_data, dict) or not isinstance(ids, list):
                    return 'queued', None
                if result_data.get('duplicate_of'):
                    return 'queued', None
                candidates = [t.get('related_document'), result_data.get('document_id'), *ids]
                present = [str(x) for x in candidates if x is not None]
                if present and all(x.isascii() and x.isdigit() for x in present):
                    unique = set(map(int, present))
                    if len(unique) == 1 and min(unique) > 0:
                        return 'done', unique.pop()
                return 'queued', None
            if status in ('FAILURE','REVOKED','FAILED'):
                return 'failed',None
        return 'queued',None


def reconcile(db, paper):
    for h,task in db.execute("SELECT hash,task FROM docs WHERE state='queued'").fetchall():
        state,doc = paper.status(task)
        if state != 'queued':
            db.execute("UPDATE docs SET state=?,doc=? WHERE hash=?", (state,doc,h))
            log(f"Auftrag {h[:10]}: "+("Import bestätigt" if doc else "fehlgeschlagen – Paperless-Aufgaben prüfen"))


def submit(db,paper,e,data):
    digest = hashlib.sha256(data).hexdigest()
    if not db.execute("SELECT 1 FROM docs WHERE hash=?", (digest,)).fetchone():
        fields = paper.fields(e)
        db.execute("INSERT INTO docs VALUES (?, 'uncertain',NULL,NULL)",(digest,))
        task = paper.send(data,fields,digest)
        db.execute("UPDATE docs SET state='queued',task=? WHERE hash=?", (task,digest))
        log(f"Auftrag {digest[:10]} angenommen")
    db.execute("REPLACE INTO seen VALUES (?,?,?)",(e.key,digest,time.time()))


def due(db, entry, repeated):
    row = db.execute("SELECT checked FROM seen JOIN docs ON docs.hash=seen.hash WHERE seen.key=?",(entry.key,)).fetchone()
    return repeated or row is None or time.time()-row[0] >= 7*86400


def counts(db):
    return dict(db.execute("SELECT state,count(*) FROM docs GROUP BY state"))


class Bridge:
    def __init__(self,cfg):
        self.ready = threading.Event()
        self.trigger = threading.Event()
        self.client = c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='begis_sync_unraid')
        c.username_pw_set(cfg['mqtt_user'],cfg['mqtt_pass'])
        c.will_set(TOP+'availability','offline',1,True)
        c.on_connect = self.connect
        c.on_disconnect = lambda *_: self.ready.clear()
        c.on_message = self.command
        self.manual = False
        self.toggle = None
        self.daemon = False
        self.last = {}
        c.connect_async(cfg['broker'],int(cfg['port']),45)
        c.loop_start()

    def command(self,c,u,msg):
        if msg.retain:
            return
        if msg.topic == TOP+'set_auto' and self.daemon and msg.payload in (b'ON', b'OFF'):
            self.toggle = msg.payload.decode()
            self.trigger.set()
        if msg.topic == TOP+'run' and msg.payload == b'PRESS' and self.manual:
            self.trigger.set()

    def pub(self,key,value,retain=True):
        return self.client.publish(TOP+key,str(value),qos=1,retain=retain)

    def connect(self,c,u,flags,reason,props):
        if reason.is_failure:
            return
        c.subscribe([(TOP+'run',1),(TOP+'set_auto',1)])
        for key,label in dict(status='Status',total='Dokumente im Portal',done='Importe bestätigt',
                               interval='Abfrageintervall',pending='Offene Aufträge',error='Letzter Fehler',success='Letzte erfolgreiche Prüfung',
                               last='Letztes Dokumentdatum',run='Jetzt synchronisieren',auto='Automatik').items():
            domain = 'button' if key=='run' else 'switch' if key=='auto' else 'sensor'
            obj = dict(name=label, unique_id='begis_sync_'+key,
                       device=dict(identifiers=['begis_unraid'],name='BEGIS Sync',sw_version=VERSION))
            if key=='run':
                obj.update(command_topic=TOP+key,availability_topic=TOP+'availability')
            else:
                obj['state_topic']=TOP+key
            if key=='auto':
                obj.update(command_topic=TOP+'set_auto',availability_topic=TOP+'availability')
            if key=='interval':
                obj.update(device_class='duration',unit_of_measurement='h',entity_category='diagnostic')
            if key=='success':
                obj['device_class']='timestamp'
            c.publish(f"homeassistant/{domain}/begis_sync/{key}/config",json.dumps(obj),1,True)
        for k,v in self.last.copy().items():
            self.pub(k,v)
        self.pub('availability','online')
        self.ready.set()

    def state(self,**values):
        self.last.update(values)
        if self.ready.is_set():
            for k,v in values.items():
                self.pub(k,v)

    def close(self):
        if self.ready.is_set():
            self.pub("availability","offline").wait_for_publish(4)
        self.client.disconnect()
        self.client.loop_stop()


RETRY_MINUTES = (5, 15, 30)


def cycle(cfg,db,bus):
    before = counts(db).get("done",0)
    step = "Start"

    def stage(value):
        nonlocal step
        step = value
        log(step)
        bus.state(status=step)

    def attempt():
        stage("Paperless prüfen")
        paper = Paper(cfg)
        paper.api("documents/?page_size=1")
        paper.api("tasks/?task_id="+str(uuid.uuid4()))
        reconcile(db,paper)
        if counts(db).get("uncertain"):
            raise Stop("Unklarer Upload – status prüfen")
        with portal.session(cfg,stage) as (page, entries):
            total = len(entries)
            stage(f"{total} Einträge erkannt")
            if not get(db,'initial') and total != cfg['initial']:
                raise Stop("Erstbestand weicht von INITIAL_COUNT ab")
            put(db,'initial',1)
            bus.state(total=total,last=max(e.scanned for e in entries).isoformat())
            repeated = Counter(e.key for e in entries)
            for i,e in enumerate(entries,1):
                if not due(db,e,repeated[e.key]>1):
                    continue
                stage(f"Download {i}/{total}")
                data = portal.download(page,e)
                stage(f"Paperless {i}/{total}")
                submit(db,paper,e,data)
                del data
                time.sleep(1)
        stage("Importbestätigung")
        end = time.monotonic()+240
        while counts(db).get('queued'):
            reconcile(db,paper)
            if not counts(db).get('queued') or time.monotonic()>=end:
                break
            time.sleep(4)
        if set(counts(db))-{'done'}:
            raise Stop("Offene oder fehlgeschlagene Aufträge – status prüfen")
        put(db,'success',stamp())
        bus.state(success=get(db,'success'))

    first_failure = None
    for attempt_no in range(len(RETRY_MINUTES) + 1):
        try:
            attempt()
            error = ""
            if first_failure is not None:
                log("Paperless wieder erreichbar. Synchronisierung erfolgreich.")
            break
        except Exception as exc:
            error = step+" – "+(str(exc) if isinstance(exc,Stop) else type(exc).__name__)
            if counts(db).get("uncertain"):
                error += " · Upload unklar, Aufgaben prüfen"
            log(error)
            if step in ('Anmeldung','Dokumentenliste'):
                put(db,'blocked',1)
            if (not isinstance(exc, TemporaryPaperError) or not bus.daemon
                    or attempt_no == len(RETRY_MINUTES) or get(db,'auto','ON') == 'OFF'
                    or counts(db).get("uncertain")):
                break
            if first_failure is None:
                first_failure = time.monotonic()
            deadline = first_failure + RETRY_MINUTES[attempt_no]*60
            delay = max(0, deadline - time.monotonic())
            msg = f"Warte auf Paperless · Versuch {attempt_no+1}/3 in {int(delay+0.99)} s"
            log(msg)
            bus.state(status=msg, error=error)
            bus.manual = True
            try:
                interrupted = bus.trigger.wait(delay)
            finally:
                bus.manual = False
            if interrupted:
                # The outer loop processes pause/stop. A button advances one attempt.
                if bus.toggle is not None or getattr(bus, "stopping", False):
                    return False
                bus.trigger.clear()
                if bus.toggle is not None or getattr(bus, "stopping", False):
                    return False
    summary = counts(db)
    done = summary.get('done',0)
    pending = sum(summary.values())-done
    log(f"Bestätigt: {done}, neu: {done-before}, offen: {pending}")
    bus.state(status="Prüfen" if error else "Bereit",done=done,pending=pending,error=error or 'Kein Fehler')
    if error or done>before:
        delivery = bus.pub("event",json.dumps(dict(new=done-before,error=bool(error),pending=pending)),False)
        if bus.ready.is_set():
            delivery.wait_for_publish(5)
    return not error


def main():
    mode = sys.argv[1] if len(sys.argv)>1 else 'daemon'
    db = dbopen(ROOT/'sync.sqlite')
    if mode=='status':
        print("Zustände:",counts(db),"Letzter Erfolg:",get(db,'success','–'))
        for h,state,task in db.execute("SELECT hash,state,task FROM docs WHERE state!='done'"):
            print(h[:10],state,task or '–')
        return
    if mode=='validate':
        load()
        print("Eingaben formal gültig.")
        return
    if mode=='unlock':
        put(db,'blocked',0)
        print("Anmeldepause aufgehoben. Container neu starten.")
        return
    # Wartung ist bei pausierter Automatik im laufenden Container möglich.
    if mode in ('retry','resolve'):
        if get(db,'maintenance') != '1':
            raise Stop("Zuerst Automatik ausschalten und Pausiert abwarten")
    lock = (ROOT/'lock').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if mode not in ('retry','resolve'):
        put(db,'maintenance',0)
    if mode in ('retry','resolve'):
        prefix=sys.argv[2]
        if len(prefix)!=10 or any(ch not in 'abcdef0123456789' for ch in prefix):
            raise Stop("Ungültige Kennung")
        rows=db.execute("SELECT hash FROM docs WHERE hash LIKE ? AND state IN ('uncertain','failed')",(prefix+'%',)).fetchall()
        if len(rows)!=1:
            raise Stop("Kein eindeutiger fehlgeschlagener Auftrag")
        if mode=='resolve':
            doc=int(sys.argv[3])
            paper=Paper(load())
            r=paper.http.get(paper.base+f"documents/{doc}/download/?original=true",timeout=60,allow_redirects=False)
            if r.status_code != 200 or hashlib.sha256(r.content).hexdigest()!=rows[0][0]:
                raise Stop("Original nicht bytegleich oder Zugriff fehlt")
            db.execute("UPDATE docs SET state='done',doc=? WHERE hash=?",(doc,rows[0][0]))
            print("Vorhandenes Original verifiziert.")
            return
        db.execute("DELETE FROM docs WHERE hash=?",rows[0])
        print("Für nächsten Lauf freigegeben.")
        return
    cfg=load()
    for key in ('BEGIS_USERNAME','BEGIS_PASSWORD','PAPERLESS_TOKEN','MQTT_USERNAME','MQTT_PASSWORD'):
        os.environ.pop(key,None)
    seconds=int(cfg['hours'])*3600
    if seconds<3600:
        raise Stop("Intervall zu kurz")
    daemon=mode=='daemon'
    log(f"BEGIS Sync {VERSION} · Intervall {cfg['hours']} h · MQTT-Verbindung wird aufgebaut")
    bus=Bridge(cfg)
    try:
        if not bus.ready.wait(18):
            if daemon:
                log("Warte auf MQTT")
                bus.ready.wait()
            else:
                raise Stop("MQTT nicht verbunden – Adresse und Zugang prüfen")
        if not daemon:
            put(db,'blocked',0)
        if get(db,'success'):
            bus.state(success=get(db,'success'))
        bus.state(interval=cfg["hours"])
        bus.daemon=daemon
        bus.state(auto=get(db,'auto','ON') if daemon else "OFF")
        stop=threading.Event()
        def shutdown(*_):
            bus.stopping=True
            stop.set()
            bus.trigger.set()
        signal.signal(signal.SIGTERM,shutdown)
        first=True
        while not stop.is_set():
            if get(db,'blocked')=='1':
                log("Anmeldung pausiert. Eingaben prüfen, dann unlock und neu starten.")
                bus.state(status="Anmeldung pausiert",auto="OFF")
                if not daemon:
                    raise Stop("Anmeldung pausiert")
                stop.wait()
                break
            if bus.toggle is not None:
                bus.trigger.clear()
                put(db,'auto',bus.toggle)
                bus.toggle=None
                bus.state(auto=get(db,'auto'))
                first=True
            if daemon and get(db,'auto','ON')=='OFF' and first:
                put(db,'maintenance',1)
                fcntl.flock(lock,fcntl.LOCK_UN)
                bus.state(status='Pausiert')
                bus.manual=True
                bus.trigger.wait()
                fcntl.flock(lock,fcntl.LOCK_EX)
                put(db,'maintenance',0)
                bus.trigger.clear()
                first=False
                continue
            bus.manual=False
            ok=cycle(cfg,db,bus)
            if not daemon:
                sys.exit(0 if ok else 1)
            if stop.is_set() or get(db,'blocked')=='1' or bus.toggle is not None:
                continue
            first=True
            if get(db,'auto','ON')=='OFF':
                continue
            bus.manual=True
            bus.trigger.wait(seconds)
            bus.trigger.clear()
    finally:
        bus.close()


if __name__=='__main__':
    try:
        main()
    except Exception as ex:
        print(str(ex) if isinstance(ex,Stop) else type(ex).__name__)
        sys.exit(2)
