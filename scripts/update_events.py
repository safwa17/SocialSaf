#!/usr/bin/env python3
"""Mise à jour automatique de events.json (sans dépendance externe).

Principe :
- Pour chaque source, on lit une ou plusieurs pages de liste, on récupère les liens
  vers les fiches d'événement (motif d'URL propre à la source), puis on lit chaque
  fiche et on n'en garde que les données structurées schema.org/Event (JSON-LD).
- Rien n'est deviné : pas d'heure si la fiche n'en donne pas, pas de prix si la fiche
  n'en donne pas (p = null + note), réservation « non mentionnée » par défaut.
- Les entrées écrites à la main ou par Claude (origin != "auto") ne sont jamais modifiées.
- Les événements passés depuis plus de 2 jours sont retirés.

Usage : python scripts/update_events.py [--dry-run]
"""
import datetime as dt
import html
import json
import re
import sys
import time
import unicodedata
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "events.json"
META = ROOT / "meta.json"
TZ = ZoneInfo("Europe/Paris")
UA = "Mozilla/5.0 (compatible; agenda-sorties-toulouse/1.0; usage personnel)"
HORIZON_DAYS = 56


def months(n=2):
    d = dt.date.today().replace(day=1)
    out = []
    for _ in range(n):
        out.append(d.strftime("%Y-%m"))
        d = (d + dt.timedelta(days=32)).replace(day=1)
    return out


# --- Sources -----------------------------------------------------------------
# listing : pages à lire ; link : motif des URL de fiches ; th : thèmes par défaut ;
# price / pn / r : ce que la source dit de l'accès quand la fiche ne donne pas d'offre.
SOURCES = [
    dict(
        name="UPGT",
        prefix="UPGT · ",
        listing=[f"https://universitepopulairegrandtoulouse.fr/events/mois/{m}/" for m in months()],
        link=r"https://universitepopulairegrandtoulouse\.fr/event/[a-z0-9\-]+/",
        th=["idees"],
        pn="Adhésion UPGT 25 €/an (gratuite étudiants, sans emploi, handicap), pas de tarif à l’unité",
        r="adhesion",
        exclude=r"s[ée]niors?|carte s[ée]nior|s[ée]n[ée]chal",
        desc="Une heure d’exposé suivie d’une heure d’échanges avec le public (Université populaire du Grand Toulouse).",
    ),
    dict(
        name="Université populaire de philosophie",
        prefix="",
        listing=[
            "https://www.alderan-philo.org/",
            "https://www.alderan-philo.org/cafe-philo-de-toulouse/",
            "https://www.alderan-philo.org/forum-des-sciences/",
            "https://www.alderan-philo.org/conferences-mots-de-la-philo/",
        ],
        link=r"https://www\.alderan-philo\.org/activite/[a-z0-9\-]+/",
        th=["idees"],
        pn="Tarif non relevé automatiquement : voir la fiche (souvent gratuit pour les adhérents)",
        r="nm",
        require_place=r"toulouse|visio|zoom|en ligne",
        desc="Rendez-vous de l’Université populaire de philosophie (association Aldéran).",
    ),
]

THEME_WORDS = {
    "musique": r"concert|musique|orchestre|chorale|jazz|récital|recital",
    "scene": r"théâtre|theatre|spectacle|danse|scène|lecture musicale",
    "societe": r"politi|société|societe|démocratie|laïcité|laicite|droits|guerre|histoire sociale|commune de paris|climat|écolog",
}


# --- Utilitaires ---------------------------------------------------------------
def get(url, tries=2):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "fr"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                print(f"  ! lecture impossible {url} : {e}")
            time.sleep(2)
    return None


class LDParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks, self._in = [], False

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("type", "").lower() == "application/ld+json":
            self._in, self._buf = True, []

    def handle_endtag(self, tag):
        if tag == "script" and self._in:
            self._in = False
            self.blocks.append("".join(self._buf))

    def handle_data(self, data):
        if self._in:
            self._buf.append(data)


