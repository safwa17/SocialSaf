#!/usr/bin/env python3
"""Prépare le brouillon de la newsletter de la semaine à partir de events.json.

Le mail est éditorial et court, comme les newsletters de sorties : un coup de cœur
mis en avant, une petite sélection variée (6 sorties), puis un renvoi vers l'agenda
complet. La sélection est faite automatiquement (gratuit, varié, en soirée ou le
week-end en priorité) et se retouche dans Buttondown avant l'envoi. Il est ensuite déposé dans Buttondown avec le statut
« draft » : il n'est PAS envoyé. Il reste à le relire et à cliquer sur « Envoyer ».
Si un brouillon de la même semaine existe déjà, il est mis à jour au lieu d'être dupliqué.

Usage :
  python scripts/newsletter_draft.py                  # crée ou met à jour le brouillon
  python scripts/newsletter_draft.py --dry-run        # affiche le sujet et le nombre de sorties
  python scripts/newsletter_draft.py --html out.html  # écrit le mail dans un fichier pour le voir

Sans dépendance externe.
"""
import datetime as dt
import html
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

SITE = "https://safwa17.github.io/la-curieuse/"
ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Paris")
API = "https://api.buttondown.com/v1/emails"

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
MOIS_COURT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
              "sept.", "oct.", "nov.", "déc."]

# Couleurs du site (contraste AA vérifié pour les textes)
INK, MUT, LINE, ACC = "#24212B", "#5D5966", "#E8E1D8", "#CC2A63"
SERIF = "'Young Serif',Georgia,'Times New Roman',serif"
SANS = "'Instrument Sans',-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
E = html.escape


def eur(x):
    return f"{x:g}\u00a0€".replace(".", ",")


def prix(e):
    p = e.get("p")
    if p:
        if p[1] == 0:
            return "Gratuit"
        return eur(p[0]) if p[0] == p[1] else f"{eur(p[0])} – {eur(p[1])}"
    pn = (e.get("pn") or "").lower()
    if "adhésion" in pn or "adhesion" in pn:
        return "Sur adhésion"
    if "consommation" in pn:
        return "Une conso"
    return "Prix non communiqué"


def heure(h):
    if not h:
        return "Horaire à voir"
    hh, mm = h.split(":")
    return f"{int(hh)}h{mm if mm != '00' else ''}"


def semaine(today):
    """Du lundi qui vient (ou d'aujourd'hui si on est lundi) au dimanche suivant."""
    start = today + dt.timedelta(days=(7 - today.weekday()) % 7)
    return start, start + dt.timedelta(days=6)


def lien(e, key):
    return f"{SITE}#sortie={urllib.parse.quote(e['id'] + '@' + key, safe='@')}"


JOURS_COURT = ["Lun.", "Mar.", "Mer.", "Jeu.", "Ven.", "Sam.", "Dim."]


def quand(d, h):
    day = dt.date.fromisoformat(d)
    return f"{JOURS_COURT[day.weekday()]} {day.day} {MOIS_COURT[day.month - 1]} · {heure(h)}"


def lieu_de(e):
    return "En ligne" if e.get("mode") == "online" else e.get("v", "").split(",")[0]


def score(e, d, h):
    """Plus c'est haut, plus la sortie a de chances d'être mise en avant."""
    pr = prix(e)
    sc = 0
    sc += 3 if pr == "Gratuit" else 2 if e.get("p") else 0       # prix connu et doux
    sc += 1 if e.get("d") else 0                                   # on a de quoi en parler
    sc -= 3 if e.get("r") == "complet" else 0
    sc -= 1 if (h or "99:99") < "17:00" and dt.date.fromisoformat(d).weekday() < 5 else 0  # en journée de semaine
    sc += 1 if dt.date.fromisoformat(d).weekday() >= 4 else 0      # vendredi et week-end
    return sc


def selection(occ, k=6):
    """Choisit k sorties variées : un seul passage par événement, thèmes et jours mélangés."""
    vus, jours, themes, out = set(), {}, {}, []
    for o in sorted(occ, key=lambda o: -score(*o)):
        e, d, _ = o
        th = (e.get("th") or ["idees"])[0]
        if e["id"] in vus or jours.get(d, 0) >= 2 or themes.get(th, 0) >= 3:
            continue
        vus.add(e["id"]); jours[d] = jours.get(d, 0) + 1; themes[th] = themes.get(th, 0) + 1
        out.append(o)
        if len(out) == k:
            break
    return sorted(out, key=lambda o: (o[1], o[2] or "99:99"))


