#!/usr/bin/env python3
"""Publie le carrousel du jour sur Facebook, Instagram et Threads.

Variables d'environnement :
  META_PAGE_TOKEN   jeton de Page Facebook (n'expire jamais)
  THREADS_TOKEN     jeton Threads (prolongé chaque lundi)
  TEST_A_BLANC      "true" = vérifie tout sans rien publier ni écrire
  DATE_A_TRAITER    AAAA-MM-JJ (facultatif, sinon aujourd'hui à Paris)
  DECLENCHEMENT     "schedule" pour le réveil de secours de GitHub
  GITHUB_REPOSITORY propriétaire/dépôt (fourni par GitHub Actions)
"""
import json, os, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

PARIS = ZoneInfo("Europe/Paris")
GRAPH = "https://graph.facebook.com"
THREADS = "https://graph.threads.net/v1.0"
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS = os.path.join(RACINE, "posts.json")
PUBLIES = os.path.join(RACINE, "published.json")
RESEAUX = ["facebook", "instagram", "threads"]
MAX_ESSAIS = 3


class Erreur(Exception):
    pass


def appel(methode, url, **kw):
    r = requests.request(methode, url, timeout=60, **kw)
    try:
        data = r.json()
    except ValueError:
        raise Erreur(f"réponse illisible (HTTP {r.status_code})")
    if r.status_code >= 400 or "error" in data:
        e = data.get("error", {})
        msg = e.get("error_user_msg") or e.get("message") or str(data)
        raise Erreur(f"{msg} (HTTP {r.status_code})")
    return data


def charger_json(chemin, defaut):
    if not os.path.exists(chemin):
        return defaut
    with open(chemin, encoding="utf-8") as f:
        texte = f.read()
    try:
        return json.loads(texte) if texte.strip() else defaut
    except json.JSONDecodeError as e:
        raise SystemExit(f"❌ {os.path.basename(chemin)} n'est pas un JSON valide : ligne {e.lineno} ({e.msg})")


def ecrire_json(chemin, data):
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def url_image(nom):
    depot = os.environ.get("GITHUB_REPOSITORY", "")
    return f"https://raw.githubusercontent.com/{depot}/main/images/{nom}"


def verifier_images(post):
    imgs = post.get("images") or []
    if not imgs:
        raise Erreur("aucune image dans ce post")
    for nom in imgs:
        u = url_image(nom)
        r = requests.head(u, timeout=30, allow_redirects=True)
        if r.status_code != 200:
            raise Erreur(f"{u} n'est pas accessible publiquement (HTTP {r.status_code})")
    return imgs


# ---------- Contexte des comptes ----------

def contexte_meta(jeton):
    if not jeton:
        raise Erreur("secret META_PAGE_TOKEN absent")
    dbg = appel("GET", f"{GRAPH}/debug_token", params={"input_token": jeton, "access_token": jeton}).get("data", {})
    if dbg.get("type") != "PAGE":
        raise Erreur("Ce jeton n'est pas un jeton de PAGE (refaire 2.4.5 à 2.5)")
    expire = dbg.get("expires_at", 0)
    if expire:
        d = datetime.fromtimestamp(expire, PARIS).strftime("%d/%m/%Y")
        print(f"⚠️ Jeton Meta : date d'expiration ({d}) au lieu de « Jamais » (refaire 2.4.3 à 2.5)")
        expire_txt = d
    else:
        expire_txt = "Jamais ✅"
    page = appel("GET", f"{GRAPH}/me", params={"fields": "id,name,instagram_business_account{id,username}", "access_token": jeton})
    ig = page.get("instagram_business_account")
    return {"page_id": page["id"], "page_nom": page.get("name"), "ig_id": ig and ig.get("id"),
            "ig_nom": ig and ig.get("username"), "expire": expire_txt}


def contexte_threads(jeton):
    if not jeton:
        raise Erreur("secret THREADS_TOKEN absent")
    me = appel("GET", f"{THREADS}/me", params={"fields": "id,username", "access_token": jeton})
    return {"id": me["id"], "nom": me.get("username")}


