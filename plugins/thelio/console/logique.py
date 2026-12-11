"""Logique de la boutique Thélio : catalogue, plan d'installation, fusion des réglages.

Fonctions pures autant que possible, testées dans tests/test_installateur.py.
Le serveur (serveur.py) ne fait qu'appeler ces fonctions.
Python stdlib, compatible 3.10.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from typing import Callable, Optional

MARKETPLACE = "thelio"
PORTEES = ("user", "project", "local")
SOCLE = "thelio-socle"
CONSOLE = "thelio"  # le plugin de la console : déjà là, jamais proposé dans le catalogue

TYPES = {
    "console": "outils",
    "socle": "garde-fous",
    "selection": "outils",
    "pack-mcp": "connecteurs",
    "r-et-d": "r-et-d",
}
LIBELLES_CATEGORIES = {
    "console": "Console", "socle": "Socle", "selection": "Sélection", "pack-cloud": "Cloud",
    "pack-plateforme": "Plateformes", "pack-transformation": "Transformation",
    "pack-bi": "BI", "pack-gouvernance": "Gouvernance", "pack-ia": "IA",
    "pack-sources": "Sources", "pack-mcp": "Connecteurs MCP", "r-et-d": "R&D",
}
RE_ECRIT = re.compile(r"peut écrire|qui peut écrire|peut créer|créer et supprimer|MCP Azure", re.I)
RE_NOM = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
RE_CLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
INTERDITS = set('"&|<>^%!\r\n`')  # sûrs pour un claude.cmd sous Windows
RE_REF = r"(#[A-Za-z0-9._/-]{1,100})?"  # branche ou tag épinglé (« #dev »)
RE_URL = re.compile(r"^https://[A-Za-z0-9.\-]+(/[A-Za-z0-9._~%\-/]*)?" + RE_REF + "$")
RE_GITHUB = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}" + RE_REF + "$")

# Options du socle présentées comme des articles de la boutique
OPTIONS = [
    {"id": "liste-refus", "nom": "Liste de refus", "type": "garde-fous", "recommande": True,
     "description": "32 motifs bloqués par Claude Code avant tout hook (git reset --hard, push sur main, "
                    "push --force, rm -rf /, terraform apply, lecture de .env et de clés). Échoue fermé."},
    {"id": "mode-client", "nom": "Mode lecture seule client", "type": "garde-fous", "recommande": False,
     "description": "La garde refuse toute écriture SQL ou DDL et tout outil MCP d'écriture. "
                    "À cocher pour un dossier de mission chez un client."},
    {"id": "anonymisation-demander", "nom": "Anonymisation : demander confirmation", "type": "garde-fous",
     "recommande": False,
     "description": "Par défaut, un nom de client demande confirmation et les autres identifiants "
                    "alertent sans bloquer. Cochée, Claude Code demande aussi confirmation avant d'envoyer "
                    "un email, un IBAN ou un autre identifiant vers le web ou un MCP."},
]


# ---------------------------------------------------------------- catalogue

def _source_connue(src: dict) -> str:
    """Source telle que Claude Code l'attend, ref comprise : sinon « source doesn't match »."""
    if src.get("source") == "directory":
        return src.get("path", "")
    ref = "#" + src["ref"] if src.get("ref") else ""
    if src.get("source") == "git":
        return src.get("url", "") + ref
    if src.get("source") == "url":
        return src.get("url", "")
    if src.get("source") == "github":
        return src.get("repo", "") + ref if src.get("repo") else ""
    return ""


def trouver_racine(ici: str, explicite: Optional[str], home: str) -> tuple[str, str]:
    """Rend (dossier de la marketplace, source à déclarer). Chaînes vides si introuvable.

    Ordre : --racine, THELIO_MARKETPLACE_DIR, dépôt qui contient ce fichier,
    puis la marketplace « thelio » enregistrée dans Claude Code.
    """
    def est_racine(d):
        return bool(d) and os.path.isfile(os.path.join(d, ".claude-plugin", "marketplace.json"))

    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")
    connue = ""
    try:
        with open(os.path.join(config, "plugins", "known_marketplaces.json"), encoding="utf-8") as f:
            entree = json.load(f).get(MARKETPLACE, {})
        connue = _source_connue(entree.get("source", {}))
        lieu = entree.get("installLocation", "")
    except (OSError, ValueError, AttributeError):
        lieu = ""
    candidats = [explicite, os.environ.get("THELIO_MARKETPLACE_DIR"),
                 os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(ici)))), lieu]
    for c in candidats:
        if est_racine(c):
            racine = os.path.abspath(c)
            return racine, connue or racine
    return "", connue


def _lire_json(chemin: str) -> dict:
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def _editeur(description: str, local: bool) -> str:
    tete = description.split(".", 1)[0].strip()
    if not local and 0 < len(tete) <= 20 and " " not in tete.strip():
        return tete
    return "Thélio" if local else ""


def composants(dossier: str) -> dict:
    """Ce que contient un plugin local : skills, commandes, agents, hooks, serveurs MCP."""
    res = {"skills": [], "commandes": [], "agents": [], "hooks": [], "mcp": []}
    sk = os.path.join(dossier, "skills")
    if os.path.isdir(sk):
        res["skills"] = sorted(d for d in os.listdir(sk) if os.path.isfile(os.path.join(sk, d, "SKILL.md")))
    for cle, sous in (("commandes", "commands"), ("agents", "agents")):
        d = os.path.join(dossier, sous)
        if os.path.isdir(d):
            res[cle] = sorted(f[:-3] for f in os.listdir(d) if f.endswith(".md"))
    hj = os.path.join(dossier, "hooks", "hooks.json")
    if os.path.isfile(hj):
        res["hooks"] = sorted(_lire_json(hj).get("hooks", {}).keys())
    pj = os.path.join(dossier, ".claude-plugin", "plugin.json")
    if os.path.isfile(pj):
        res["mcp"] = sorted(_lire_json(pj).get("mcpServers", {}).keys())
    mj = os.path.join(dossier, ".mcp.json")
    if os.path.isfile(mj):
        res["mcp"] = sorted(set(res["mcp"]) | set(_lire_json(mj).get("mcpServers", {}).keys()))
    return res


def charger_catalogue(racine: str) -> list[dict]:
    m = _lire_json(os.path.join(racine, ".claude-plugin", "marketplace.json"))
    articles = []
    for p in m["plugins"]:
        src = p["source"]
        local = isinstance(src, str)
        cat = p.get("category", "")
        desc = p.get("description", "")
        a = {
            "id": p["name"], "nom": p["name"], "version": p.get("version", ""),
            "categorie": cat, "categorie_libelle": LIBELLES_CATEGORIES.get(cat, cat),
            "type": TYPES.get(cat, "skills"), "description": desc,
            "actif_defaut": bool(p.get("defaultEnabled", True)),
            "impose": p["name"] == CONSOLE, "local": local,
            "editeur": _editeur(desc, local),
            "ecrit": bool(RE_ECRIT.search(desc)),
            "source": src if local else re.sub(r"^https://github.com/|\.git$", "", src.get("url", ""))
            + (" / " + src["path"] if src.get("path") else ""),
            "sha": None if local else src.get("sha", ""),
            "composants": None, "config": [],
        }
        if a["editeur"] and desc.startswith(a["editeur"] + ". "):
            a["description"] = desc[len(a["editeur"]) + 2:]
        if p["name"] == "security-guidance":
            a["type"] = "garde-fous"
        if local:
            dossier = os.path.normpath(os.path.join(racine, src))
            a["composants"] = composants(dossier)
            pj = os.path.join(dossier, ".claude-plugin", "plugin.json")
            if os.path.isfile(pj):
                for cle, c in _lire_json(pj).get("userConfig", {}).items():
                    a["config"].append({"cle": cle, "titre": c.get("title", cle),
                                        "description": c.get("description", ""),
                                        "sensible": bool(c.get("sensitive"))})
        articles.append(a)
    return articles


# --------------------------------------------------------------- réglages

def fichier_reglages(portee: str, dossier: Optional[str], home: str) -> str:
    if portee == "user":
        return os.path.join(home, ".claude", "settings.json")
    nom = "settings.json" if portee == "project" else "settings.local.json"
    return os.path.join(dossier or "", ".claude", nom)


def fusionner(existant: dict, ajout: dict) -> dict:
    """Fusion profonde sans perte : dictionnaires fusionnés, listes réunies sans doublon."""
    res = json.loads(json.dumps(existant))
    for cle, val in ajout.items():
        if isinstance(val, dict) and isinstance(res.get(cle), dict):
            res[cle] = fusionner(res[cle], val)
        elif isinstance(val, list) and isinstance(res.get(cle), list):
            res[cle] = res[cle] + [v for v in val if v not in res[cle]]
        else:
            res[cle] = json.loads(json.dumps(val))
    return res


def lire_reglages(chemin: str) -> dict:
    if not os.path.exists(chemin):
        return {}
    with open(chemin, encoding="utf-8-sig") as f:
        texte = f.read().strip()
    return json.loads(texte) if texte else {}


def ecrire_fusion(chemin: str, ajout: dict) -> str:
    """Fusionne ajout dans le fichier JSON, après une copie .bak. Rend un message."""
    try:
        actuel = lire_reglages(chemin)
    except ValueError:
        raise ValueError(f"{chemin} n'est pas un JSON valide : rien n'est modifié")
    nouveau = fusionner(actuel, ajout)
    if nouveau == actuel:
        return "déjà à jour"
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    sauvegarde = ""
    if os.path.exists(chemin):
        shutil.copy2(chemin, chemin + ".bak")
        sauvegarde = ", copie .bak"
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(nouveau, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return "écrit" + sauvegarde


# ------------------------------------------------- corrections de la console

def appliquer_ops(donnees: dict, ops: list[dict]) -> dict:
    """Rend une copie de donnees avec les opérations jouées dans l'ordre (fonction pure).

    Opérations : fusion (ajout), ajouter_liste et retirer_liste (chemin, valeur),
    retirer_cle (chemin), retirer_hook (evenement, commande).
    """
    res = json.loads(json.dumps(donnees))
    for op in ops:
        nature = op.get("op")
        if nature == "fusion":
            res = fusionner(res, op["ajout"])
            continue
        if nature == "retirer_hook":
            hooks = res.get("hooks") or {}
            groupes = []
            for g in hooks.get(op["evenement"]) or []:
                if isinstance(g, dict):
                    garde = [h for h in g.get("hooks") or []
                             if str(h.get("command") or h.get("url") or h.get("type") or "") != op["commande"]]
                    if garde:
                        groupes.append({**g, "hooks": garde})
                else:
                    groupes.append(g)
            if groupes:
                hooks[op["evenement"]] = groupes
            else:
                hooks.pop(op["evenement"], None)
            if hooks:
                res["hooks"] = hooks
            else:
                res.pop("hooks", None)
            continue
        chemin = list(op.get("chemin") or [])
        if not chemin:
            raise ValueError("opération sans chemin")
        parent = res
        for cle in chemin[:-1]:
            if not isinstance(parent.get(cle), dict):
                if nature == "ajouter_liste":
                    parent[cle] = {}
                else:
                    parent = None
                    break
            parent = parent[cle]
        if parent is None:
            continue
        cle = chemin[-1]
        if nature == "ajouter_liste":
            liste = parent.get(cle) if isinstance(parent.get(cle), list) else []
            if op["valeur"] not in liste:
                liste = liste + [op["valeur"]]
            parent[cle] = liste
        elif nature == "retirer_liste":
            if isinstance(parent.get(cle), list):
                parent[cle] = [v for v in parent[cle] if v != op["valeur"]]
        elif nature == "retirer_cle":
            parent.pop(cle, None)
        else:
            raise ValueError(f"opération inconnue : {nature}")
    return res


def texte_json(donnees: dict) -> str:
    return json.dumps(donnees, ensure_ascii=False, indent=2) + "\n"


def apercu_fichier(chemin: str, ops: list[dict], nom: str = "") -> dict:
    """Diff réel d'un fichier de réglages après les opérations, sans rien écrire."""
    import difflib
    avant_texte = ""
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8-sig") as f:
            avant_texte = f.read()
    try:
        avant = json.loads(avant_texte) if avant_texte.strip() else {}
    except ValueError:
        return {"fichier": chemin, "erreur": "JSON invalide : rien ne sera modifié", "diff": []}
    apres_texte = texte_json(appliquer_ops(avant, ops))
    if avant_texte.strip() and json.loads(avant_texte) == json.loads(apres_texte):
        return {"fichier": chemin, "diff": [], "inchange": True}
    diff = list(difflib.unified_diff(avant_texte.splitlines(), apres_texte.splitlines(),
                                     "avant", "après", lineterm="", n=2))[2:]
    return {"fichier": chemin, "nouveau": not os.path.exists(chemin), "diff": diff}


