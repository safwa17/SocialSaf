#!/usr/bin/env python3
"""Prépare le brouillon de la newsletter de la semaine à partir de events.json.

Le brouillon est envoyé à Buttondown avec le statut « draft » : il n'est PAS envoyé
aux abonnés. Il reste à le relire et à cliquer sur « Envoyer » dans Buttondown.

Usage :
  python scripts/newsletter_draft.py            # crée le brouillon (BUTTONDOWN_API_KEY requis)
  python scripts/newsletter_draft.py --dry-run  # affiche le brouillon sans rien envoyer

Sans dépendance externe.
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

SITE = "https://safwa17.github.io/SocialSaf/"
ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Paris")

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
MOIS_COURT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
              "sept.", "oct.", "nov.", "déc."]
THEMES = {"scene": "🎭", "musique": "🎶", "idees": "💡", "societe": "✊"}


def eur(x):
    return f"{x:g} €".replace(".", ",")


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
        return "horaire à voir"
    hh, mm = h.split(":")
    return f"{int(hh)}h{mm if mm != '00' else ''}"


def semaine(today):
    """Du lundi qui vient (ou d'aujourd'hui si on est lundi) au dimanche suivant."""
    start = today + dt.timedelta(days=(7 - today.weekday()) % 7)
    return start, start + dt.timedelta(days=6)


def build(events, today):
    start, end = semaine(today)
    s0, s1 = start.isoformat(), end.isoformat()
    jours = {}
    for e in events:
        if e.get("kind") == "expo" or e.get("r") == "annule":
            continue
        for se in e.get("s") or []:
            d = se[0]
            if s0 <= d <= s1:
                jours.setdefault(d, []).append((se[1] or "99:99", e, d, se[1]))
    expos = [e for e in events if e.get("kind") == "expo"
             and e.get("from", "") <= s1 and e.get("to", "9999") >= s0]

    if start.month == end.month:
        periode = f"{start.day}–{end.day} {MOIS_COURT[start.month - 1]}"
    else:
        periode = f"{start.day} {MOIS_COURT[start.month - 1]} – {end.day} {MOIS_COURT[end.month - 1]}"
    n = sum(len(v) for v in jours.values())
    subject = f"Tes sorties de la semaine · {periode}"

    L = ["Hello toi 👋", "",
         f"Cette semaine à Toulouse, il y a **{n} sortie{'s' if n > 1 else ''}** qui t’attendent, "
         "de quoi remplir tes soirées sans vider ton porte-monnaie. Voilà la sélection 👇", ""]
    for d in sorted(jours):
        day = dt.date.fromisoformat(d)
        L.append(f"## {JOURS[day.weekday()].capitalize()} {day.day} {MOIS[day.month - 1]}")
        L.append("")
        for _, e, date, h in sorted(jours[d], key=lambda x: x[0]):
            ico = "".join(THEMES.get(t, "") for t in (e.get("th") or [])[:1])
            lieu = e.get("v", "").split(",")[0]
            if e.get("mode") == "online":
                lieu = "En ligne"
            tags = [prix(e)]
            if e.get("r") == "complet":
                tags.append("complet, désistements possibles")
            elif e.get("r") in ("obligatoire", "conseillee"):
                tags.append("réservation " + ("obligatoire" if e["r"] == "obligatoire" else "conseillée"))
            L.append(f"- {ico} **{heure(h)}** · [{e['t']}]({SITE}#sortie={e['id']}@{date})  ")
            L.append(f"  {lieu} · {' · '.join(tags)}")
        L.append("")
    if expos:
        L.append("## Et toute la semaine")
        L.append("")
        for e in expos:
            to = dt.date.fromisoformat(e["to"])
            L.append(f"- 🖼️ [{e['t']}]({SITE}#sortie={e['id']}@expo) · "
                     f"{e.get('v', '').split(',')[0]} · {prix(e)} · jusqu’au {to.day} {MOIS[to.month - 1]}")
        L.append("")
    L += ["---", "",
          f"Tout l’agenda, les filtres et tes favoris : [{SITE.replace('https://', '').rstrip('/')}]({SITE})",
          "",
          "Petit réflexe : jette un œil à la fiche officielle avant d’y aller, une séance peut changer ou se remplir.",
          "",
          "À très vite,  ", "La Curieuse 🌸"]
    return subject, "\n".join(L), n


def main():
    dry = "--dry-run" in sys.argv
    events = json.loads((ROOT / "events.json").read_text(encoding="utf-8"))
    today = dt.datetime.now(TZ).date()
    subject, body, n = build(events, today)
    if dry:
        print(subject, "\n\n", body, sep="")
        return
    if n == 0:
        print("Aucune sortie la semaine prochaine : pas de brouillon.")
        return
    key = os.environ.get("BUTTONDOWN_API_KEY")
    if not key:
        print("BUTTONDOWN_API_KEY absent : brouillon non créé. Ajoute-le dans les secrets du dépôt.")
        return
    req = urllib.request.Request(
        "https://api.buttondown.com/v1/emails",
        data=json.dumps({"subject": subject, "body": body, "status": "draft"}).encode(),
        headers={"Authorization": f"Token {key}", "Content-Type": "application/json"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        print("Brouillon créé :", r.status, subject)


if __name__ == "__main__":
    main()