def ld_events(page):
    p = LDParser()
    p.feed(page)
    out = []

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            t = x.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(isinstance(s, str) and s.endswith("Event") for s in types):
                out.append(x)
            for k in ("@graph", "itemListElement", "item"):
                if k in x:
                    walk(x[k])

    for b in p.blocks:
        try:
            walk(json.loads(b.strip()))
        except Exception:  # noqa: BLE001
            # certains sites mettent plusieurs objets ou des caractères de contrôle
            for m in re.finditer(r"\{.*?\}(?=\s*$|\s*\{)", b, re.S):
                try:
                    walk(json.loads(m.group(0)))
                except Exception:  # noqa: BLE001
                    pass
    return out


def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))
    return re.sub(r"\s+", " ", s).strip()


def slug(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60]


def parse_dt(v):
    """Renvoie (date 'AAAA-MM-JJ', heure 'HH:MM' ou None)."""
    if not v:
        return None, None
    v = str(v)
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}):(\d{2}))?", v)
    if not m:
        return None, None
    d, hh, mm = m.groups()
    if hh is None:
        return d, None
    try:
        x = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
        if x.tzinfo:
            x = x.astimezone(TZ)
        d, t = x.strftime("%Y-%m-%d"), x.strftime("%H:%M")
    except ValueError:
        t = f"{hh}:{mm}"
    # « 00:00 » sans heure de fin = heure inconnue sur beaucoup de sites
    return d, (None if t == "00:00" else t)


def place_of(ev):
    loc = ev.get("location")
    if isinstance(loc, list):
        loc = loc[0] if loc else None
    if isinstance(loc, str):
        return clean(loc)
    if not isinstance(loc, dict):
        return ""
    if "VirtualLocation" in str(loc.get("@type")):
        return "En ligne"
    name = clean(loc.get("name"))
    a = loc.get("address")
    if isinstance(a, dict):
        a = " ".join(clean(a.get(k)) for k in ("streetAddress", "postalCode", "addressLocality") if a.get(k))
    a = clean(a)
    parts = [name] if name else []
    if a and a.lower() not in name.lower():
        parts.append(a)
    return ", ".join(parts)


def price_of(ev):
    offers = ev.get("offers")
    if isinstance(offers, dict):
        offers = [offers]
    if not isinstance(offers, list):
        return None
    vals = []
    for o in offers:
        if not isinstance(o, dict):
            continue
        for k in ("price", "lowPrice", "highPrice"):
            v = o.get(k)
            if v in (None, ""):
                continue
            try:
                vals.append(float(str(v).replace(",", ".")))
            except ValueError:
                pass
    if not vals:
        return None
    lo, hi = min(vals), max(vals)
    return [int(lo) if lo.is_integer() else lo, int(hi) if hi.is_integer() else hi]


def themes(text, default):
    th = list(default)
    for k, rx in THEME_WORDS.items():
        if re.search(rx, text, re.I) and k not in th:
            th.append(k)
    return th