def ecrire_ops(chemin: str, ops: list[dict]) -> str:
    """Joue les opérations dans le fichier, après une copie .bak. Rend un message."""
    try:
        actuel = lire_reglages(chemin)
    except ValueError:
        raise ValueError(f"{chemin} n'est pas un JSON valide : rien n'est modifié")
    nouveau = appliquer_ops(actuel, ops)
    if nouveau == actuel and os.path.exists(chemin):
        return "déjà à jour"
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    sauvegarde = ""
    if os.path.exists(chemin):
        if _dans_un_depot(chemin):
            # dans un dépôt Git, pas de .bak à côté : il finirait dans un commit
            import time
            dest = os.path.join(os.path.expanduser("~"), ".thelio", "sauvegardes", time.strftime("%Y%m%d-%H%M%S"))
            os.makedirs(dest, exist_ok=True)
            base = os.path.join(dest, os.path.basename(chemin) + ".bak")
            dest, n = base, 1
            while os.path.exists(dest):  # deux lots dans la même seconde : on garde les deux copies
                n += 1
                dest = f"{base}.{n}"
            shutil.copy2(chemin, dest)
            sauvegarde = ", copie .bak dans " + dest
        else:
            shutil.copy2(chemin, chemin + ".bak")
            sauvegarde = ", copie .bak"
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte_json(nouveau))
    return "écrit" + sauvegarde