# ---------- Publication ----------

def attendre_conteneur(url_base, cid, jeton, champ="status_code"):
    for _ in range(30):
        s = appel("GET", f"{url_base}/{cid}", params={"fields": champ, "access_token": jeton}).get(champ)
        if s in ("FINISHED", "PUBLISHED"):
            return
        if s in ("ERROR", "EXPIRED"):
            raise Erreur(f"conteneur {cid} en état {s}")
        time.sleep(5)
    raise Erreur(f"conteneur {cid} pas prêt après 150 s")


def publier_facebook(ctx, jeton, post, imgs):
    texte = post.get("legende_facebook") or post["legende"]
    ids = []
    for nom in imgs:
        r = appel("POST", f"{GRAPH}/{ctx['page_id']}/photos",
                  data={"url": url_image(nom), "published": "false", "access_token": jeton})
        ids.append(r["id"])
    data = {"message": texte, "access_token": jeton}
    for i, pid in enumerate(ids):
        data[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
    return appel("POST", f"{GRAPH}/{ctx['page_id']}/feed", data=data)["id"]


def publier_instagram(ctx, jeton, post, imgs):
    enfants = []
    for nom in imgs:
        r = appel("POST", f"{GRAPH}/{ctx['ig_id']}/media",
                  data={"image_url": url_image(nom), "is_carousel_item": "true", "access_token": jeton})
        enfants.append(r["id"])
    for c in enfants:
        attendre_conteneur(GRAPH, c, jeton)
    car = appel("POST", f"{GRAPH}/{ctx['ig_id']}/media",
                data={"media_type": "CAROUSEL", "children": ",".join(enfants), "caption": post["legende"], "access_token": jeton})["id"]
    attendre_conteneur(GRAPH, car, jeton)
    return appel("POST", f"{GRAPH}/{ctx['ig_id']}/media_publish", data={"creation_id": car, "access_token": jeton})["id"]


def publier_threads(ctx, jeton, post, imgs):
    enfants = []
    for nom in imgs[:20]:
        r = appel("POST", f"{THREADS}/{ctx['id']}/threads",
                  data={"media_type": "IMAGE", "image_url": url_image(nom), "is_carousel_item": "true", "access_token": jeton})
        enfants.append(r["id"])
    for c in enfants:
        attendre_conteneur(THREADS, c, jeton, "status")
    car = appel("POST", f"{THREADS}/{ctx['id']}/threads",
                data={"media_type": "CAROUSEL", "children": ",".join(enfants), "text": texte_threads(post), "access_token": jeton})["id"]
    attendre_conteneur(THREADS, car, jeton, "status")
    return appel("POST", f"{THREADS}/{ctx['id']}/threads_publish", data={"creation_id": car, "access_token": jeton})["id"]


def texte_threads(post):
    return post.get("legende_threads") or post["legende"]


def controles(reseau, post, imgs):
    n = len(imgs)
    if reseau == "instagram":
        if not 2 <= n <= 10:
            raise Erreur(f"Instagram : {n} image(s), il en faut de 2 à 10")
        if any(not i.lower().endswith((".jpg", ".jpeg")) for i in imgs):
            raise Erreur("Instagram n'accepte que le JPEG")
        if len(post["legende"]) > 2200:
            raise Erreur(f"légende de {len(post['legende'])} caractères : 2 200 maximum sur Instagram")
        if post["legende"].count("#") > 5:
            raise Erreur("plus de 5 hashtags : Instagram en accepte 5 au maximum")
    if reseau == "threads":
        if not 2 <= n <= 20:
            raise Erreur(f"Threads : {n} image(s), il en faut de 2 à 20")
        t = texte_threads(post)
        if len(t.encode("utf-16-le")) // 2 > 500:
            raise Erreur(f"légende de {len(t)} caractères : 500 maximum sur Threads (ajoutez une legende_threads plus courte)")


# ---------- Programme principal ----------

def main():
    test = os.environ.get("TEST_A_BLANC", "true").lower() != "false"
    maintenant = datetime.now(PARIS)
    date = (os.environ.get("DATE_A_TRAITER") or "").strip() or maintenant.strftime("%Y-%m-%d")

    if os.environ.get("DECLENCHEMENT") == "schedule" and not os.environ.get("DATE_A_TRAITER"):
        heure = (8, 30) if maintenant.weekday() >= 5 else (7, 0)
        if (maintenant.hour, maintenant.minute) < heure:
            print(f"Trop tôt ({maintenant:%H:%M}) : publication prévue à {heure[0]}h{heure[1]:02d}. Rien à faire.")
            return 0

    print(f"{'🧪 TEST À BLANC' if test else '🚀 PUBLICATION'} — post du {date}\n")
    posts = charger_json(POSTS, [])
    publies = charger_json(PUBLIES, {})
    post = next((p for p in posts if p.get("date") == date), None)
    if not post:
        print(f"Aucun post prévu le {date}. Rien à faire.")
        return 0
    if not post.get("validé") and not test:
        print(f"Le post du {date} n'est pas « validé » : rien n'est publié.")
        return 0
    if not post.get("validé"):
        print(f"ℹ️ Le post du {date} n'est pas encore « validé » (le vrai passage ne le publiera pas).")

    etat = publies.setdefault(date, {})
    echecs = etat.setdefault("_echecs", {})
    a_faire = [r for r in RESEAUX if r not in etat]
    if not a_faire:
        print("Déjà publié sur les trois réseaux. Rien à faire.")
        return 0

    meta, thr, erreurs = None, None, {}
    try:
        meta = contexte_meta(os.environ.get("META_PAGE_TOKEN"))
        print(f"• Page Facebook : {meta['page_nom']}")
        print(f"• Instagram : @{meta['ig_nom']}" if meta["ig_id"] else "• Instagram : ❌ aucun compte Instagram professionnel n'est relié à la Page")
        print(f"• Jeton Meta : Expire → {meta['expire']}")
    except Erreur as e:
        erreurs["facebook"] = erreurs["instagram"] = str(e)
    try:
        thr = contexte_threads(os.environ.get("THREADS_TOKEN"))
        print(f"• Threads : @{thr['nom']}")
    except Erreur as e:
        erreurs["threads"] = str(e)
    print()

    try:
        imgs = verifier_images(post)
    except Erreur as e:
        for r in a_faire:
            erreurs.setdefault(r, str(e))
        imgs = []

    if meta and not meta["ig_id"]:
        erreurs.setdefault("instagram", "aucun compte Instagram professionnel n'est relié à la Page")

    fonctions = {"facebook": (publier_facebook, "META_PAGE_TOKEN", lambda: meta),
                 "instagram": (publier_instagram, "META_PAGE_TOKEN", lambda: meta),
                 "threads": (publier_threads, "THREADS_TOKEN", lambda: thr)}
    nom = {"facebook": "Facebook", "instagram": "Instagram", "threads": "Threads"}
    rate = False
    for r in RESEAUX:
        if r in etat:
            print(f"✔️ {nom[r]} : déjà publié ({etat[r]})")
            continue
        if echecs.get(r, 0) >= MAX_ESSAIS:
            print(f"⛔ {nom[r]} : 3 échecs aujourd'hui, plus d'essai automatique")
            continue
        try:
            if r in erreurs:
                raise Erreur(erreurs[r])
            controles(r, post, imgs)
            if test:
                print(f"✅ {nom[r]} : tout est prêt — publierait {len(imgs)} image(s).")
                continue
            f, var, ctx = fonctions[r]
            pid = f(ctx(), os.environ[var], post, imgs)
            etat[r] = pid
            print(f"✅ {nom[r]} : publié ({pid})")
        except Erreur as e:
            rate = True
            print(f"❌ {nom[r]} : {e}")
            if not test:
                echecs[r] = echecs.get(r, 0) + 1

    if not echecs:
        etat.pop("_echecs", None)
    if test:
        print("\nTest à blanc : rien n'est publié et rien n'est écrit.")
    else:
        ecrire_json(PUBLIES, publies)
    return 1 if rate else 0


if __name__ == "__main__":
    sys.exit(main())
