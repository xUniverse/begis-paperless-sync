"""Simulierter vollständiger Erstimport mit 13 künstlichen Dokumenten."""
import io, tempfile, uuid, os
from pathlib import Path
from unittest.mock import patch, Mock
from pypdf import PdfWriter
import main as m
import portal as p

def pdf(n, ident):
    w=PdfWriter()
    for _ in range(n):
        w.add_blank_page(width=200+ident,height=200)
    buf=io.BytesIO()
    w.write(buf)
    return buf.getvalue()

form = """<input type=text><input type=password>
<button id=LoginButton onclick="location.href='liste'">Login</button>"""
html='<button>Meine Dokumente (13)</button>'
files={}
for i, month in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec Feb'.split(),1):
    kind='Gehaltsabrechnung' if i<=12 else 'Lohnsteuerbescheinigung'
    pages=3 if i==2 else 2 if i==12 else 1
    html+=f"""<div role="button"><span>{kind} - Seiten:{pages}</span>
    <span>17 {month} 2026</span> <span>1 {month} 2026</span>
    <button aria-label="Download" onclick="location.href='{i}.pdf'">↓</button></div>"""
    files[p.BASE+str(i)+'.pdf']=pdf(pages,i)

def mock(route):
    url=route.request.url
    if url in (p.BASE,p.BASE+'liste'):
        route.fulfill(content_type="text/html",body=form if url==p.BASE else html)
    elif url in files:
        route.fulfill(content_type="application/pdf",body=files[url],
                      headers={"Content-Disposition":"attachment; filename=Dokument.pdf"})
    else:
        route.abort()

tasks={}
def fake_api(self,path,**kw):
    if path=='documents/post_document/':
        assert kw['data']['created'].endswith('-17')
        assert kw['data']['tags']==123
        task=str(uuid.uuid4())
        tasks[task]=kw['files']['document'][1]
        return task
    if path.startswith('tasks/'):
        task=path.split('=')[-1]
        return {'results':[dict(task_id=task,status='SUCCESS',related_document='45')]} if task in tasks else []
    if kw:
        return {'id':123}
    return {'results':[]}

cfg=dict(user="fake",password="fake",token="fake",url="http://localhost",create=True)
with tempfile.TemporaryDirectory() as td, patch.object(m.Paper,'api',fake_api):
    m.ROOT=Path(td)
    db=m.dbopen(m.ROOT/'test.sqlite')
    paper=m.Paper(cfg)
    with p.sync_playwright() as pw:
        browser=pw.chromium.launch()
        ctx=browser.new_context(accept_downloads=True)
        ctx.route("**/*",mock)
        page=ctx.new_page()
        p.login(page,'test','test')
        entries=p.inventory(page)
        assert len(entries)==13 and entries[11].title=='Gehaltsabrechnung 12/2026'
        assert paper.fields(entries[11])["created"] == "2026-12-17"
        for month, entry in enumerate(entries[:12], 1):
            assert paper.fields(entry)["title"] == f"Gehaltsabrechnung {month:02d}/2026"
            assert entry.kind == "Gehaltsabrechnung"
        assert entries[12].title == "Lohnsteuerbescheinigung vom 01.02.2026"
        late = p.Entry("Gehaltsabrechnung", 2, p.date(2027,1,17), p.date(2026,12,1), None)
        assert paper.fields(late)["created"] == "2027-01-17"
        assert paper.fields(late)["title"] == "Gehaltsabrechnung 12/2026"
        for i,e in enumerate(entries):
            data=p.download(page,e)
            m.submit(db,paper,e,data)
            if i==3:
                db.close()
                db=m.dbopen(m.ROOT/'test.sqlite')
                m.submit(db,paper,e,data)
        assert len(tasks)==13 and m.counts(db)=={'queued':13}
        m.reconcile(db,paper)
        assert m.counts(db)=={'done':13}
        assert not any(m.due(db,e,False) for e in entries)
        m.submit(db,paper,entries[0],pdf(1,111))
        assert len(tasks)==14
        browser.close()
    with patch.object(paper,'send',side_effect=TimeoutError):
        try:
            m.submit(db,paper,entries[0],pdf(1,200))
        except TimeoutError:
            pass
    m.submit(db,paper,entries[0],pdf(1,200))
    assert len(tasks)==14 and m.counts(db)['uncertain']==1
    for b in [b'Login',pdf(1,1)[:-10],pdf(2,2)]:
        try: p.check_pdf(b,1)
        except p.Stop: continue
        raise AssertionError('Ungültige Datei akzeptiert')
    assert p.asdate("01. Dez. 2026")==p.asdate("01.12.2026")
print("Offline-Test bestanden: 13 Testdateien, Wiederaufnahme, Korrektur, unklarer Upload und PDF-Prüfung.")

from settings import load
env = dict(BEGIS_USERNAME='fake', BEGIS_PASSWORD=' test$ & ', PAPERLESS_URL='http://localhost:8000/',
           PAPERLESS_TOKEN='dummy', MQTT_HOST='localhost', MQTT_PORT='1883',
           MQTT_USERNAME='fake', MQTT_PASSWORD='a!b', INTERVAL_HOURS='12', CREATE_METADATA='true')
