"""Portaladapter. Keine Ablage von Kennwörtern oder Sitzungen."""
import getpass
import io
import logging
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

BASE = "https://cloud.begis.de/KlinikenHeidenheim/Portal/"
LIMIT = 32 * 1024 * 1024
logging.disable(logging.CRITICAL)


class Stop(Exception):
    pass


def trusted(url):
    u = urlsplit(url)
    return u.scheme == "https" and u.netloc.lower() in ("cloud.begis.de", "cloud.begis.de:443")


def check_pdf(data, expected):
    if not (0 < len(data) <= LIMIT and data.startswith(b"%PDF-")
            and data.rstrip().endswith(b"%%EOF")):
        raise Stop("Datei unvollständig, zu groß oder kein PDF. Nichts gespeichert.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise Stop("PDF verschlüsselt. Prüfung abgebrochen.")
        pages = len(reader.pages)
    except Stop:
        raise
    except Exception:
        raise Stop("PDF-Struktur ungültig. Nichts gespeichert.") from None
    if pages != expected:
        raise Stop("Seitenzahl weicht von der Anzeige ab.")
    return pages


def login(page, user, password):
    page.goto(BASE, wait_until="domcontentloaded", timeout=45000)
    pw = page.locator('input[type=password]:visible')
    pw.wait_for(timeout=20000)
    if not trusted(page.url):
        raise Stop("Unerwartete Anmeldedomain. Abbruch.")
    field = page.locator('input:is([type=text],[type=email],:not([type])):visible')
    if field.count() != 1 or pw.count() != 1:
        raise Stop("Anmeldefelder nicht eindeutig.")
    field.fill(user)
    pw.fill(password)
    btn = page.locator("#LoginButton:visible")
    if not btn.count():
        btn = page.get_by_role("button", name=re.compile(r"^(Login|Anmelden)$", re.I))
    if not trusted(page.url):
        raise Stop("Unerwartete Anmeldedomain.")
    btn.click(timeout=10000)


from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
ALIASES = {v: i for i, group in enumerate([
    "jan january januar", "feb february februar", "mar march mär märz mrz maerz",
    "apr april", "may mai", "jun june juni", "jul july juli", "aug august",
    "sep sept september", "oct oktober okt october",
    "nov november", "dec dez december dezember"], 1) for v in group.split()}


def asdate(value):
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return date.fromisoformat(value)
    d, m, y = re.split(r'[. /]+', value.strip())
    return date(int(y), int(m) if m.isdigit() else ALIASES[m.lower()], int(d))


@dataclass
class Entry:
    kind: str
    pages: int
    scanned: date
    created: date
    button: object

    @property
    def key(self):
        return f"{self.kind}|{self.created}|{self.scanned}|{self.pages}"

    @property
    def title(self):
        d = self.created
        if self.kind.lower() == 'gehaltsabrechnung':
            return f"{self.kind} {MONTHS[d.month-1]} {d.year}"
        return f"{self.kind} vom {d:%d.%m.%Y}"


def inventory(page):
    folder = page.get_by_role("button", name=re.compile(r"Meine Dokumente\s*\(\d+\)")).first
    folder.wait_for(timeout=35000)
    buttons = page.get_by_role("button", name="Download", exact=True)
    for _ in range(50):
        match = re.search(r"\((\d+)\)", folder.inner_text())
        if match and int(match[1]) and int(match[1]) == buttons.count():
            break
        page.wait_for_timeout(250)
    else:
        raise Stop("Liste unvollständig oder leer")
    result = []
    for btn in buttons.all():
        row = btn.locator('xpath=ancestor::*[@role="button" or @role="row" or self::tr or self::button][1]')
        if not row.count():
            row = btn.locator('xpath=ancestor::*[contains(., "Seiten:") or contains(., "Seite:")][1]')
        if row.get_by_role("button", name="Download", exact=True).count() != 1:
            raise Stop("Downloadzeile nicht eindeutig")
        text = ' '.join(row.inner_text(timeout=3000).split())
        snapshot = row.aria_snapshot(timeout=3000).splitlines()
        if snapshot and snapshot[0].startswith('- button "') and "Seiten:" in snapshot[0]:
            text = snapshot[0].split('"',2)[1]
        text = re.sub(r'[\ue000-\uf8ff]', '', text).strip()
        pattern = r'(.+?)\s*[-–]\s*Seiten?\s*:\s*(\d+)\s*(.*)'
        item = re.match(pattern, text, re.I)
        if not item:
            raise Stop("Zeilenformat unbekannt")
        dates = re.findall(r'\d{4}-\d\d-\d\d|\d{1,2}[. /]+(?:\d{1,2}|[a-zA-ZäÄ]+)[. /]+\d{4}',item[3])
        if len(dates) != 2:
            raise Stop("Datumsformat unbekannt")
        result.append(Entry(item[1].strip(), int(item[2]), asdate(dates[0]), asdate(dates[1]), btn))
    return result


@contextmanager
def session(cfg, stage):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            ctx = browser.new_context(accept_downloads=True, locale="de-DE",
                                      timezone_id="Europe/Berlin", service_workers="block")
            ctx.route("**/*", lambda route: route.continue_() if trusted(route.request.url)
                      else route.abort())
            page = ctx.new_page()
            stage("Anmeldung")
            login(page, cfg["user"], cfg["password"])
            stage("Dokumentenliste")
            yield page, inventory(page)
        finally:
            browser.close()


def download(page, entry):
    with page.expect_download(timeout=40000) as event:
        entry.button.click(timeout=12000)
    dl = event.value
    try:
        if not trusted(dl.url.removeprefix("blob:")):
            raise Stop("Unerwartete Downloadquelle")
        path = dl.path()
        if not path or path.stat().st_size > LIMIT:
            raise Stop("Datei fehlt oder ist zu groß")
        data = path.read_bytes()
        check_pdf(data, entry.pages)
        return data
    finally:
        dl.delete()