def build(events, today):
    start, end = semaine(today)
    s0, s1 = start.isoformat(), end.isoformat()
    occ = []
    for e in events:
        if e.get("kind") == "expo" or e.get("r") == "annule":
            continue
        for se in e.get("s") or []:
            if s0 <= se[0] <= s1:
                occ.append((e, se[0], se[1]))
    if start.month == end.month:
        periode = f"{start.day}–{end.day} {MOIS_COURT[start.month - 1]}"
    else:
        periode = f"{start.day} {MOIS_COURT[start.month - 1]} – {end.day} {MOIS_COURT[end.month - 1]}"
    n = len(occ)
    subject = f"Tes sorties de la semaine · {periode}"
    if not occ:
        return subject, "", 0

    top = max(occ, key=lambda o: (score(*o), bool(o[0].get("d"))))
    autres = selection([o for o in occ if o[0]["id"] != top[0]["id"]])
    reste = n - 1 - len(autres)

    def lien_o(o):
        return lien(o[0], o[1])

    e, d, h = top
    desc = (e.get("d") or "").split(". ")[0].rstrip(".")
    coup = f'''
<p style="margin:28px 0 6px;font:700 13px/1.4 {SANS};color:{ACC};letter-spacing:.06em;text-transform:uppercase">Le coup de cœur</p>
<p style="margin:0 0 6px;font:700 22px/1.3 {SANS};color:{INK}"><a href="{lien_o(top)}" style="color:{INK};text-decoration:none">{E(e["t"])}</a></p>
<p style="margin:0 0 10px;font:400 16px/1.5 {SANS};color:{MUT}">{E(quand(d, h))} · {E(lieu_de(e))} · {E(prix(e))}</p>
{f'<p style="margin:0 0 16px;font:400 17px/1.6 {SANS};color:{INK}">{E(desc)}.</p>' if desc else ''}
<p style="margin:0 0 8px"><a href="{lien_o(top)}" style="display:inline-block;background:{ACC};color:#fff;font:700 15px/1 {SANS};text-decoration:none;padding:12px 20px;border-radius:999px">Je regarde</a></p>'''

    items = []
    for o in autres:
        e, d, h = o
        items.append(f'''
<p style="margin:0 0 20px">
 <a href="{lien_o(o)}" style="font:700 18px/1.35 {SANS};color:{INK};text-decoration:none">{E(e["t"])}</a><br>
 <span style="font:400 15px/1.5 {SANS};color:{MUT}">{E(quand(d, h))} · {E(lieu_de(e))} · {E(prix(e))}</span>
</p>''')

    body = f'''<!-- buttondown-editor-mode: fancy -->
<div style="max-width:560px;margin:0 auto;font:400 17px/1.6 {SANS};color:{INK}">
<p style="margin:0 0 20px;font:400 26px/1.2 {SERIF};color:{ACC};letter-spacing:.04em">La Curieuse</p>
<p style="margin:0 0 12px">Hello toi 👋</p>
<p style="margin:0">Cette semaine à Toulouse, on a repéré {n} sorties. Voilà nos préférées, de quoi remplir tes soirées sans vider ton porte-monnaie.</p>
{coup}
<p style="margin:36px 0 16px;font:700 13px/1.4 {SANS};color:{ACC};letter-spacing:.06em;text-transform:uppercase">Aussi cette semaine</p>
{"".join(items)}
<p style="margin:12px 0 0;padding:18px 20px;background:#FFF0F5;border-radius:12px;font:400 16px/1.5 {SANS};color:{INK}">
 Et {reste} autre{"s" if reste > 1 else ""} sortie{"s" if reste > 1 else ""} t’attend{"ent" if reste > 1 else ""} dans l’agenda, avec les filtres et tes favoris.<br>
 <a href="{SITE}" style="color:{ACC};font-weight:700">Voir tout l’agenda →</a>
</p>
<p style="margin:32px 0 0;font:400 15px/1.6 {SANS};color:{MUT}">Petit réflexe : jette un œil à la fiche officielle avant d’y aller, une séance peut changer ou se remplir.</p>
<p style="margin:20px 0 0">À très vite,<br>La Curieuse 🌸</p>
</div>'''
    return subject, body, n


def call(method, url, key, payload=None):
    req = urllib.request.Request(
        url, method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Token {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode() or "{}")


def main():
    events = json.loads((ROOT / "events.json").read_text(encoding="utf-8"))
    today = dt.datetime.now(TZ).date()
    subject, body, n = build(events, today)
    if "--html" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--html") + 1])
        out.write_text(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                       f"<title>{E(subject)}</title><body style='margin:0'>{body}", encoding="utf-8")
        print("Écrit :", out, "·", subject, "·", n, "sorties")
        return
    if "--dry-run" in sys.argv:
        print(subject, "·", n, "sorties")
        return
    if n == 0:
        print("Aucune sortie la semaine prochaine : pas de brouillon.")
        return
    key = os.environ.get("BUTTONDOWN_API_KEY")
    if not key:
        print("BUTTONDOWN_API_KEY absent : brouillon non créé. Ajoute-le dans les secrets du dépôt.")
        return
    payload = {"subject": subject, "body": body, "status": "draft"}
    existing = None
    try:
        _, data = call("GET", API + "?status=draft", key)
        for em in data.get("results", []):
            if em.get("subject") == subject and em.get("status") == "draft":
                existing = em.get("id")
                break
    except Exception as exc:  # la liste n'est pas indispensable
        print("Liste des brouillons indisponible :", exc)
    if existing:
        st, _ = call("PATCH", f"{API}/{existing}", key, payload)
        print("Brouillon mis à jour :", st, subject)
    else:
        st, _ = call("POST", API, key, payload)
        print("Brouillon créé :", st, subject)


if __name__ == "__main__":
    main()
