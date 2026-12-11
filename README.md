# Sorties à Toulouse

Agenda personnel des sorties culturelles, scientifiques et socio-politiques à Toulouse, gratuites ou à 20 € maximum.

## Fichiers

- `index.html` : la page (filtres, pagination). Elle ne contient aucun événement : elle lit `events.json` à chaque ouverture.
- `events.json` : la liste des événements, un objet par ligne.
- `meta.json` : date et résumé de la dernière mise à jour.
- `scripts/update_events.py` : script de mise à jour automatique, sans dépendance externe.
- `.github/workflows/update.yml` : lance le script chaque matin sur GitHub Actions.

## Qui met à jour quoi

| Source de l'entrée | Champ `origin` | Mise à jour |
|---|---|---|
| Script GitHub Actions (chaque matin, gratuit) | `auto` | Université populaire du Grand Toulouse, Université populaire de philosophie : lit les fiches d'événement et leurs données structurées (schema.org/Event). |
| Claude (une fois par semaine) | `claude` | Recherche large : Métropole, théâtres, Muséum, Quai des Savoirs, concerts gratuits, librairies, conférences en ligne… |

Le script ne modifie jamais une entrée `claude`, et retire tout ce qui est passé depuis plus de 2 jours. Si Claude cesse de passer, le script continue seul et la page reste en ligne.

## Règles de fiabilité

- Chaque événement renvoie à sa fiche précise, jamais à un agenda général.
- Pas d'heure ni de prix devinés : `p: null` avec une note `pn` quand le prix n'est pas publié.
- « Réservation non mentionnée » (`nm`) par défaut ; « Entrée libre » seulement si la source le dit.

## Format d'un événement

| Champ | Sens |
|---|---|
| `id` | identifiant stable |
| `t`, `v`, `d` | titre, lieu, description |
| `th` | thèmes : `scene`, `musique`, `idees`, `societe` |
| `p` / `pn` | `[min, max]` en euros (`[0,0]` = gratuit) ou `null` + note |
| `r` | `libre`, `nm`, `conseillee`, `obligatoire`, `billet`, `complet`, `annule`, `adhesion`, `surplace` |
| `s` | séances `[["AAAA-MM-JJ", "HH:MM", "HH:MM"]]`, `null` si inconnu |
| `tc` | 1 si l'horaire est à confirmer |
| `mode` | absent (sur place), `online`, `hybride` |
| `u`, `src` | fiche de l'événement et son domaine |
| `added`, `chk` | date d'ajout, date de dernière vérification |
| `kind`, `from`, `to` | expositions en continu |

## Lancer le script à la main

Onglet **Actions** → « Mise à jour de l'agenda » → **Run workflow**, ou en local : `python scripts/update_events.py --dry-run`.
