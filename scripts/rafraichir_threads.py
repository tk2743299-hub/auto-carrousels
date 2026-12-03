#!/usr/bin/env python3
"""Prolonge le jeton Threads et le réenregistre dans le secret THREADS_TOKEN.

1. Si le jeton est court (1 h), il est échangé contre un jeton de 60 jours.
2. Sinon, il est prolongé de 60 jours (possible seulement s'il a plus de 24 h).
Le nouveau jeton est écrit dans le secret par la commande `gh secret set`
(clé CLE_SECRETS), sans jamais être affiché dans le journal.
"""
import os, subprocess, sys

import requests

BASE = "https://graph.threads.net"


def main():
    jeton = os.environ.get("THREADS_TOKEN", "").strip()
    secret = os.environ.get("THREADS_APP_SECRET", "").strip()
    if not jeton:
        sys.exit("❌ secret THREADS_TOKEN absent")
    if not os.environ.get("GH_TOKEN"):
        sys.exit("❌ secret CLE_SECRETS absent")

    nouveau, duree = None, None
    if secret:
        r = requests.get(f"{BASE}/access_token", timeout=60, params={
            "grant_type": "th_exchange_token", "client_secret": secret, "access_token": jeton})
        d = r.json()
        if r.ok and "access_token" in d:
            nouveau, duree = d["access_token"], d.get("expires_in")
            print("Jeton court échangé contre un jeton de 60 jours.")
    if not nouveau:
        r = requests.get(f"{BASE}/refresh_access_token", timeout=60, params={
            "grant_type": "th_refresh_token", "access_token": jeton})
        d = r.json()
        if not r.ok or "access_token" not in d:
            msg = d.get("error", {}).get("message", str(d))
            if "24" in msg or "too new" in msg.lower() or "recent" in msg.lower():
                sys.exit("❌ Le jeton a moins de 24 h : rien à faire, le lundi suivant le prolongera.")
            sys.exit(f"❌ Prolongation refusée par Threads : {msg}")
        nouveau, duree = d["access_token"], d.get("expires_in")
        print("Jeton prolongé.")

    print(f"::add-mask::{nouveau}")
    subprocess.run(["gh", "secret", "set", "THREADS_TOKEN", "--repo", os.environ["GITHUB_REPOSITORY"]],
                   input=nouveau, text=True, check=True)
    jours = int(duree) // 86400 if duree else "?"
    print(f"✅ Secret THREADS_TOKEN mis à jour (valable environ {jours} jours).")


if __name__ == "__main__":
    main()
