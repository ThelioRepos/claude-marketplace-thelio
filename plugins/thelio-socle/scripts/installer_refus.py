"""Pose la liste de refus Thélio dans un fichier de réglages Claude Code.

Par défaut, n'écrit rien : affiche ce qui serait ajouté (simulation).
  python installer_refus.py                       simulation sur ~/.claude/settings.json
  python installer_refus.py --appliquer           écrit, après une copie .bak
  python installer_refus.py --cible chemin.json   autre fichier (projet, test)
  python installer_refus.py --bloc-gere           affiche le bloc pour les réglages gérés

Fusion idempotente : les règles déjà présentes ne sont pas dupliquées, les
autres clés du fichier sont conservées. Python stdlib, compatible 3.10.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
REFERENCE = os.path.join(os.path.dirname(ICI), "config", "liste-refus.json")


def regles_reference(chemin: str = REFERENCE) -> list[str]:
    with open(chemin, encoding="utf-8") as f:
        return list(json.load(f)["permissions"]["deny"])


def fusionner(reglages: dict, regles: list[str]) -> tuple[dict, list[str]]:
    """Rend (nouveaux réglages, règles ajoutées). Ne modifie pas l'entrée."""
    resultat = json.loads(json.dumps(reglages))
    permissions = resultat.setdefault("permissions", {})
    deny = permissions.setdefault("deny", [])
    ajoutees = [r for r in regles if r not in deny]
    deny.extend(ajoutees)
    return resultat, ajoutees


def lire(chemin: str) -> dict:
    if not os.path.exists(chemin):
        return {}
    with open(chemin, encoding="utf-8") as f:
        contenu = f.read().strip()
    return json.loads(contenu) if contenu else {}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cible", default=os.path.join(os.path.expanduser("~"), ".claude", "settings.json"))
    p.add_argument("--appliquer", action="store_true", help="écrire le fichier (sinon simulation)")
    p.add_argument("--bloc-gere", action="store_true", help="afficher le bloc à copier dans managed-settings.json")
    args = p.parse_args(argv)

    regles = regles_reference()
    if args.bloc_gere:
        print(json.dumps({"permissions": {"deny": regles}}, ensure_ascii=False, indent=2))
        return 0
    try:
        actuels = lire(args.cible)
    except ValueError:
        print(f"Refus : {args.cible} n'est pas un JSON valide, rien n'est modifié.", file=sys.stderr)
        return 2
    nouveaux, ajoutees = fusionner(actuels, regles)
    if not ajoutees:
        print(f"Rien à faire : les {len(regles)} règles sont déjà dans {args.cible}.")
        return 0
    print(f"{len(ajoutees)} règle(s) à ajouter dans {args.cible} :")
    for r in ajoutees:
        print(f"  + {r}")
    if not args.appliquer:
        print("Simulation : relancer avec --appliquer pour écrire.")
        return 0
    os.makedirs(os.path.dirname(os.path.abspath(args.cible)), exist_ok=True)
    if os.path.exists(args.cible):
        shutil.copy2(args.cible, args.cible + ".bak")
    with open(args.cible, "w", encoding="utf-8") as f:
        json.dump(nouveaux, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("Écrit. Copie de l'ancien fichier : " + args.cible + ".bak" if os.path.exists(args.cible + ".bak") else "Écrit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
