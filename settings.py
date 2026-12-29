"""Eingaben der Unraid-DockerMan-Vorlage."""
import os
from urllib.parse import urlsplit
from portal import Stop

def load(env=None):
    e=os.environ if env is None else env
    def text(key, default='', raw=False):
        value=e.get(key,default)
        if not value.strip():
            raise Stop("Eingabe fehlt: "+key)
        if any(c in value for c in '\r\n\x00'):
            raise Stop("Ungültige Eingabe: "+key)
        return value if raw else value.strip()

    def number(key,default,lo,hi):
        val=text(key,str(default))
        if not val.isascii() or not val.isdecimal() or len(val)>7 or not lo<=int(val)<=hi:
            raise Stop(f"{key} muss zwischen {lo} und {hi} liegen")
        return int(val)

    def toggle(key, default):
        val=text(key,default).lower()
        if val not in ('true','false'):
            raise Stop(key+" muss true oder false sein")
        return val=='true'

    url=text('PAPERLESS_URL').rstrip('/')
    try:
        parts=urlsplit(url)
        valid=(parts.scheme in ('http','https') and parts.hostname and not parts.username
               and '@' not in parts.netloc and not parts.query and not parts.fragment
               and not any(c.isspace() for c in url) and parts.port!=0
               and not parts.path.endswith('/api'))
    except ValueError:
        valid=False
    if not valid:
        raise Stop("PAPERLESS_URL prüfen, mit http(s) und ohne /api")
    host=text("MQTT_HOST")
    if any(c in host for c in ' /:@'):
        raise Stop("MQTT_HOST benötigt IP oder Hostname ohne Schema und Port")
    return dict(user=text('BEGIS_USERNAME'), password=text('BEGIS_PASSWORD',raw=True),
        url=url,token=text('PAPERLESS_TOKEN'),broker=host,port=number('MQTT_PORT',1883,1,65535),
        mqtt_user=text('MQTT_USERNAME'),mqtt_pass=text('MQTT_PASSWORD',raw=True),
        hours=number('INTERVAL_HOURS',24,1,8760), initial=number('INITIAL_COUNT',13,1,10000),
        create=toggle('CREATE_METADATA','false'),tag=text('PAPERLESS_TAG','Personal'),
        correspondent=text('PAPERLESS_CORRESPONDENT','Arbeitgeber'))