def _dans_un_depot(chemin: str) -> bool:
    d = os.path.dirname(os.path.abspath(chemin))
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return True
        parent = os.path.dirname(d)
        if parent == d:
            return False
        d = parent


# ------------------------------------------------------------- validation

def _sur(texte: str) -> bool:
    return not (set(texte) & INTERDITS)


def valider(choix: dict, catalogue: list[dict]) -> list[str]:
    err = []
    noms = {a["id"]: a for a in catalogue}
    portee = choix.get("portee")
    if portee not in PORTEES:
        err.append("portée inconnue")
    dossier = choix.get("dossier") or ""
    if portee in ("project", "local"):
        if not dossier or not os.path.isabs(dossier) or not os.path.isdir(dossier):
            err.append("dossier introuvable : donner un chemin absolu existant")
        elif not _sur(dossier):
            err.append("le chemin du dossier contient un caractère non pris en charge")
    for n in choix.get("plugins", []):
        if not RE_NOM.match(n) or n not in noms:
            err.append(f"plugin inconnu : {n}")
    for o in choix.get("options", []):
        if o not in {x["id"] for x in OPTIONS}:
            err.append(f"option inconnue : {o}")
    src = choix.get("source") or ""
    if not src:
        err.append("source de la marketplace manquante")
    elif src.startswith("https://"):
        if not RE_URL.match(src):
            err.append("URL de marketplace non prise en charge")
    elif RE_GITHUB.match(src) and not os.path.isabs(src):
        pass
    elif not (os.path.isabs(src) and os.path.isdir(src) and _sur(src)):
        err.append("source de la marketplace : dossier introuvable")
    for nom, valeurs in (choix.get("config") or {}).items():
        a = noms.get(nom)
        cles = {c["cle"]: c for c in (a or {}).get("config", [])}
        for cle, v in valeurs.items():
            if cle not in cles or not RE_CLE.match(cle):
                err.append(f"{nom} : option inconnue {cle}")
            elif cles[cle]["sensible"]:
                err.append(f"{nom} : {cle} est un secret, à saisir dans Claude Code")
            elif not _sur(str(v)) or len(str(v)) > 300:
                err.append(f"{nom} : valeur refusée pour {cle}")
    return err