# --- Collecte ------------------------------------------------------------------
def collect(src, today):
    links = []
    for url in src["listing"]:
        page = get(url)
        if not page:
            continue
        for m in re.finditer(src["link"], page):
            if m.group(0) not in links:
                links.append(m.group(0))
    print(f"[{src['name']}] {len(links)} fiches repérées")
    out, limit = [], (today + dt.timedelta(days=HORIZON_DAYS)).isoformat()
    for url in links[:110]:
        page = get(url)
        time.sleep(0.6)
        if not page:
            continue
        evs = ld_events(page)
        if not evs:
            continue
        ev = evs[0]
        title = clean(ev.get("name"))
        d, a = parse_dt(ev.get("startDate"))
        d2, b = parse_dt(ev.get("endDate"))
        if not title or not d or d < today.isoformat() or d > limit:
            continue
        if src.get("exclude") and (re.search(src["exclude"], title, re.I) or re.search(r"carte s[ée]nior|r[ée]serv[ée]e? aux s[ée]niors", page, re.I)):
            continue
        where = place_of(ev)
        online = "Online" in str(ev.get("eventAttendanceMode")) or where == "En ligne"
        mixed = "Mixed" in str(ev.get("eventAttendanceMode"))
        if src.get("require_place") and not re.search(src["require_place"], where + " " + title, re.I):
            continue
        if "cancel" in str(ev.get("eventStatus", "")).lower():
            r = "annule"
        else:
            r = src["r"]
        p = price_of(ev)
        tc = 0
        if a and b and d2 == d and a == b:  # début = fin : horaire douteux
            b, tc = None, 1
        e = dict(
            id="auto-" + slug(url.rstrip("/").rsplit("/", 1)[-1]),
            origin="auto",
            t=src["prefix"] + title,
            v=where or "Lieu sur la fiche",
            th=themes(title, src["th"]),
            p=p,
            r=r,
            s=[[d, a, b if (d2 == d and b) else None]],
            d=src["desc"],
            u=url,
            src=re.sub(r"^https?://(www\.)?", "", url).split("/")[0],
            chk=today.isoformat(),
        )
        if p is None:
            e["pn"] = src["pn"]
        if tc:
            e["tc"] = 1
        if online:
            e["mode"], e["v"] = "online", "En ligne"
        elif mixed:
            e["mode"] = "hybride"
        out.append(e)
    print(f"[{src['name']}] {len(out)} événements retenus")
    return out


def main(dry=False):
    today = dt.datetime.now(TZ).date()
    events = json.loads(EVENTS.read_text("utf-8"))
    before = {e["id"] for e in events}
    keep_urls = {e.get("u") for e in events if e.get("origin") != "auto"}
    manual = [e for e in events if e.get("origin") != "auto"]

    def words(t):
        t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()
        return {w for w in re.findall(r"[a-z]{4,}", t) if w not in ("upgt", "cycle", "conference", "cafe", "philo", "toulouse")}

    def dup_of_manual(e):
        d0, w0 = e["s"][0][0], words(e["t"])
        for m in manual:
            if any(s[0] == d0 for s in m.get("s", [])):
                w1 = words(m["t"])
                if w0 and w1 and len(w0 & w1) / min(len(w0), len(w1)) >= 0.5:
                    return True
        return False
    by_id = {e["id"]: e for e in events}
    added = updated = 0
    for src in SOURCES:
        try:
            found = collect(src, today)
        except Exception as ex:  # noqa: BLE001
            print(f"[{src['name']}] erreur : {ex}")
            continue
        for e in found:
            if e["u"] in keep_urls or dup_of_manual(e):  # déjà saisi à la main ou par Claude
                by_id.pop(e["id"], None)
                continue
            old = by_id.get(e["id"])
            if old:
                e["added"] = old.get("added", today.isoformat())
                if {k: v for k, v in old.items() if k != "chk"} != {k: v for k, v in e.items() if k != "chk"}:
                    updated += 1
            else:
                e["added"] = today.isoformat()
                added += 1
            by_id[e["id"]] = e
    cutoff = (today - dt.timedelta(days=2)).isoformat()

    def alive(e):
        if e.get("kind") == "expo":
            return e.get("to", "9999") >= cutoff
        return any(s[0] >= cutoff for s in e.get("s", []))

    final = [e for e in by_id.values() if alive(e)]
    removed = len([i for i in before if i not in {e["id"] for e in final}])
    final.sort(key=lambda e: min([s[0] for s in e.get("s", [])] or [e.get("from", "")]))
    note = f"Script : {added} ajoutés, {updated} modifiés, {removed} retirés"
    print(note)
    if dry:
        return
    EVENTS.write_text("[\n" + ",\n".join(json.dumps(e, ensure_ascii=False) for e in final) + "\n]\n", "utf-8")
    meta = {"updated": dt.datetime.now(TZ).isoformat(timespec="minutes"), "note": note}
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