assert load({k:v for k,v in env.items() if k != 'INTERVAL_HOURS'})['hours'] == 24
assert load(dict(env, INTERVAL_HOURS='6'))['hours'] == 6
config=load(env)
assert config['hours']==12 and config['password']==' test$ & ' and config['create']
assert config['url']=='http://localhost:8000' and config['port']==1883
for key, value in [('INTERVAL_HOURS','0'),('MQTT_PORT','99999'),('PAPERLESS_TOKEN',''),
                   ('PAPERLESS_URL','test'),('BEGIS_PASSWORD',''),('INITIAL_COUNT','-1')]:
    try: load(dict(env,**{key:value}))
    except p.Stop: continue
    raise AssertionError(key)
print("Eingabetests bestanden.")

# Paperless task formats and safe reconciliation of a previous batch.
for fields,expected in [
    (dict(related_document="45"),("done",45)),
    (dict(related_document_ids=[45]),("done",45)),
    (dict(result_data={"document_id":45}),("done",45)),
    (dict(result_data={"document_id":45},related_document_ids=[45]),("done",45)),
    (dict(related_document_ids=[4,5]),("queued",None)),
    (dict(related_document=45,result_data={"document_id":46}),("queued",None)),
    (dict(related_document_ids=[45],result_data={"duplicate_of":45}),("queued",None)),
    (dict(status="failure",related_document_ids=[45]),("failed",None)),
    (dict(status="pending"),("queued",None)),
    (dict(task_id="other",related_document=45),("queued",None)),
    ({},("queued",None))]:
    row={"task_id":"task","status":"success",**fields}
    for answer in [[row],{"results":[row]}]:
        with patch.object(paper,"api",return_value=answer):
            assert paper.status("task")==expected
db=m.dbopen(":memory:")
for i in range(1,14):
    db.execute("INSERT INTO docs VALUES (?, 'queued', ?, NULL)",(str(i),str(i)))
def only_get(path):
    assert path.startswith("tasks/?task_id=")
    ident=path.split("=")[1]
    return [{"task_id":ident,"status":"success","related_document_ids":[int(ident)]}]
with patch.object(paper,'api',side_effect=only_get) as calls, patch.object(m,'log'):
    m.reconcile(db,paper)
    m.reconcile(db,paper)
    assert calls.call_count==13 and m.counts(db)=={"done":13}
print("Auftragsprüfung bestanden. 13 Zuordnungen ohne Upload.")

# Simulate a Paperless outage. No real waits, requests, portal access or notifications.
from contextlib import nullcontext
from threading import Event

class TestBus:
    def __init__(self):
        self.daemon, self.manual, self.toggle = True, False, None
        self.trigger, self.ready, self.pub = Mock(), Event(), Mock()
        self.last = {}
    def state(self, **kw):
        self.last.update(kw)

def outage(recover, pause=False):
    bus = TestBus()
    db = m.dbopen(':memory:')
    clock = [0]
    waits = []
    def wait(seconds):
        waits.append(seconds)
        clock[0] += seconds
        if pause:
            bus.toggle = 'OFF'
        return pause
    bus.trigger.wait.side_effect = wait
    e = entries[0]
    m.put(db,'initial',1)
    with patch.object(m,'log'), patch.object(m.time,'monotonic',side_effect=lambda:clock[0]), \
         patch.object(m.Paper,'api',side_effect=[m.TemporaryPaperError("offline")]*recover+[{},{}]), \
         patch.object(m.portal,'session',return_value=nullcontext((None,[e]))) as login, \
         patch.object(m,'due',return_value=False):
        result=m.cycle(cfg,db,bus)
    return result,bus,waits,login.call_count

ok,b,w,n=outage(3)
assert ok and w==[300,600,900] and n==1 and not b.pub.called
assert b.last['status']=='Bereit' and b.last['error']=='Kein Fehler'
ok,b,w,n=outage(4)
assert not ok and w==[300,600,900] and n==0 and b.pub.call_count==1
ok,b,w,n=outage(2,True)
assert not ok and w==[300] and n==0 and not b.pub.called
for code,post,temporary in [(503,False,True),(403,False,False),(503,True,False),
                             ('timeout',False,True),('timeout',True,False),('tls',False,False)]:
    client=m.Paper(cfg)
    request=Mock(return_value=Mock(status_code=code))
    client.http.request=request
    if code=='timeout': request.side_effect=m.requests.Timeout('secret')
    if code=='tls': request.side_effect=m.requests.exceptions.SSLError('secret')
    try:
        client.api("test", **({'data':{}} if post else {}))
    except m.Stop as ex:
        assert isinstance(ex,m.TemporaryPaperError)==temporary and "secret" not in str(ex)
    else:
        raise AssertionError('Expected request error')
    assert request.call_count==1
print("Wiederanlauf, Pause, Fehlerrücksetzung und Upload-Schutz bestanden.")