# ------------------------------------------------------------------- plan

# première version de Claude Code qui offre « plugin configure --values-stdin »
VERSION_CONFIGURE = (2, 1, 285)


def version_tuple(texte: str) -> tuple[int, int, int]:
    """Premier motif chiffres.chiffres.chiffres du texte, (0, 0, 0) sinon."""
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", texte or "")
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def plan(choix: dict, catalogue: list[dict], racine: str, home: str,
         version: tuple[int, int, int] = VERSION_CONFIGURE) -> list[dict]:
    """Liste ordonnée d'actions. Aucune n'est exécutée ici."""
    portee = choix["portee"]
    dossier = choix.get("dossier") if portee != "user" else None
    cwd = dossier or home
    options = set(choix.get("options", []))
    plugins = list(dict.fromkeys(choix.get("plugins", [])))  # le socle n'est plus imposé
    actions = [{
        "type": "commande", "libelle": "Ajouter la marketplace thelio",
        # sans --json : l'option n'existe qu'à partir de Claude Code 2.1.287
        "args": ["plugin", "marketplace", "add", choix["source"], "--scope", portee], "cwd": cwd,
        "bloquant": True,
    }]
    par_nom = {a["id"]: a for a in catalogue}
    for n in plugins:
        pid = f"{n}@{MARKETPLACE}"
        valeurs = {k: str(v).strip() for k, v in (choix.get("config") or {}).get(n, {}).items() if str(v).strip()}
        installer = ["plugin", "install", pid, "--scope", portee, "--json"]
        if valeurs and version < VERSION_CONFIGURE:
            # Claude Code trop ancien pour « plugin configure » : config passée à l'installation
            for k in sorted(valeurs):
                installer += ["--config", f"{k}={valeurs[k]}"]
        actions.append({"type": "commande", "libelle": f"Installer {n}", "cwd": cwd, "args": installer,
                        "id": f"installer:{n}"})
        if not par_nom[n]["actif_defaut"]:
            # désactivé par défaut dans le catalogue, mais choisi explicitement ; avant configure,
            # qui ne voit que les plugins chargés
            actions.append({"type": "commande", "libelle": f"Activer {n}", "cwd": cwd, "tolere": "already_in_goal_state",
                            "args": ["plugin", "enable", pid, "--scope", portee, "--json"], "depend": f"installer:{n}"})
        if valeurs and version >= VERSION_CONFIGURE:
            # valeurs passées sur l'entrée standard, jamais sur la ligne de commande
            actions.append({"type": "commande", "libelle": f"Configurer {n}", "cwd": cwd,
                            "args": ["plugin", "configure", pid, "--values-stdin", "--json"],
                            "entree": json.dumps(valeurs, ensure_ascii=False), "depend": f"installer:{n}",
                            "aide": "À finir dans Claude Code : ouvre le dossier, accepte la confiance, puis /plugin et Configure."})
    cible = fichier_reglages(portee, dossier, home)
    ajout: dict = {}
    if "liste-refus" in options:
        chemin = os.path.join(racine, "plugins", SOCLE, "config", "liste-refus.json")
        ajout["permissions"] = {"deny": _lire_json(chemin)["permissions"]["deny"]}
    env = {}
    if "anonymisation-demander" in options:
        env["THELIO_ANONYMISATION"] = "demander"
    if "mode-client" in options and portee == "user":
        env["THELIO_MODE"] = "client"
    if env:
        ajout["env"] = env
    if ajout:
        actions.append({"type": "fusion", "libelle": "Écrire les garde-fous dans les réglages",
                        "fichier": cible, "ajout": ajout})
    if "mode-client" in options and portee != "user":
        actions.append({"type": "fusion", "libelle": "Activer le mode lecture seule client",
                        "fichier": os.path.join(dossier, ".claude", "thelio.json"), "ajout": {"mode": "client"}})
    return actions


