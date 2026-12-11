"""Règles de la garde Thélio : fonctions pures, sans effet de bord.

Une règle reçoit le nom de l'outil, son entrée et le mode ("dev" ou "client"),
et rend une Decision si l'appel doit être refusé, sinon None.

Chaque refus dit quoi faire à la place. Chaque règle est couverte dans
tests/golden/garde.jsonl par au moins un refus et son jumeau autorisé.

Python stdlib uniquement, compatible 3.10.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass
from typing import Iterable, Optional

# --------------------------------------------------------------------- décision


@dataclass(frozen=True)
class Decision:
    regle: str
    raison: str
    alternative: str

    def message(self) -> str:
        return (
            f"Thélio socle [{self.regle}] : bloqué, {self.raison}. "
            f"À la place : {self.alternative}."
        )


MESSAGES = {
    "G1": ("git reset --hard efface le travail non commité", "git stash, ou git reset --soft"),
    "G2": ("pousser sur une branche protégée (main, master, dev, develop) contourne la MR",
           "pousser une branche de travail et ouvrir une MR"),
    "G3": ("un push forcé peut écraser le travail des autres",
           "git push --force-with-lease, sur ta branche de travail seulement"),
    "G4": ("git clean -f supprime des fichiers non suivis sans retour possible",
           "git clean -n pour lister d'abord, puis supprimer à la main"),
    "F1": ("suppression récursive forcée hors dossiers régénérables",
           "supprimer à la main, ou cibler un dossier régénérable (node_modules, .venv, dist, build...)"),
    "S1": ("DROP détruit un objet de base de données",
           "une migration versionnée, relue en MR"),
    "S2": ("TRUNCATE vide une table sans retour possible",
           "une migration versionnée, relue en MR"),
    "S3": ("DELETE sans WHERE vide toute la table",
           "ajouter une clause WHERE, et vérifier d'abord avec un SELECT"),
    "S4": ("mode lecture seule client : aucune écriture ni DDL",
           "requêter en lecture (SELECT), ou proposer le script au client"),
    "S5": ("mode lecture seule client : outil MCP d'écriture",
           "un outil MCP de lecture, ou proposer l'action au client"),
    "T1": ("terraform apply ou destroy modifie l'infrastructure",
           "terraform plan, puis apply par la CI après revue"),
    "P1": ("action d'écriture sur une cible de production",
           "la même commande en lecture, ou sur une cible de dev"),
    "K1": ("lecture d'un fichier de secrets", "les variables d'environnement, ou le fichier .env.example"),
    "K2": ("un secret en clair dans le contenu",
           "une variable d'environnement ou un coffre de secrets (Key Vault, Secret Manager...)"),
}


def refus(regle: str) -> Decision:
    raison, alternative = MESSAGES[regle]
    return Decision(regle, raison, alternative)


# ------------------------------------------------------------ découpage shell

SEPARATEURS = {";", "&&", "||", "|", "&", "\n", "(", ")"}
PREFIXES_IGNORES = {"sudo", "command", "time", "nohup", "exec", "env"}


def segments(commande: str, posix: bool = True) -> list[list[str]]:
    """Découpe une commande shell en segments de jetons (séparés par ; && || |).

    posix=False pour PowerShell : les antislashs des chemins Windows sont gardés.
    """
    texte = commande.replace("\r\n", "\n")
    try:
        lex = shlex.shlex(texte, posix=posix, punctuation_chars=";&|()")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        lex.commenters = ""
        jetons = list(lex)
    except ValueError:
        jetons = re.split(r"[ \t]+", texte)
    resultat: list[list[str]] = []
    courant: list[str] = []
    for j in jetons:
        morceaux = j.split("\n") if "\n" in j else [j]
        for i, m in enumerate(morceaux):
            if i > 0 and courant:
                resultat.append(courant)
                courant = []
            if m in SEPARATEURS or m == "":
                if courant:
                    resultat.append(courant)
                    courant = []
            else:
                courant.append(m if posix else m.strip("'\""))
    if courant:
        resultat.append(courant)
    return [_nettoyer(s) for s in resultat if _nettoyer(s)]


def _nettoyer(seg: list[str]) -> list[str]:
    i = 0
    while i < len(seg) and (seg[i] in PREFIXES_IGNORES or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[i])):
        i += 1
    return seg[i:]


def programme(seg: list[str]) -> str:
    if not seg:
        return ""
    nom = seg[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    return nom[:-4] if nom.endswith(".exe") else nom


# ---------------------------------------------------------------------- git

BRANCHES_PROTEGEES = {"main", "master", "dev", "develop"}


def _sous_commande_git(seg: list[str]) -> tuple[str, list[str]]:
    i = 1
    while i < len(seg):
        t = seg[i]
        if t in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        return t, seg[i + 1:]
    return "", []


def regle_git(seg: list[str]) -> Optional[Decision]:
    if programme(seg) != "git":
        return None
    sous, args = _sous_commande_git(seg)
    if sous == "reset" and "--hard" in args:
        return refus("G1")
    if sous == "push":
        options = [a for a in args if a.startswith("-")]
        positionnels = [a for a in args if not a.startswith("-")]
        force_simple = "--force" in options or any(
            re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*", o) for o in options
        )
        refspecs = positionnels[1:]
        if any(r.startswith("+") for r in refspecs):
            force_simple = True
        if "--all" in options or "--mirror" in options:
            return refus("G2")
        for r in refspecs:
            dest = r.lstrip("+").split(":")[-1]
            dest = dest[len("refs/heads/"):] if dest.startswith("refs/heads/") else dest
            if dest in BRANCHES_PROTEGEES:
                return refus("G2")
        if force_simple:
            return refus("G3")
    if sous == "clean":
        drapeaux = "".join(a[1:] for a in args if re.fullmatch(r"-[a-zA-Z]+", a))
        if ("f" in drapeaux or "--force" in args) and "n" not in drapeaux and "--dry-run" not in args:
            return refus("G4")
    return None


# ------------------------------------------------------------- fichiers (rm)

REGENERABLES = {
    "node_modules", ".venv", "venv", "dist", "build", "target", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "coverage", ".next",
    ".turbo", ".parcel-cache", "htmlcov", ".dbt", "dbt_packages", "logs",
}


def _regenerable(cible: str) -> bool:
    c = cible.replace("\\", "/").rstrip("/")
    if not c or any(ch in c for ch in "*?$~") or c in (".", ".."):
        return False
    return c.rsplit("/", 1)[-1] in REGENERABLES


def regle_rm(seg: list[str]) -> Optional[Decision]:
    prog = programme(seg)
    if prog == "rm":
        courts = "".join(a[1:] for a in seg[1:] if re.fullmatch(r"-[a-zA-Z]+", a))
        recursif = "r" in courts.lower() or "--recursive" in seg
        force = "f" in courts or "--force" in seg
        cibles = [a for a in seg[1:] if not a.startswith("-")]
    elif prog in ("remove-item", "ri", "del", "rd", "rmdir"):
        bas = [a.lower() for a in seg[1:]]
        recursif = any(a.startswith("-r") for a in bas) or "/s" in bas
        force = any(a.startswith("-fo") for a in bas) or "/q" in bas or prog in ("rd", "rmdir")
        cibles = [a for a in seg[1:] if not a.startswith("-") and not a.startswith("/")]
        if prog in ("rd", "rmdir") and "/s" not in bas:
            return None
    else:
        return None
    if recursif and force and cibles and not all(_regenerable(c) for c in cibles):
        return refus("F1")
    return None


# ---------------------------------------------------------------------- SQL

CLIENTS_SQL = {
    "psql", "mysql", "mariadb", "sqlcmd", "osql", "sqlite3", "duckdb", "snowsql",
    "bq", "beeline", "trino", "presto", "clickhouse-client", "spark-sql",
    "impala-shell", "invoke-sqlcmd", "cqlsh", "isql",
}
CLES_SQL_MCP = ("query", "sql", "statement", "query_text", "sql_query")


def _sans_commentaires(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", sql)


def instructions(sql: str) -> list[str]:
    return [s.strip() for s in _sans_commentaires(sql).split(";") if s.strip()]


RE_DROP = re.compile(
    r"\bDROP\s+(TABLE|SCHEMA|DATABASE|VIEW|MATERIALIZED|INDEX|USER|ROLE|WAREHOUSE|CATALOG|"
    r"FUNCTION|PROCEDURE|SEQUENCE|STAGE|EXTERNAL|COLUMN|PARTITION)\b", re.I)
RE_TRUNCATE = re.compile(r"\bTRUNCATE\b", re.I)
RE_DELETE = re.compile(r"\bDELETE\s+FROM\b", re.I)
RE_WHERE = re.compile(r"\bWHERE\b", re.I)
RE_ECRITURE = re.compile(
    r"\b(INSERT\s+(INTO|OVERWRITE)|UPDATE\s+[\w.\"`\[\]]+\s+SET|MERGE\s+INTO|CREATE\s+|ALTER\s+|"
    r"GRANT\s+|REVOKE\s+|COPY\s+INTO|DELETE\s+FROM|EXEC(UTE)?\s+|CALL\s+|UPSERT\s+|REPLACE\s+INTO|"
    r"DROP\s+|TRUNCATE\b)", re.I)


def analyser_sql(sql: str, mode: str) -> Optional[Decision]:
    for instr in instructions(sql):
        if RE_DROP.search(instr):
            return refus("S1")
        if RE_TRUNCATE.search(instr):
            return refus("S2")
        if RE_DELETE.search(instr) and not RE_WHERE.search(instr):
            return refus("S3")
        if mode == "client" and RE_ECRITURE.search(instr):
            return refus("S4")
    return None


def appelle_client_sql(segs: Iterable[list[str]]) -> bool:
    return any(programme(s) in CLIENTS_SQL for s in segs)


# ---------------------------------------------------------------- terraform


def regle_terraform(seg: list[str]) -> Optional[Decision]:
    if programme(seg) not in ("terraform", "tofu", "terragrunt"):
        return None
    for a in seg[1:]:
        if a.startswith("-"):
            continue
        if a in ("apply", "destroy", "run-all") and not (a == "run-all" and "plan" in seg):
            return refus("T1")
        return None
    return None


# --------------------------------------------------------------- production

RE_PROD = re.compile(r"(?<![a-z0-9])(prod|prd|production)(?![a-z0-9])")
OUTILS_CIBLES = {"kubectl", "oc", "helm", "az", "aws", "gcloud", "dbt", "databricks", "gsutil"}
VERBES_ECRITURE = {
    "apply", "delete", "create", "edit", "patch", "replace", "scale", "rollout", "drain",
    "cordon", "set", "label", "annotate", "install", "upgrade", "uninstall", "rollback",
    "update", "put", "deploy", "remove", "rm", "mv", "cp", "sync", "terminate", "start",
    "stop", "restart", "purge", "run", "build", "seed", "snapshot", "destroy", "import",
}
PREFIXES_ECRITURE = ("delete-", "create-", "update-", "put-", "terminate-", "remove-", "modify-", "start-", "stop-")


def regle_production(seg: list[str], commande_complete: str, mode: str) -> Optional[Decision]:
    texte = " ".join(seg).lower()
    if not RE_PROD.search(texte):
        return None
    prog = programme(seg)
    if prog in OUTILS_CIBLES:
        for t in (x.lower() for x in seg[1:]):
            if t.startswith("-"):
                continue
            if t in VERBES_ECRITURE or t.startswith(PREFIXES_ECRITURE):
                return refus("P1")
    if prog in CLIENTS_SQL:
        for instr in instructions(commande_complete):
            if RE_ECRITURE.search(instr):
                return refus("P1")
    return None


# ------------------------------------------------------------------ secrets

SUFFIXES_ENV_OK = {"example", "sample", "template", "dist", "defaults", "exemple", "modele"}


def fichier_secret(chemin: str) -> bool:
    nom = chemin.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    if nom == ".env" or nom.endswith(".env"):
        return True
    if nom.startswith(".env."):
        return nom.split(".", 2)[2] not in SUFFIXES_ENV_OK
    if nom in {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", ".pgpass", ".netrc", ".git-credentials"}:
        return True
    if nom == "credentials" and "/.aws/" in "/" + chemin.replace("\\", "/"):
        return True
    return nom.endswith((".pem", ".pfx", ".p12", ".jks", ".keystore")) or (
        nom.endswith(".key") and not nom.endswith(".pub.key"))


LECTEURS = {
    "cat", "type", "less", "more", "head", "tail", "bat", "get-content", "gc", "nano", "vim",
    "vi", "code", "cp", "copy", "scp", "base64", "xxd", "strings", "grep", "rg", "findstr",
    "select-string", "sed", "awk", "od", "hexdump", "notepad", "source", ".",
}


def regle_lecture_secret(seg: list[str]) -> Optional[Decision]:
    if programme(seg) in LECTEURS and any(fichier_secret(a) for a in seg[1:] if not a.startswith("-")):
        return refus("K1")
    return None


MOTIFS_SECRETS = [
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{60,}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"AccountKey=[A-Za-z0-9+/=]{60,}"),
    re.compile(r"\bdapi[0-9a-f]{32}\b"),
]
RE_AFFECTATION = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|token|client[_-]?secret)\b"
    r"[\"']?\s*[:=]\s*[\"']([^\"'\s]{8,})[\"']")
RE_FACTICE = re.compile(r"(?i)(exemple|example|changeme|xxx|<|\$\{|\$\(|placeholder|dummy|fake|test|todo|\*\*\*)")


def contient_secret(texte: str) -> bool:
    if any(m.search(texte) for m in MOTIFS_SECRETS):
        return True
    for m in RE_AFFECTATION.finditer(texte):
        if not RE_FACTICE.search(m.group(2)):
            return True
    return False


def textes_ecrits(outil: str, entree: dict) -> list[str]:
    if outil == "Write":
        return [str(entree.get("content", ""))]
    if outil == "Edit":
        return [str(entree.get("new_string", ""))]
    if outil == "MultiEdit":
        return [str(e.get("new_string", "")) for e in entree.get("edits", []) if isinstance(e, dict)]
    if outil == "NotebookEdit":
        return [str(entree.get("new_source", ""))]
    if outil == "apply_patch":
        return [lignes_ajoutees(str(entree.get("command") or entree.get("input") or ""))]
    return []


def lignes_ajoutees(patch: str) -> str:
    """Codex apply_patch : seules les lignes ajoutées (« + ») sont écrites."""
    return "\n".join(l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++"))


# ------------------------------------------------------------------- MCP

RE_MCP_ECRITURE = re.compile(
    r"(^|_)(create|update|delete|insert|write|drop|remove|put|patch|deploy|upsert|alter|set|"
    r"execute|exec|run|publish|refresh|modify|grant|revoke)(_|$)", re.I)


def nom_outil_mcp(outil: str) -> str:
    morceaux = outil.split("__")
    return morceaux[-1] if len(morceaux) >= 3 else outil


# ------------------------------------------------------------- évaluation

OUTILS_SHELL = {"Bash", "PowerShell"}


def evaluer(outil: str, entree: dict, mode: str = "dev") -> Optional[Decision]:
    """Point d'entrée : rend la première Decision de refus, ou None."""
    if not isinstance(entree, dict):
        return None
    if outil in OUTILS_SHELL:
        commande = str(entree.get("command", ""))
        segs = segments(commande, posix=(outil != "PowerShell"))
        for seg in segs:
            for regle in (regle_git, regle_rm, regle_terraform, regle_lecture_secret):
                d = regle(seg)
                if d:
                    return d
            d = regle_production(seg, commande, mode)
            if d:
                return d
        if appelle_client_sql(segs):
            d = analyser_sql(commande, mode)
            if d:
                return d
        if contient_secret(commande):
            return refus("K2")
        return None
    if outil == "Read":
        if fichier_secret(str(entree.get("file_path", ""))):
            return refus("K1")
        return None
    if outil in ("Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch"):
        if any(contient_secret(t) for t in textes_ecrits(outil, entree)):
            return refus("K2")
        return None
    if outil.startswith("mcp__"):
        for cle in CLES_SQL_MCP:
            if isinstance(entree.get(cle), str):
                d = analyser_sql(entree[cle], mode)
                if d:
                    return d
        if mode == "client" and RE_MCP_ECRITURE.search(nom_outil_mcp(outil)):
            return refus("S5")
    return None


def mode_courant(cwd: str, environ: Optional[dict] = None) -> str:
    """Mode lecture seule client : THELIO_MODE=client, ou .claude/thelio.json {"mode": "client"}."""
    env = os.environ if environ is None else environ
    if str(env.get("THELIO_MODE", "")).lower() == "client":
        return "client"
    if cwd:
        chemin = os.path.join(cwd, ".claude", "thelio.json")
        try:
            import json
            with open(chemin, encoding="utf-8-sig") as f:
                if str(json.load(f).get("mode", "")).lower() == "client":
                    return "client"
        except (OSError, ValueError, AttributeError):
            pass
    return "dev"

