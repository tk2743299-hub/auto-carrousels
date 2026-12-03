# auto-carrousels — MaToDoList

Publication automatique des carrousels sur Facebook, Instagram et Threads.
Heures : **7h00 en semaine, 8h30 le week-end (heure de Paris)**, déclenchées par cron-job.org,
avec un réveil de secours de GitHub Actions.

## Ajouter un post

1. **Images** : dossier `images` → *Add file* → *Upload files*. JPEG 1080 × 1350,
   nommées `AAAA-MM-JJ-1.jpg`, `AAAA-MM-JJ-2.jpg`… puis *Commit changes*.
2. **Texte** : ouvrez `posts.json` → crayon ✏️ → ajoutez un bloc :

```json
{
  "date": "2026-12-11",
  "validé": false,
  "legende": "Texte Instagram (5 hashtags maximum)",
  "legende_facebook": "Texte Facebook, avec le lien Etsy cliquable (facultatif)",
  "legende_threads": "Texte Threads, 500 caractères maximum, avec le lien",
  "images": ["2026-12-11-1.jpg", "2026-12-11-2.jpg"]
}
```

3. Passez `"validé": true` quand c'est prêt. **Un post non validé n'est jamais publié.**
4. Faites un test à blanc : onglet *Actions* → *Publier le carrousel du jour* → *Run workflow*,
   « Test à blanc » coché, la date du post.

## Limites

| | Facebook | Instagram | Threads |
|---|---|---|---|
| Images par post | plusieurs | 2 à 10 | 2 à 20 |
| Légende | très longue | 2 200 caractères, 5 hashtags | 500 caractères |
| Format | JPEG / PNG | JPEG uniquement (4:5 à 1,91:1) | JPEG / PNG |

## Suivi

`published.json` note, pour chaque date, l'identifiant du post sur chaque réseau.
Si un réseau échoue, seul celui-là est réessayé au passage suivant (3 fois maximum par jour).
Pour republier un jour, supprimez la ligne du réseau concerné pour cette date.

## Secrets (Settings → Secrets and variables → Actions)

`META_PAGE_TOKEN`, `THREADS_TOKEN`, `THREADS_APP_SECRET`, `CLE_SECRETS`.
Ne jamais coller un jeton ailleurs que dans ces secrets ou dans cron-job.org.