# -------------------------------------------------------------- exécution

def lire_resultat(sortie: str) -> Optional[dict]:
    try:
        obj = json.loads(sortie)
        if isinstance(obj, dict):
            return obj
    except ValueError:
        pass
    for ligne in reversed([l for l in sortie.strip().splitlines() if l.strip()]):
        try:
            obj = json.loads(ligne)
            return obj if isinstance(obj, dict) else None
        except ValueError:
            continue
    return None


def mettre_de_cote(chemin: str, home: str) -> str:
    """Déplace un fichier ou dossier dans ~/.thelio/corbeille/<date>/ ; rien n'est effacé."""
    import shutil
    import time
    if not os.path.exists(chemin):
        raise FileNotFoundError(f"introuvable : {chemin}")
    dest_dir = os.path.join(home, ".thelio", "corbeille", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, os.path.basename(os.path.normpath(chemin)))
    n = 1
    while os.path.exists(dest):
        n += 1
        dest = os.path.join(dest_dir, f"{os.path.basename(os.path.normpath(chemin))}-{n}")
    shutil.move(chemin, dest)
    return "mis de côté dans " + dest


def copier(source: str, cible: str) -> str:
    """Copie un fichier ou un dossier vers le dépôt ; ne remplace jamais ce qui existe."""
    import shutil
    if not os.path.exists(source):
        raise FileNotFoundError(f"introuvable : {source}")
    if os.path.exists(cible):
        raise FileExistsError(f"existe déjà, rien n'est remplacé : {cible}")
    os.makedirs(os.path.dirname(cible), exist_ok=True)
    if os.path.isdir(source):
        shutil.copytree(source, cible)
    else:
        shutil.copy2(source, cible)
    return "copié dans " + cible


