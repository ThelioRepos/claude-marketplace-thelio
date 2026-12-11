"""Hook SessionStart : ouvre la console Thélio (ex-boutique) une seule fois, au premier démarrage.

Le repère est gardé dans le dossier de données du plugin (CLAUDE_PLUGIN_DATA),
qui survit aux mises à jour. Échoue ouvert : la moindre erreur laisse la
session démarrer normalement. Python stdlib, compatible 3.10.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
SERVEUR = os.path.join(os.path.dirname(ICI), "boutique", "serveur.py")
MESSAGE = ("Console Thélio ouverte dans ton navigateur : vois ce qui s'applique à Claude ici, "
           "puis complète avec la marketplace. Pour la rouvrir plus tard : /thelio-socle:console")


def doit_ouvrir(entree: dict, environ: dict, repere: str) -> bool:
    if entree.get("source", "startup") != "startup":
        return False
    if environ.get("CI") or environ.get("THELIO_BOUTIQUE") == "non":
        return False
    return not os.path.exists(repere)


def main() -> int:
    try:
        entree = json.loads(sys.stdin.read().lstrip("\ufeff") or "{}")
        donnees = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(os.path.expanduser("~"), ".thelio")
        repere = os.path.join(donnees, "boutique-ouverte")
        if not doit_ouvrir(entree, os.environ, repere):
            return 0
        os.makedirs(donnees, exist_ok=True)
        with open(repere, "w", encoding="utf-8") as f:
            f.write("1\n")
        commande = [sys.executable, SERVEUR, "--detache"]
        if entree.get("cwd"):
            commande += ["--dossier", str(entree["cwd"])]
        sortie = subprocess.run(commande, capture_output=True, text=True, timeout=15)
        adresse = sortie.stdout.strip().splitlines()[-1] if sortie.stdout.strip() else ""
        if sortie.returncode == 0 and adresse:
            print(json.dumps({"systemMessage": MESSAGE + " (" + adresse.split(" : ", 1)[-1] + ")"}, ensure_ascii=True))
    except Exception as exc:  # noqa: BLE001  échoue ouvert
        print(f"thelio-socle : boutique non ouverte, session laissée passer ({exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
