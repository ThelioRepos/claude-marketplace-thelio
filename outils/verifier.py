"""Vérifications de gouvernance de la marketplace Thélio (déterministes, stdlib).

  python outils/verifier.py                  cohérence + dépôt propre
  python outils/verifier.py --base main      + version incrémentée et CHANGELOG pour
                                             tout plugin modifié depuis la référence

Code de sortie 0 si tout passe, 1 sinon (une ligne par problème). Pensé pour la CI
de MR, à lancer avec `claude plugin validate --strict .` et `python -m unittest`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKETPLACE = ".claude-plugin/marketplace.json"
CHANGELOG = "CHANGELOG.md"
RE_SHA = re.compile(r"^[0-9a-f]{40}$")
PREFIXES_RESERVES = ("claude-", "anthropic-", "anthropics-", "cc-plugin-")
# Fichiers qui contiennent volontairement des secrets d'exemple ou des motifs.
EXCLUS_SECRETS = ("tests/golden/", "tests/donnees/", "plugins/thelio-socle/scripts/regles.py")
EXTENSIONS_TEXTE = (".py", ".json", ".jsonl", ".md", ".txt", ".yml", ".yaml", ".toml", ".tsx", ".ts", ".sh", ".ps1")
TIRETS_INTERDITS = (chr(0x2014), chr(0x2013))


def lire_json(racine: str, chemin: str) -> dict:
    with open(os.path.join(racine, chemin), encoding="utf-8") as f:
        return json.load(f)


def git(racine: str, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=racine, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git a échoué")
    return r.stdout


def version_tuple(v: str) -> tuple:
    """Compare seulement les nombres : "2.0.23-thelio.1" > "2.0.23"."""
    return tuple(int(x) for x in re.findall(r"\d+", str(v)))


def est_local(entree: dict) -> bool:
    return isinstance(entree.get("source"), str)


# ----------------------------------------------------------------- cohérence


def coherence(racine: str) -> list[str]:
    problemes = []
    mp = lire_json(racine, MARKETPLACE)
    noms = [p["name"] for p in mp.get("plugins", [])]
    if len(noms) != len(set(noms)):
        problemes.append("marketplace : nom de plugin en double")
    for e in mp.get("plugins", []):
        nom = e.get("name", "?")
        if nom.startswith(PREFIXES_RESERVES):
            problemes.append(f"{nom} : nom réservé à Anthropic")
        if not e.get("version"):
            problemes.append(f"{nom} : version absente de marketplace.json")
        if est_local(e):
            chemin = os.path.join(e["source"], ".claude-plugin", "plugin.json")
            if not os.path.exists(os.path.join(racine, chemin)):
                problemes.append(f"{nom} : {chemin} introuvable")
                continue
            pj = lire_json(racine, chemin)
            if pj.get("name") != nom:
                problemes.append(f"{nom} : nom différent dans plugin.json ({pj.get('name')})")
            if pj.get("version") != e.get("version"):
                problemes.append(f"{nom} : version {pj.get('version')} dans plugin.json, "
                                 f"{e.get('version')} dans marketplace.json")
            codex = os.path.join(e["source"], ".codex-plugin", "plugin.json")
            if os.path.exists(os.path.join(racine, codex)):
                cj = lire_json(racine, codex)
                if cj.get("name") != nom or cj.get("version") != pj.get("version"):
                    problemes.append(f"{nom} : {codex} doit avoir le même nom et la même version "
                                     f"que .claude-plugin/plugin.json")
        else:
            sha = (e.get("source") or {}).get("sha", "")
            if not RE_SHA.match(str(sha)):
                problemes.append(f"{nom} : source externe sans SHA de commit figé")
    return problemes


# -------------------------------------------------------------- dépôt propre


def fichiers_du_depot(racine: str) -> list[str]:
    try:
        sortie = git(racine, "ls-files", "--cached", "--others", "--exclude-standard")
        return [l for l in sortie.splitlines() if l]
    except (RuntimeError, OSError):
        liste = []
        for d, sous, fichiers in os.walk(racine):
            sous[:] = [s for s in sous if s not in (".git", "__pycache__")]
            liste += [os.path.relpath(os.path.join(d, f), racine).replace("\\", "/") for f in fichiers]
        return liste


def depot_propre(racine: str) -> list[str]:
    sys.path.insert(0, os.path.join(racine, "plugins", "thelio-socle", "scripts"))
    import regles

    problemes = []
    for chemin in fichiers_du_depot(racine):
        if not chemin.endswith(EXTENSIONS_TEXTE) or not os.path.exists(os.path.join(racine, chemin)):
            continue
        with open(os.path.join(racine, chemin), encoding="utf-8", errors="replace") as f:
            texte = f.read()
        if any(t in texte for t in TIRETS_INTERDITS):
            problemes.append(f"{chemin} : tiret cadratin ou demi-cadratin (règle Thélio)")
        if not chemin.startswith(EXCLUS_SECRETS) and regles.contient_secret(texte):
            problemes.append(f"{chemin} : ressemble à un secret en clair")
    return problemes


# ---------------------------------------------------- versions et CHANGELOG


def fichiers_modifies(racine: str, base: str) -> set[str]:
    modifies = set(git(racine, "diff", "--name-only", base).splitlines())
    modifies |= set(git(racine, "ls-files", "--others", "--exclude-standard").splitlines())
    return {m for m in modifies if m}


def json_a_la_base(racine: str, base: str, chemin: str):
    try:
        return json.loads(git(racine, "show", f"{base}:{chemin}"))
    except (RuntimeError, ValueError):
        return None


def versions_et_changelog(racine: str, base: str) -> list[str]:
    problemes = []
    modifies = fichiers_modifies(racine, base)
    mp = lire_json(racine, MARKETPLACE)
    mp_base = json_a_la_base(racine, base, MARKETPLACE) or {"plugins": []}
    entrees_base = {e["name"]: e for e in mp_base.get("plugins", [])}
    touches = []
    for e in mp.get("plugins", []):
        nom = e["name"]
        avant = entrees_base.get(nom)
        if est_local(e):
            prefixe = e["source"].lstrip("./").rstrip("/") + "/"
            change = any(m.startswith(prefixe) for m in modifies) or avant != e
        else:
            change = avant != e
        if not change:
            continue
        touches.append(nom)
        if avant is not None and version_tuple(e.get("version", "0")) <= version_tuple(avant.get("version", "0")):
            problemes.append(f"{nom} : modifié sans incrément de version "
                             f"({avant.get('version')} vers {e.get('version')})")
    if touches and CHANGELOG not in modifies:
        problemes.append(f"CHANGELOG.md non modifié alors que ces plugins changent : {', '.join(touches)}")
    return problemes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Vérifications de gouvernance Thélio")
    p.add_argument("--base", help="référence Git de comparaison (branche cible de la MR)")
    p.add_argument("--racine", default=RACINE)
    args = p.parse_args(argv)
    problemes = coherence(args.racine) + depot_propre(args.racine)
    if args.base:
        try:
            problemes += versions_et_changelog(args.racine, args.base)
        except RuntimeError as exc:
            problemes.append(f"git : {exc}")
    for pb in problemes:
        print(f"ÉCHEC  {pb}")
    if not problemes:
        print("OK  vérifications de gouvernance")
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