def executer(actions: list[dict], lancer: Callable[..., tuple[int, str, str]],
             rapport: Callable[[int, dict], None] = lambda i, r: None) -> list[dict]:
    """Exécute le plan dans l'ordre. S'arrête après l'échec d'une action « bloquant »
    (par défaut la première commande : l'ajout de la marketplace).

    Une action qui dépend d'une autre (« depend ») n'est pas lancée si celle-ci a
    échoué : on n'active ni ne configure un plugin dont l'installation a échoué.
    """
    resultats = []
    echecs: dict[str, str] = {}
    for i, a in enumerate(actions):
        r = {"libelle": a["libelle"], "ok": False, "message": ""}
        if a.get("depend") in echecs:
            r["message"] = f"non lancé : « {echecs[a['depend']]} » a échoué"
            r["non_lance"] = True
            resultats.append(r)
            rapport(i, r)
            if a.get("id"):
                echecs[a["id"]] = a["libelle"]
            continue
        try:
            if a["type"] == "commande":
                code, out, err = lancer(a["args"], a["cwd"], a.get("entree"))
                res = lire_resultat(out)
                r["ok"] = code == 0 and (res is None or res.get("outcome") != "failed")
                if res and a.get("tolere") and res.get("failureCode") == a["tolere"]:
                    r["ok"] = True
                if res is not None:
                    r["message"] = res.get("message") or ("fait" if r["ok"] else json.dumps(res, ensure_ascii=False)[:300])
                else:
                    r["message"] = (out.strip().splitlines() or [""])[-1] or err.strip()[-300:]
                    if not r["ok"] and err.strip() and err.strip()[-300:] not in r["message"]:
                        r["message"] = (r["message"] + " " + err.strip()[-300:]).strip()
                if not r["ok"] and a.get("aide"):
                    r["message"] += " " + a["aide"]
                if not r["ok"] and a.get("facultatif"):
                    # étape de nettoyage : son échec ne défait pas le changement principal, on le dit
                    r["ok"] = True
                    r["message"] = "étape facultative non faite, sans conséquence : " + r["message"]
            elif a["type"] == "edition":
                r["message"] = ecrire_ops(a["fichier"], a["ops"]) + " : " + a["fichier"]
                r["ok"] = True
            elif a["type"] == "corbeille":
                r["message"] = mettre_de_cote(a["chemin"], a["home"])
                r["ok"] = True
            elif a["type"] == "copier":
                r["message"] = copier(a["source"], a["cible"])
                r["ok"] = True
            else:
                r["message"] = ecrire_fusion(a["fichier"], a["ajout"]) + " : " + a["fichier"]
                r["ok"] = True
        except Exception as exc:  # noqa: BLE001  on rapporte, on ne masque pas
            r["message"] = str(exc)
        resultats.append(r)
        rapport(i, r)
        if not r["ok"] and a.get("id"):
            echecs[a["id"]] = a["libelle"]
        if not r["ok"] and a.get("bloquant", i == 0 and a["type"] == "commande"):
            for j, b in enumerate(actions[i + 1:], start=i + 1):
                rb = {"libelle": b["libelle"], "ok": False, "message": "non lancé", "non_lance": True}
                resultats.append(rb)
                rapport(j, rb)
            break
    return resultats
