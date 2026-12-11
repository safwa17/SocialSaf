# La Curieuse

![La Curieuse](social-preview.png)

**Ta pote qui connaît tous les bons plans culture.**
Théâtre, concerts, conf’ et débats à Toulouse, de quoi remplir tes soirées sans vider ton porte-monnaie.

👉 **[Ouvrir l’agenda](https://safwa17.github.io/la-curieuse/)**

---

## Ce que ça fait

- **Un seul agenda** pour les sorties culturelles, scientifiques et engagées à Toulouse : scènes, musique, idées & sciences, société.
- **Petits prix** : gratuit ou jusqu’à 20 €, avec des filtres pour descendre à 10 € ou au gratuit.
- **Filtres** : ce soir, ce week-end, soirs de semaine, thèmes, budget, réservation, en ligne ou sur place.
- **Favoris** ⭐ gardés sur ton téléphone, et partageables en un lien (`#selection=…`).
- **Ajout au calendrier** : Google, Outlook ou fichier .ics.
- **Lien vers une sortie précise** (`#sortie=…`) pour l’envoyer à un pote.
- **Badge « Nouveau »** pour ce qui est arrivé depuis ta dernière visite.
- **Mode sombre** 🌙 et version pensée d’abord pour le téléphone.
- **Petite musique** 🎵 d’ambiance, coupée par défaut, générée dans le navigateur.
- **Newsletter** 💌 : la sélection de la semaine, chaque lundi.

Pas de compte, pas de pub, pas de pistage.

## Comment l’agenda se met à jour

Deux passages complémentaires :

| Qui | Quand | Quoi | Champ `origin` |
|---|---|---|---|
| Script GitHub Actions | tous les jours, tôt le matin | Université populaire du Grand Toulouse et Université populaire de philosophie : lit les fiches d’événement et leurs données structurées (schema.org/Event). | `auto` |
| Claude | lundi et jeudi matin | Recherche large : théâtres, médiathèques, Muséum, Quai des Savoirs, concerts gratuits, librairies, conférences en ligne… y compris la dernière minute. | `claude` |

Le script ne touche jamais aux entrées `claude` et retire ce qui est passé depuis plus de 2 jours. Si Claude ne passe plus, le script continue seul et le site reste en ligne.

## La newsletter

Chaque dimanche vers 17h, le workflow « Brouillon de la newsletter » prépare le mail de la semaine suivante à partir de `events.json` et le dépose en **brouillon** dans [Buttondown](https://buttondown.com). Rien ne part tout seul : on relit, on retouche si besoin, et on clique sur « Envoyer » le lundi.

Mise en place (une seule fois) :
1. Créer un compte Buttondown (gratuit jusqu’à 100 abonnés).
2. Copier la clé d’API (Settings → API) dans les secrets du dépôt : **Settings → Secrets and variables → Actions → New repository secret**, nom `BUTTONDOWN_API_KEY`.
3. Mettre son nom d’utilisateur Buttondown dans `BUTTONDOWN_USER`, dans `index.html`, pour activer le formulaire d’inscription.

Pour voir le brouillon sans rien envoyer : `python scripts/newsletter_draft.py --dry-run`.

## Nos règles

- Chaque sortie renvoie à **sa fiche officielle**, jamais à un agenda général.
- **Rien n’est deviné** : pas d’heure ni de prix inventés. Sans prix publié, on l’écrit (« Prix non communiqué »).
- « Entrée libre » seulement si la source le dit noir sur blanc. Sinon : « Réservation non mentionnée ».

## Les fichiers

| Fichier | Rôle |
|---|---|
| `index.html` | toute la page (design, filtres, pagination). Elle lit `events.json` à chaque ouverture. |
| `events.json` | les événements, un par ligne. |
| `meta.json` | date et résumé de la dernière mise à jour. |
| `scripts/update_events.py` | le script automatique, sans dépendance externe. |
| `.github/workflows/update.yml` | lance le script chaque jour. |
| `scripts/newsletter_draft.py`, `.github/workflows/newsletter.yml` | préparent le brouillon de la newsletter chaque dimanche. |
| `favicon.svg`, `icon-*.png`, `site.webmanifest` | icônes et installation sur l’écran d’accueil. |
| `social-preview.png` | l’image affichée quand on partage le lien. |

## Format d’un événement

| Champ | Sens |
|---|---|
| `id` | identifiant stable |
| `t`, `v`, `d` | titre, lieu, description |
| `th` | thèmes : `scene`, `musique`, `idees`, `societe` |
| `p` / `pn` | `[min, max]` en euros (`[0,0]` = gratuit), ou `null` + une note |
| `r` | réservation : `libre`, `nm`, `conseillee`, `obligatoire`, `billet`, `complet`, `annule`, `adhesion`, `surplace` |
| `s` | séances `[["AAAA-MM-JJ", "HH:MM", "HH:MM"]]` |
| `tc` | 1 si l’horaire est à confirmer |
| `mode` | absent (sur place), `online` ou `hybride` |
| `u`, `src` | fiche de l’événement et son site |
| `added`, `chk` | date d’ajout, date de dernière vérification |
| `kind`, `from`, `to` | expositions en continu |

## Lancer la mise à jour à la main

Onglet **Actions** → « Mise à jour de l’agenda » → **Run workflow**.
En local : `python scripts/update_events.py --dry-run`.
