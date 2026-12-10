"""Hook PreToolUse d'anonymisation Thélio (mode alerte).

Avant un envoi vers l'extérieur (WebFetch, WebSearch, outils MCP), cherche dans
les paramètres de l'appel :
- les noms de clients listés dans un fichier local, HORS dépôt
  (THELIO_CLIENTS_FICHIER, sinon ~/.thelio/clients.txt, un nom par ligne) ;
- des identifiants : email, IBAN, NIR, SIRET, téléphone français, clés d'API.

Un nom de client demande une confirmation avant l'envoi. Les autres
identifiants alertent sans bloquer (message à l'utilisateur). Avec
THELIO_ANONYMISATION=demander, tout demande une confirmation ; avec
THELIO_ANONYMISATION=alerte, rien ne demande (alerte seule).
Le message ne recopie jamais la valeur trouvée : seulement son type.

Échoue ouvert, comme la garde. Python stdlib, compatible 3.10.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from typing import Iterable, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ----------------------------------------------------------- normalisation


def sans_accents(texte: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def textes(valeur) -> Iterable[str]:
    """Toutes les chaînes contenues dans les paramètres d'un appel d'outil."""
    if isinstance(valeur, str):
        yield valeur
    elif isinstance(valeur, dict):
        for v in valeur.values():
            yield from textes(v)
    elif isinstance(valeur, (list, tuple)):
        for v in valeur:
            yield from textes(v)


# ------------------------------------------------------------ identifiants

RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
RE_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b")
RE_NIR = re.compile(r"\b([12])[ ]?(\d{2})[ ]?(\d{2})[ ]?(\d{2}|2A|2B)[ ]?(\d{3})[ ]?(\d{3})[ ]?(\d{2})\b")
RE_SIRET = re.compile(r"\b\d{3}[ ]?\d{3}[ ]?\d{3}[ ]?\d{5}\b")
RE_TEL = re.compile(r"(?<!\d)(?:\+33[ .]?|0)[1-9](?:[ .-]?\d{2}){4}(?!\d)")
DOMAINES_IGNORES = ("example.com", "example.org", "exemple.fr", "exemple.com", "noreply.github.com")


def iban_valide(brut: str) -> bool:
    s = brut.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    s = s[4:] + s[:4]
    chiffres = "".join(str(int(c, 36)) for c in s)
    return int(chiffres) % 97 == 1


def nir_valide(m: re.Match) -> bool:
    corps = "".join(m.groups()[:6]).replace("2A", "19").replace("2B", "18")
    return 97 - (int(corps) % 97) == int(m.group(7))


def luhn(chiffres: str) -> bool:
    total = 0
    for i, c in enumerate(reversed(chiffres)):
        n = int(c)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def identifiants(texte: str) -> set[str]:
    trouves: set[str] = set()
    for m in RE_EMAIL.finditer(texte):
        if not m.group(0).lower().endswith(DOMAINES_IGNORES):
            trouves.add("email")
    if any(iban_valide(m.group(0)) for m in RE_IBAN.finditer(texte)):
        trouves.add("IBAN")
    if any(nir_valide(m) for m in RE_NIR.finditer(texte)):
        trouves.add("NIR")
    if any(luhn(m.group(0).replace(" ", "")) for m in RE_SIRET.finditer(texte)):
        trouves.add("SIRET")
    if RE_TEL.search(texte):
        trouves.add("téléphone")
    try:
        import regles
        if any(m.search(texte) for m in regles.MOTIFS_SECRETS):
            trouves.add("clé d'API ou secret")
    except ImportError:
        pass
    return trouves


# ------------------------------------------------------------ noms clients


def fichier_clients(environ: Optional[dict] = None) -> str:
    env = os.environ if environ is None else environ
    if env.get("THELIO_CLIENTS_FICHIER"):
        return env["THELIO_CLIENTS_FICHIER"]
    return os.path.join(os.path.expanduser("~"), ".thelio", "clients.txt")


def charger_clients(chemin: str) -> list[str]:
    try:
        with open(chemin, encoding="utf-8-sig") as f:
            noms = [l.strip() for l in f]
    except OSError:
        return []
    return [n for n in noms if n and not n.startswith("#") and len(n) >= 3]


def contient_client(texte: str, clients: list[str]) -> bool:
    t = sans_accents(texte)
    for nom in clients:
        motif = r"(?<![a-z0-9])" + re.escape(sans_accents(nom)) + r"(?![a-z0-9])"
        if re.search(motif, t):
            return True
    return False


# ------------------------------------------------------------- décision

OUTILS_EXTERNES = ("WebFetch", "WebSearch")


def concerne(outil: str) -> bool:
    return outil in OUTILS_EXTERNES or outil.startswith("mcp__")


def analyser(outil: str, entree, clients: list[str]) -> list[str]:
    """Rend la liste triée des types de données sensibles trouvés (vide si rien)."""
    if not concerne(outil):
        return []
    types: set[str] = set()
    for t in textes(entree):
        if clients and contient_client(t, clients):
            types.add("nom de client")
        types |= identifiants(t)
    return sorted(types)


def sortie_hook(outil: str, types: list[str], mode: str) -> Optional[dict]:
    if not types:
        return None
    msg = (
        f"Thélio anonymisation : l'appel {outil} envoie vers l'extérieur ({', '.join(types)}). "
        "À la place : remplacer par des valeurs anonymisées ou des métadonnées."
    )
    if mode == "demander" or (mode == "defaut" and "nom de client" in types):
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "ask",
                                       "permissionDecisionReason": msg}}
    return {"systemMessage": msg}


def main() -> int:
    try:
        evenement = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
        outil = str(evenement.get("tool_name", ""))
        types = analyser(outil, evenement.get("tool_input") or {}, charger_clients(fichier_clients()))
        reglage = os.environ.get("THELIO_ANONYMISATION", "").lower()
        mode = reglage if reglage in ("demander", "alerte") else "defaut"
        sortie = sortie_hook(outil, types, mode)
    except Exception as exc:  # échoue ouvert, volontairement
        sys.stderr.write(f"thelio-socle anonymisation : erreur interne, appel laissé passer ({type(exc).__name__})\n")
        return 0
    if sortie is not None:
        sys.stdout.write(json.dumps(sortie, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
