"""Inventaire de la console Thélio : ce qui s'applique à Claude Code sur un référentiel.

Lecture seule. On lit les réglages de l'IT, du poste, du dépôt et ceux qui ne
sont que pour soi dans un dossier, puis on range chaque élément dans une des
quatre couches du schéma (socle, outils, connecteurs, réglages). Chaque point
à vérifier porte ses preuves (fichier, règle, portée) et les corrections
possibles, décrites comme des opérations que logique.appliquer_ops sait jouer.

Aucune valeur de variable d'environnement ni de secret n'est rendue : seulement
des noms de clés, des chemins et des types. Python stdlib, compatible 3.10.
"""

from __future__ import annotations

import json
import os
import re
from typing import Optional

MARKETPLACE = "thelio"
SOCLE = "thelio-socle"
COUCHES = ("socle", "outils", "conn", "ref")
# Autorisations qui ouvrent toutes les commandes sans confirmation
ALLOW_LARGES = {"Bash", "Bash(*)", "Bash(:*)", "Bash(*:*)", "PowerShell", "PowerShell(*)", "*"}
# Connecteurs qui, d'après leur nom ou leur commande, peuvent écrire dans une base ou un cloud
RE_ECRIT = re.compile(r"snowflake|postgres|mysql|mssql|sql[-_ ]?server|oracle|bigquery|databricks|redshift"
                      r"|synapse|azure|collibra|confluent|mongo|supabase|dbt-cloud|fabric", re.I)
PORTEE_DE = {"poste": "poste", "depot": "depot", "local": "local"}
LIB_GROUPE = {"moi": "Pour moi", "equipe": "Pour l'équipe", "pc": "Tout le PC"}


def _dict(v) -> dict:
    return v if isinstance(v, dict) else {}


def _liste(v) -> list:
    return v if isinstance(v, list) else []


def _grp(groupe: str, c: dict) -> dict:
    c["groupe"] = groupe
    return c


def meme_dossier(a: Optional[str], b: Optional[str]) -> bool:
    if not a or not b:
        return False
    n = lambda x: os.path.normcase(os.path.normpath(os.path.realpath(x)))  # noqa: E731
    return n(a) == n(b)


def pour_ce_dossier(installes: list[dict], dossier: Optional[str]) -> list[dict]:
    """Installations qui s'appliquent ici : celles du PC, et celles de ce dossier seulement.
    Une installation « projet » ou « pour moi » faite dans un autre dossier ne compte pas."""
    res = []
    for p in installes:
        if p.get("scope") in ("project", "local"):
            if not dossier or (p.get("projectPath") and not meme_dossier(p["projectPath"], dossier)):
                continue
        res.append(p)
    return res


def _json(chemin: str) -> Optional[dict]:
    """Contenu JSON d'un fichier, None s'il manque, {"_erreur": ...} s'il est illisible."""
    if not chemin or not os.path.isfile(chemin):
        return None
    try:
        with open(chemin, encoding="utf-8-sig") as f:
            texte = f.read().strip()
        obj = json.loads(texte) if texte else {}
        return obj if isinstance(obj, dict) else {"_erreur": "pas un objet JSON"}
    except (OSError, ValueError) as exc:
        return {"_erreur": str(exc)[:200]}


def _taille(chemin: str) -> str:
    n = os.path.getsize(chemin)
    return f"{n} o" if n < 1024 else f"{round(n / 1024, 1)} Ko".replace(".", ",")


def _lignes(chemin: str) -> int:
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


def _frontmatter(chemin: str) -> dict:
    """Clés simples de l'en-tête YAML d'un fichier .md (nom, description, tools)."""
    res = {}
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            texte = f.read(4000)
    except OSError:
        return res
    m = re.match(r"^---\s*\n(.*?)\n---", texte, re.S)
    if m:
        for ligne in m.group(1).splitlines():
            if ":" in ligne and not ligne.startswith((" ", "\t")):
                k, v = ligne.split(":", 1)
                res[k.strip()] = v.strip().strip("\"'")
    return res


def version_tuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(v or ""))[:3])


def nature(dossier: Optional[str]) -> str:
    if not dossier:
        return "poste"
    return "git" if os.path.exists(os.path.join(dossier, ".git")) else "local"


def detecter(dossier: Optional[str]) -> dict:
    """Contrôle léger d'un référentiel, pour la fenêtre d'ouverture."""
    if not dossier:
        return {"ok": True, "nature": "poste", "titre": "Tout le PC",
                "message": "Tes réglages personnels, qui s'appliquent à tous tes dossiers."}
    if not os.path.isabs(dossier):
        return {"ok": False, "message": "Donne un chemin complet, par exemple C:\\Users\\toi\\missions\\projet."}
    if not os.path.isdir(dossier):
        return {"ok": False, "message": "Ce dossier n'existe pas sur ton poste."}
    if nature(dossier) == "git":
        g = git_info(dossier)
        return {"ok": True, "nature": "git", "titre": "Dossier versionné",
                "message": "Dépôt Git détecté" + (f" (branche {g['branche']})" if g.get("branche") else "") + "."}
    return {"ok": True, "nature": "local", "titre": "Dossier local",
            "message": "Dossier non versionné : les réglages resteront pour toi."}


def git_info(dossier: str) -> dict:
    res = {}
    tete = os.path.join(dossier, ".git", "HEAD")
    try:
        with open(tete, encoding="utf-8") as f:
            ref = f.read().strip()
        res["branche"] = ref.rsplit("/", 1)[-1] if ref.startswith("ref:") else ref[:8]
    except OSError:
        pass
    try:
        with open(os.path.join(dossier, ".git", "config"), encoding="utf-8") as f:
            m = re.search(r"url\s*=\s*(\S+)", f.read())
        if m:
            hote = re.sub(r"^[a-z+]+://([^@/]*@)?|^[^@]+@", "", m.group(1)).split("/")[0].split(":")[0]
            res["remote"] = hote
    except OSError:
        pass
    return res


# ------------------------------------------------------------------ sources

def sources(dossier: Optional[str], home: str, gere: Optional[str], config_dir: Optional[str] = None) -> dict:
    """Chemins de tous les fichiers lus, par rôle."""
    cfg = config_dir or os.path.join(home, ".claude")
    s = {"it": gere or "", "poste": os.path.join(cfg, "settings.json"),
         "poste_claude": os.path.join(home, ".claude.json"), "poste_md": os.path.join(cfg, "CLAUDE.md"),
         "poste_dir": cfg}
    if dossier:
        s.update({"depot": os.path.join(dossier, ".claude", "settings.json"),
                  "local": os.path.join(dossier, ".claude", "settings.local.json"),
                  "mcp": os.path.join(dossier, ".mcp.json"),
                  "thelio": os.path.join(dossier, ".claude", "thelio.json"),
                  "depot_md": os.path.join(dossier, "CLAUDE.md"),
                  "depot_md2": os.path.join(dossier, ".claude", "CLAUDE.md"),
                  "local_md": os.path.join(dossier, "CLAUDE.local.md"),
                  "depot_dir": os.path.join(dossier, ".claude")})
    return s


def portee_fichier(origine: str, nat: str) -> str:
    """Portée d'un changement écrit dans le fichier d'une origine donnée."""
    if origine == "poste":
        return "poste"
    if origine == "depot":
        return "depot" if nat == "git" else "local"
    return "local"


# ------------------------------------------------------------------ scan

def scanner(dossier: Optional[str], home: str, installes: list[dict], catalogue: list[dict],
            refus: list[str], gere: Optional[str] = None, config_dir: Optional[str] = None,
            propositions: bool = False) -> dict:
    """Inventaire en lecture seule. Sans `propositions` (défaut, décision du 11/12), la console
    ne suggère rien : ni point à vérifier, ni correction, ni mise à jour ; seulement les faits."""
    nat = nature(dossier)
    src = sources(dossier, home, gere, config_dir)
    tous_installes = installes
    installes = pour_ce_dossier(installes, dossier)
    lus: list[dict] = []

    def lire(role: str, libelle: str) -> Optional[dict]:
        chemin = src.get(role, "")
        d = _json(chemin)
        if chemin:
            lus.append({"role": role, "libelle": libelle, "chemin": chemin, "present": d is not None,
                        "erreur": (d or {}).get("_erreur", "")})
        return None if d is None or "_erreur" in d else d

    R = {"it": lire("it", "Règles de l'IT") if gere else None,
         "poste": lire("poste", "Réglages du poste")}
    if dossier:
        R["depot"] = lire("depot", "Réglages du dépôt")
        R["local"] = lire("local", "Réglages pour toi")
    claude_json = _json(src["poste_claude"]) or {}
    if "_erreur" in claude_json:
        claude_json = {}
    mcp_json = lire("mcp", "Connecteurs du dépôt") if dossier else None
    thelio = lire("thelio", "Mode client") if dossier else None

    elements: list[dict] = []
    par_cat = {a["id"]: a for a in catalogue}

    def ajouter(**e):
        e.setdefault("etat", "info")
        e.setdefault("preuves", [])
        e.setdefault("corrections", [])
        elements.append(e)
        return e

    def fichier(origine: str) -> str:
        return src.get(origine, "")

    def court(chemin: str) -> str:
        """Chemin lisible : relatif au dossier d'abord (souvent sous le profil), puis ~."""
        c = os.path.normcase(os.path.normpath(chemin))
        for base, prefixe in ((dossier, ""), (home, "~")):
            if not base:
                continue
            b = os.path.normcase(os.path.normpath(base))
            if c == b or c.startswith(b.rstrip("\\/") + os.sep):
                reste = os.path.normpath(chemin)[len(os.path.normpath(base)):].lstrip("\\/")
                if prefixe:
                    return prefixe + os.sep + reste if reste else prefixe
                return reste or "."
        return chemin

    def correction(cid, libelle, origine, op, effet, fx, cible=None):
        f = cible or fichier(origine)
        return {"id": cid, "libelle": libelle, "portee": portee_fichier(origine, nat), "fichier": f,
                "fichier_court": court(f), "op": op, "effet": effet, "fx": fx}

    def mise_de_cote(eid, nom, origine, chemin):
        """Retirer un fichier ou dossier : déplacé dans ~/.thelio/corbeille, jamais effacé."""
        return {"id": "corbeille:" + eid, "libelle": "Mettre de côté" + (" (retire pour l'équipe)" if origine == "depot" else ""),
                "portee": portee_fichier(origine, nat), "fichier": chemin, "fichier_court": court(chemin),
                "op": {"op": "corbeille", "chemin": chemin},
                "effet": f"{nom} n'est plus chargé ; il est déplacé dans ~/.thelio/corbeille, à remettre en place à la main si besoin"
                         + (" (suppression à pousser en MR)" if origine == "depot" else ""),
                "fx": [{"element": eid, "type": "ret", "lab": "- " + nom}]}

    couches_lues = [(o, R.get(o)) for o in ("it", "poste", "depot", "local") if R.get(o) is not None]

    # ---------------- mode client
    env_mode = next((o for o, d in couches_lues if str((d.get("env") or {}).get("THELIO_MODE", "")).lower() == "client"), None)
    mode_client = bool(thelio and thelio.get("mode") == "client") or bool(env_mode)
    mode_preuve = (court(src["thelio"]) if thelio and thelio.get("mode") == "client"
                   else f"env THELIO_MODE dans {court(fichier(env_mode))}" if env_mode else "Absent")

    def corr_mode():
        if nat == "poste":
            return correction("mode-client", "Activer la lecture seule client", "poste",
                              {"op": "fusion", "ajout": {"env": {"THELIO_MODE": "client"}}},
                              "Les connecteurs qui écrivent sont bloqués par le socle, dans tous tes dossiers",
                              [{"couche": "socle", "lab": "Lecture seule prévue"}])
        return correction("mode-client", "Activer la lecture seule client", "depot",
                          {"op": "fusion", "ajout": {"mode": "client"}},
                          "Les connecteurs qui écrivent sont bloqués par le socle dans ce dossier",
                          [{"couche": "socle", "lab": "Lecture seule prévue"}], cible=src["thelio"])

    # ---------------- socle
    socle_inst = next((p for p in installes if p.get("id", "").startswith(SOCLE + "@")), None)
    socle_cat = par_cat.get(SOCLE, {})
    if socle_inst:
        v, vc = socle_inst.get("version", ""), socle_cat.get("version", "")
        e = ajouter(id="socle", couche="socle", cat="Garde-fous", origine=_origine_scope(socle_inst.get("scope")),
                    nom=f"Socle Thélio {v}", titre=f"Socle Thélio {v}", sous="Plugin de garde-fous",
                    etat="ok", preuves=[["Installé depuis", "marketplace thelio", ""],
                                        ["Portée", _libelle_scope(socle_inst.get("scope")), ""],
                                        ["Activé", "Oui" if socle_inst.get("enabled") else "Non",
                                         "" if socle_inst.get("enabled") else "warn"]])
        if vc and version_tuple(vc) > version_tuple(v):
            e.update(etat="maj", av=[v, "Version installée"], ap=[vc, "Dernière version de la marketplace"])
            e["preuves"].append(["Dernière version", vc, "ok"])
            e["corrections"].append(correction("maj:" + SOCLE, f"Mettre le socle à jour en {vc}", e["origine"],
                                               {"op": "commande", "args": ["plugin", "update", f"{SOCLE}@{MARKETPLACE}"]},
                                               "Les dernières protections du socle, après redémarrage de Claude Code",
                                               [{"couche": "socle", "lab": f"Socle {vc}"}]))
        if not socle_inst.get("enabled"):
            e["etat"] = "warn"
            e["rang"] = 1
            e["titre"] = "Le socle est désactivé"
    else:
        ajouter(id="socle", couche="socle", cat="Garde-fous", origine="poste", nom="Socle Thélio",
                titre="Socle Thélio non détecté", sous="Plugin de garde-fous", absent=True,
                preuves=[["Cherché avec", "claude plugin list", "mono"], ["Résultat", "Pas dans la liste", ""]])

    # ---------------- liste de refus
    deny = {r for _, d in couches_lues for r in ((d.get("permissions") or {}).get("deny") or [])}
    n = len(deny & set(refus))
    cherche = ", ".join(court(fichier(o)) for o, _ in couches_lues) or "aucun fichier"
    e = ajouter(id="refus", couche="socle", cat="Autorisations", origine="poste", nom="Liste de refus Thélio",
                titre=f"{n} interdits Thélio sur {len(refus)}" if n else "Rien n'est interdit d'office",
                sous="Autorisations", etat="ok" if n == len(refus) else "warn", rang=4, absent=n == 0,
                preuves=[["Cherché dans", cherche, "mono"], ["Interdits Thélio trouvés", f"{n} sur {len(refus)}",
                                                                   "ok" if n == len(refus) else "warn"]])
    if n < len(refus):
        # Par défaut, le projet : le PC entier n'est touché que sur choix explicite (décision du 11/12).
        cible = "depot" if dossier else "poste"
        e["origine"] = cible
        e.update(av=[f"{n} interdits" if n else "Rien d'interdit d'office", "Les commandes dangereuses ne passent que par la garde"],
                 ap=[f"{len(refus)} interdits", "Refusés par Claude Code avant même la garde"],
                 enc=(["S'applique à ce projet seulement.", "Pour tout le PC, choisis-le explicitement."] if dossier
                      else ["S'applique à tout ton poste.", "Ce lot sera séparé de ceux du dépôt."]))
        op_refus = {"op": "fusion", "ajout": {"permissions": {"deny": list(refus)}}}
        e["corrections"].append(correction("refus", f"Ajouter les {len(refus) - n} interdits à ce projet" if dossier
                                           else f"Ajouter les {len(refus) - n} interdits manquants", cible, op_refus,
                                           f"{len(refus)} commandes refusées dans ce projet" if dossier
                                           else f"{len(refus)} commandes refusées dans tous tes dossiers",
                                           [{"couche": "socle", "lab": f"+{len(refus) - n} interdits"}]))
        if dossier:
            e["alt"] = correction("refus-poste", "Les ajouter plutôt à tout le PC", "poste", op_refus,
                                  f"{len(refus)} commandes refusées dans tous tes dossiers",
                                  [{"couche": "socle", "lab": f"+{len(refus) - n} interdits (PC)"}])

    # ---------------- autorisations trop larges, mode par défaut
    for o, d in couches_lues:
        perms = d.get("permissions") or {}
        for regle in perms.get("allow") or []:
            if regle in ALLOW_LARGES:
                eid = f"allow:{o}:{regle}"
                el = ajouter(id=eid, couche="socle", cat="Autorisations", origine=o, nom=regle,
                             desc=f"Claude utilise {regle} sans te demander la permission.", pouvoirs=["Agit sans demander : " + regle],
                             titre=f"{regle} laisse tout passer", sous="Autorisation", etat="warn" if o != "it" else "info", rang=2,
                             preuves=[["Configuré dans", court(fichier(o)), "mono"], ["Règle", "permissions.allow", "mono"],
                                      ["S'applique à", _libelle_origine(o), "warn" if o == "poste" else ""]],
                             av=["Sans confirmation", "Toute commande passe, sauf ce que bloquent le socle et la liste de refus"],
                             ap=["Confirmation demandée", "Pour les commandes qui ne sont pas autorisées une par une"],
                             enc=["Le socle reste actif.", "Les commandes dangereuses restent bloquées dans les deux cas."])
                if o != "it":
                    el["corrections"].append(correction("retirer:" + eid, f"Retirer {regle}", o,
                                                        {"op": "retirer_liste", "chemin": ["permissions", "allow"], "valeur": regle},
                                                        "Les commandes hors liste demanderont confirmation",
                                                        [{"element": eid, "type": "ret", "lab": "- " + regle}]))
        if perms.get("defaultMode") == "bypassPermissions":
            eid = f"bypass:{o}"
            el = ajouter(id=eid, couche="socle", cat="Autorisations", origine=o, nom="bypassPermissions",
                         desc="Claude ne demande jamais la permission, pour aucun outil.", pouvoirs=["Agit sans jamais demander"],
                         titre="Toutes les permissions sont contournées", sous="Mode par défaut", etat="warn" if o != "it" else "info", rang=2,
                         preuves=[["Configuré dans", court(fichier(o)), "mono"], ["Règle", "permissions.defaultMode", "mono"],
                                  ["Valeur", "bypassPermissions", "warn"]],
                         av=["Aucune confirmation", "Claude agit sans jamais demander"], ap=["Mode normal", "Confirmation pour ce qui n'est pas autorisé"])
            if o != "it":
                el["corrections"].append(correction("retirer:" + eid, "Revenir au mode de permission normal", o,
                                                    {"op": "retirer_cle", "chemin": ["permissions", "defaultMode"]},
                                                    "Claude demandera de nouveau confirmation",
                                                    [{"element": eid, "type": "ret", "lab": "- bypass"}]))

    # ---------------- hooks déclarés dans les réglages (hors plugins)
    for o, d in couches_lues:
        for evenement, groupes in (d.get("hooks") or {}).items():
            for g in groupes if isinstance(groupes, list) else []:
                for h in (g.get("hooks") or []) if isinstance(g, dict) else []:
                    cmd = str(h.get("command") or h.get("url") or h.get("type") or "")
                    script = _script(cmd)
                    eid = f"hook:{o}:{evenement}:{cmd}"
                    nom = os.path.basename(script) if script else cmd[:40]
                    el = ajouter(id=eid, couche="socle", cat="Hooks", origine=o, nom=nom,
                                 desc=f"Commande lancée automatiquement par Claude Code à l'événement {evenement}.",
                                 pouvoirs=["S'exécute automatiquement, sans demander"],
                                 titre=f"Hook {nom}" if o == "it" else "Un hook hors marketplace s'exécute",
                                 sous=f"Hook {evenement}", etat="info" if o == "it" else "warn", rang=3,
                                 preuves=[["Déclaré dans", court(fichier(o)), "mono"], ["Événement", evenement, ""],
                                          ["Filtre", g.get("matcher") or "tous les outils", "mono"],
                                          ["Commande", cmd[:160], "mono"], ["Origine", "Hors marketplace thelio", "" if o == "it" else "warn"]],
                                 av=["Lancé à chaque " + ("action" if evenement.endswith("ToolUse") else "événement"), "Ce qu'il fait n'est pas relu par Thélio"],
                                 ap=["Plus lancé", "Le script reste sur ton disque"],
                                 enc=["Ouvre le script avant de choisir.", "La console ne le lit pas à ta place."])
                    if o != "it":
                        el["corrections"].append(correction("retirer:" + eid, f"Désactiver le hook {nom}", o,
                                                            {"op": "retirer_hook", "evenement": evenement, "commande": cmd},
                                                            f"{nom} n'est plus lancé", [{"element": eid, "type": "ret", "lab": "- " + nom}]))

    if R.get("it") is not None:
        ajouter(id="it", couche="socle", cat="Garde-fous", origine="it", nom="Règles de l'IT", titre="Règles de l'IT",
                sous="Géré par l'IT", etat="ok", preuves=[["Fichier", src["it"], "mono"], ["Clés", ", ".join(sorted(R["it"].keys()))[:120] or "vide", "mono"]])

    ajouter(id="mode", couche="socle", cat="Garde-fous", origine="depot" if dossier else "poste", nom="Mode client",
            titre="Mode lecture seule client" + (" actif" if mode_client else ""), sous="Garde-fou",
            etat="ok" if mode_client else "info", absent=not mode_client,
            preuves=[["Cherché dans", (court(src["thelio"]) + ", " if dossier else "") + "env THELIO_MODE", "mono"],
                     ["Résultat", mode_preuve, "ok" if mode_client else ""]])

    # ---------------- plugins
    # Un seul élément par plugin, avec son état pour moi, pour l'équipe et sur tout le PC.
    # `claude plugin list` rend aussi les installations faites pour d'autres dossiers
    # (projectPath) : elles ne s'appliquent pas ici, on les écarte.
    git = nat == "git"
    ep_loc = _dict((R.get("local") or {}).get("enabledPlugins")) if dossier else {}
    ep_dep = _dict((R.get("depot") or {}).get("enabledPlugins")) if dossier else {}
    ep_pc = _dict((R.get("poste") or {}).get("enabledPlugins"))
    chemins_install = {p.get("id", ""): p.get("installPath", "") for p in tous_installes if p.get("installPath")}
    par_pid: dict[str, dict] = {}
    for p in installes:
        pid = p.get("id", "")
        if pid and not pid.startswith(SOCLE + "@"):
            par_pid.setdefault(pid, {})[p.get("scope") or "user"] = p
    for pid in list(ep_loc) + list(ep_dep):
        if not pid.startswith(SOCLE + "@") and "@" in pid:
            par_pid.setdefault(pid, {})
    for pid, recs in par_pid.items():
        nom, _, mp = pid.partition("@")
        loc, dep = ep_loc.get(pid), ep_dep.get(pid)
        if loc is False and dep is None and not recs:
            continue  # seulement « retiré pour moi », plus rien à retirer : on ne l'affiche plus
        rec = recs.get("local") or recs.get("project") or recs.get("user") or next(iter(recs.values()), {})
        version = "" if str(rec.get("version", "")).lower() in ("", "unknown", "inconnue") else str(rec["version"])
        cat = par_cat.get(nom) if mp == MARKETPLACE else None
        autre = next((s for s in recs if s not in ("user", "project", "local")), None)
        if autre and len(recs) == 1:
            # synchronisé depuis le compte Claude ou imposé : rien à régler ici
            e = ajouter(id="plugin:" + pid, couche="outils", cat="Plugins", origine="poste", nom=nom,
                        titre=f"{nom} {version}".strip(), plugin=nom,
                        sous="Plugin synchronisé" if autre == "synced" else "Plugin " + _libelle_scope(autre),
                        etat="ok" if rec.get("enabled") else "info", off=not rec.get("enabled"),
                        preuves=[["Marketplace", "aucune (compte Claude)" if autre == "synced" else mp or "inconnue",
                                  "" if mp == MARKETPLACE or autre == "synced" else "warn"],
                                 ["Portée", _libelle_scope(autre), ""],
                                 ["Activé", "Oui" if rec.get("enabled") else "Non", ""],
                                 ["Version", version or "non publiée par le plugin", ""]])
        else:
            r_user = recs.get("user")
            pc_on = bool(ep_pc[pid]) if pid in ep_pc else bool(r_user and r_user.get("enabled"))
            pc_on = pc_on and bool(r_user)
            if not dossier:
                moi = pc_on
            else:
                moi = bool(loc) if loc is not None else bool(dep) if dep is not None else pc_on
            if moi:
                origine = "local" if loc else "depot" if dep and loc is None else "poste"
            else:
                origine = ("depot" if dep is not None or recs.get("project") else
                           "local" if loc is not None or recs.get("local") else "poste")
            pourquoi = ("ton réglage" if loc else "réglage de l'équipe" if dep and loc is None
                        else "installé sur tout le PC") if moi else ("retiré pour toi" if loc is False else
                                                                    "désactivé pour l'équipe" if dep is False else "pas activé")
            etats = [["moi", ("Chargé (" + pourquoi + ")") if moi else pourquoi.capitalize()]]
            if dossier and git:
                etats.append(["equipe", "Déclaré dans .claude/settings.json" if dep else
                              "Désactivé dans .claude/settings.json" if dep is False else "Pas déclaré"])
            etats.append(["pc", ("Installé" + ("" if pc_on else ", désactivé")) if r_user else "Pas installé"])
            e = ajouter(id="plugin:" + pid, couche="outils", cat="Plugins", origine=origine, nom=nom,
                        titre=f"{nom} {version}".strip(), plugin=nom, sous="Plugin " + _libelle_origine(origine, court=True),
                        etat="ok" if moi else "info", off=not moi, etats=etats,
                        preuves=[["Marketplace", mp or "inconnue", "" if mp == MARKETPLACE else "warn"],
                                 ["Activé", ("Oui" if moi else "Non") + f" ({pourquoi})", ""]]
                        + [[LIB_GROUPE[g], t, ""] for g, t in etats]
                        + [["Version", version or "non publiée par le plugin", ""]])
            fx_ret = [{"element": e["id"], "type": "ret", "lab": "- " + nom}]
            fx_maj = [{"element": e["id"], "type": "maj", "lab": "+ " + nom}]
            act = []
            if dossier:
                if moi:
                    if dep or pc_on:
                        act.append(_grp("moi", correction(
                            f"retirer-moi:{pid}", "Retirer pour moi", "local", {"op": "fusion", "ajout": {"enabledPlugins": {pid: False}}},
                            f"{nom} ne se charge plus pour toi dans ce projet ; "
                            + ("l'équipe le garde" if dep else "il reste sur tes autres projets"), fx_ret)))
                    else:
                        et = [{"op": "retirer_cle", "chemin": ["enabledPlugins", pid], "fichier": fichier("local")}]
                        if recs.get("local"):
                            et.append({"op": "commande", "args": ["plugin", "uninstall", pid, "--scope", "local", "--json"],
                                       "libelle": "claude plugin uninstall", "facultatif": True})
                        act.append(_grp("moi", correction(f"retirer-moi:{pid}", "Retirer pour moi", "local", {"op": "suite", "etapes": et},
                                                          f"{nom} est retiré pour toi dans ce projet", fx_ret)))
                else:
                    et = [{"op": "fusion", "ajout": {"enabledPlugins": {pid: True}}, "fichier": fichier("local")}]
                    if not recs.get("local") and not recs.get("project") and not r_user:
                        et.append({"op": "commande", "args": ["plugin", "install", pid, "--scope", "local", "--json"],
                                   "libelle": "claude plugin install", "facultatif": True})
                    act.append(_grp("moi", correction(f"mettre-moi:{pid}", "Mettre pour moi", "local", {"op": "suite", "etapes": et},
                                                      f"{nom} se charge pour toi dans ce projet, personne d'autre n'est touché", fx_maj)))
                if git and dep:
                    et = [{"op": "retirer_cle", "chemin": ["enabledPlugins", pid], "fichier": fichier("depot")}]
                    if recs.get("project"):
                        et.append({"op": "commande", "args": ["plugin", "uninstall", pid, "--scope", "project", "--json"],
                                   "libelle": "claude plugin uninstall", "facultatif": True})
                    act.append(_grp("equipe", correction(
                        f"retirer-equipe:{pid}", "Retirer pour l'équipe", "depot", {"op": "suite", "etapes": et},
                        f"{nom} n'est plus déclaré dans {court(fichier('depot'))} (à pousser en MR)"
                        + (" ; ton réglage personnel le garde pour toi" if loc else ""), fx_ret)))
                elif git:
                    act.append(_grp("equipe", correction(
                        f"mettre-equipe:{pid}", "Mettre pour l'équipe", "depot", {"op": "fusion", "ajout": {"enabledPlugins": {pid: True}}},
                        f"{nom} est déclaré dans {court(fichier('depot'))} ; tes collègues le reçoivent après ta MR"
                        + (f" (avec la marketplace {mp})" if mp else ""), fx_maj)))
            if r_user and not dossier:
                mot = "Désactiver" if pc_on else "Activer"
                act.append(_grp("pc", correction(f"{'desactiver' if pc_on else 'activer'}-pc:{pid}", f"{mot} sur tout le PC", "poste",
                                                 {"op": "fusion", "ajout": {"enabledPlugins": {pid: not pc_on}}},
                                                 f"{nom} {'ne se charge plus' if pc_on else 'se charge'} dans tous tes projets",
                                                 fx_ret if pc_on else fx_maj)))
            if r_user:
                act.append(_grp("pc", correction(f"retirer-pc:{pid}", "Retirer de tout le PC", "poste",
                                                 {"op": "commande", "args": ["plugin", "uninstall", pid, "--scope", "user", "--json"]},
                                                 f"{nom} est désinstallé pour tous tes projets", fx_ret)))
            e["actions"] = act
        man = _manifeste(rec.get("installPath") or chemins_install.get(pid, ""))
        e["desc"] = _court_texte(man.get("description") or (cat or {}).get("description", ""))
        e["desc_source"] = "plugin.json du plugin" if man.get("description") else ("catalogue thelio" if cat else "")
        contenu = [f"{man[k]} {un if man[k] == 1 else plus}" for k, un, plus in
                   (("skills", "skill", "skills"), ("agents", "agent", "agents"), ("commandes", "commande", "commandes")) if man.get(k)]
        if man.get("hooks"):
            contenu.append("des hooks")
            e["pouvoirs"] = ["S'exécute automatiquement (hooks)"]
        if man.get("mcp"):
            contenu.append("des connecteurs MCP")
            e.setdefault("pouvoirs", []).append("Ajoute des connecteurs MCP")
        if contenu:
            e["preuves"].append(["Contient", ", ".join(contenu), ""])
        if cat and cat.get("ecrit"):
            e["preuves"].append(["Capacité", "Peut écrire hors du poste", "warn"])
            e["ecrit"] = True
            e.setdefault("pouvoirs", []).append("Peut écrire hors du PC (Git distant, base, cloud)")
        org = e["origine"]
        if cat and version and version_tuple(cat.get("version")) > version_tuple(version):
            e.update(etat="maj", av=[rec.get("version", ""), "Version installée"], ap=[cat["version"], "Relue par Thélio"])
            e["preuves"].append(["Dernière version", cat["version"], "ok"])
            e["corrections"].append(correction("maj:" + nom, f"Mettre {nom} à jour en {cat['version']}", org,
                                               {"op": "commande", "args": ["plugin", "update", pid]},
                                               "Version relue par Thélio, après redémarrage de Claude Code",
                                               [{"element": e["id"], "type": "maj", "lab": f"{nom} {cat['version']}"}]))

    # ---------------- skills, agents, commandes
    # Retirer pour moi : skillOverrides « off » (skills et commandes) ou une règle deny Agent(nom)
    # dans .claude/settings.local.json ; retirer pour l'équipe ou du PC : mis de côté dans la corbeille ;
    # mettre pour l'équipe un élément du PC : copié dans .claude/ du dépôt.
    so_loc = _dict((R.get("local") or {}).get("skillOverrides")) if dossier else {}
    deny_loc = (((R.get("local") or {}).get("permissions") or {}).get("deny") or []) if dossier else []
    for origine, base in (("poste", src["poste_dir"]), ("depot", src.get("depot_dir", ""))):
        if not base or not os.path.isdir(base):
            continue
        trouves = []
        sk = os.path.join(base, "skills")
        for n_ in sorted(os.listdir(sk)) if os.path.isdir(sk) else []:
            f = os.path.join(sk, n_, "SKILL.md")
            if os.path.isfile(f):
                fm = _frontmatter(f)
                trouves.append(("Skills", "skill", n_, fm.get("name") or n_, os.path.join(sk, n_), f, fm))
        ag = os.path.join(base, "agents")
        for n_ in sorted(os.listdir(ag)) if os.path.isdir(ag) else []:
            f = os.path.join(ag, n_)
            if n_.endswith(".md") and os.path.isfile(f):
                fm = _frontmatter(f)
                trouves.append(("Agents", "agent", n_, fm.get("name") or n_[:-3], f, f, fm))
        co = os.path.join(base, "commands")
        for n_ in sorted(os.listdir(co)) if os.path.isdir(co) else []:
            f = os.path.join(co, n_)
            if n_.endswith(".md") and os.path.isfile(f):
                trouves.append(("Commandes", "cmd", n_, n_[:-3], f, f, _frontmatter(f)))
        for cat_, pre, n_, nom_cc, chemin, f, fm in trouves:
            eid = f"{pre}:{origine}:{n_}"
            agent = pre == "agent"
            libelle = {"skill": f"Skill {n_}", "agent": f"Agent {fm.get('name') or n_[:-3]}", "cmd": f"Commande /{n_[:-3]}"}[pre]
            regle = f"Agent({nom_cc})"
            off_moi = (regle in deny_loc) if agent else so_loc.get(nom_cc) == "off"
            fx_ret = [{"element": eid, "type": "ret", "lab": "- " + libelle}]
            fx_maj = [{"element": eid, "type": "maj", "lab": "+ " + libelle}]
            act, etats = [], []
            if dossier:
                if off_moi:
                    op = ({"op": "retirer_liste", "chemin": ["permissions", "deny"], "valeur": regle} if agent
                          else {"op": "retirer_cle", "chemin": ["skillOverrides", nom_cc]})
                    act.append(_grp("moi", correction(f"mettre-moi:{eid}", "Remettre pour moi", "local", op,
                                                      f"{libelle} est de nouveau disponible pour toi dans ce projet", fx_maj)))
                else:
                    op = ({"op": "ajouter_liste", "chemin": ["permissions", "deny"], "valeur": regle} if agent
                          else {"op": "fusion", "ajout": {"skillOverrides": {nom_cc: "off"}}})
                    act.append(_grp("moi", correction(
                        f"retirer-moi:{eid}", "Retirer pour moi", "local", op,
                        f"{libelle} n'est plus utilisé par Claude pour toi dans ce projet "
                        + ("(règle deny dans tes réglages personnels)" if agent else "(masqué par skillOverrides dans tes réglages personnels)")
                        + ("" if origine == "poste" else " ; l'équipe le garde"), fx_ret)))
                etats.append(["moi", "Retiré pour toi" if off_moi else "Disponible"])
            if origine == "depot":
                if git:
                    c = mise_de_cote(eid, libelle, origine, chemin)
                    c.update(id="retirer-equipe:" + eid, libelle="Retirer pour l'équipe")
                    act.append(_grp("equipe", c))
                    etats.append(["equipe", "Dans le dépôt (.claude/)"])
            else:
                if dossier and git:
                    sous_dossier = {"skill": "skills", "agent": "agents", "cmd": "commands"}[pre]
                    cible = os.path.join(src["depot_dir"], sous_dossier, n_)
                    if os.path.exists(cible):
                        etats.append(["equipe", "Une copie existe déjà dans le dépôt"])
                    else:
                        act.append(_grp("equipe", correction(
                            f"mettre-equipe:{eid}", "Mettre pour l'équipe", "depot", {"op": "copier", "source": chemin, "cible": cible},
                            f"{libelle} est copié dans {court(cible)} (à pousser en MR) ; ta version du PC ne bouge pas", fx_maj, cible=cible)))
                        etats.append(["equipe", "Pas dans le dépôt"])
                c = mise_de_cote(eid, libelle, origine, chemin)
                c.update(id="retirer-pc:" + eid, libelle="Retirer de tout le PC")
                act.append(_grp("pc", c))
                etats.append(["pc", "Dans ~/.claude"])
            e = ajouter(id=eid, couche="outils", cat=cat_, origine=origine, nom={"skill": n_, "agent": n_[:-3], "cmd": "/" + n_[:-3]}[pre],
                        titre=libelle,
                        sous={"skill": "Skill ", "agent": "Agent ", "cmd": "Commande "}[pre]
                        + ({"skill": "personnelle", "agent": "personnel", "cmd": "personnelle"}[pre] if origine == "poste" else "du dépôt"),
                        desc=_court_texte(fm.get("description", "")),
                        desc_source=({"skill": "en-tête de SKILL.md", "agent": "en-tête de l'agent", "cmd": "en-tête de la commande"}[pre]
                                     if fm.get("description") else ""),
                        actions=act, etats=etats, off=off_moi)
            if pre == "agent":
                outils = fm.get("tools", "")
                e["pouvoirs"] = _pouvoirs_outils(outils, vide_puissant=True)
                e["preuves"] = [["Fichier", court(f), "mono"], ["Outils", outils or "Tous (aucune liste)", "" if outils else "warn"]]
            else:
                e["pouvoirs"] = _pouvoirs_outils(fm.get("allowed-tools", ""))
                e["preuves"] = [["Fichier", court(f), "mono"]]
                if pre == "skill":
                    e["preuves"] += [["Taille", f"{_lignes(f)} lignes", ""], ["Origine", "Hors marketplace", ""]]
                if fm.get("allowed-tools"):
                    e["preuves"].append(["Outils autorisés", fm["allowed-tools"], "mono"])
            e["preuves"] += [[LIB_GROUPE[g], t, ""] for g, t in etats]
            if off_moi:
                e["preuves"].append(["Activé", "Non (retiré pour toi)", ""])

    # ---------------- connecteurs MCP
    off_equipe = set(_liste((R.get("depot") or {}).get("disabledMcpjsonServers")))
    off_moi_dep = set(_liste((R.get("local") or {}).get("disabledMcpjsonServers")))
    serveurs = []
    for nom_, conf in ((mcp_json or {}).get("mcpServers") or {}).items():
        serveurs.append(("depot", nom_, conf, court(src["mcp"])))
    for nom_, conf in (claude_json.get("mcpServers") or {}).items():
        serveurs.append(("poste", nom_, conf, os.path.join("~", ".claude.json")))
    if dossier:
        projets = claude_json.get("projects") or {}
        cle = next((k for k in projets if os.path.normcase(os.path.normpath(k)) == os.path.normcase(os.path.normpath(dossier))), None)
        for nom_, conf in ((projets.get(cle) or {}).get("mcpServers") or {}).items() if cle else []:
            serveurs.append(("local", nom_, conf, os.path.join("~", ".claude.json") + " (ce dossier)"))
    for origine, nom_, conf, ou in serveurs:
        conf = conf if isinstance(conf, dict) else {}
        typ = conf.get("type") or ("http" if conf.get("url") else "stdio")
        distant = typ in ("http", "sse") or bool(conf.get("url"))
        signature = " ".join([nom_, str(conf.get("command", "")), " ".join(map(str, conf.get("args", []) or [])), str(conf.get("url", ""))])
        ecrit = bool(RE_ECRIT.search(signature))
        off = origine == "depot" and (nom_ in off_equipe or nom_ in off_moi_dep)
        regle_mcp = "mcp__" + nom_
        off = off or (origine != "depot" and regle_mcp in deny_loc)
        eid = f"mcp:{origine}:{nom_}"
        preuves = [["Configuré dans", ou, "mono"], ["Type", "service hébergé (" + typ + ")" if distant else "programme local", ""]]
        if ecrit:
            preuves.append(["Capacité du connecteur", "Écriture possible", "warn"])
            preuves.append(["Mode client détecté", "Oui" if mode_client else "Absent", "ok" if mode_client else ""])
        if distant:
            preuves.append(["Effet", "Ce qu'il reçoit sort du poste", "warn"])
        if conf.get("env"):
            preuves.append(["Variables", ", ".join(sorted(conf["env"].keys()))[:120] + " (valeurs non lues)", "mono"])
        if off:
            preuves.append(["État", "Désactivé dans les réglages", ""])
        risque = ecrit and not mode_client and not off
        hote = re.sub(r"^https?://([^/]+).*$", r"\1", str(conf.get("url", "")))
        lance = _court_texte(str(conf.get("command", "")) + " " + " ".join(map(str, conf.get("args", []) or [])), 90)
        quoi = f"Service hébergé : {hote}" if conf.get("url") else f"Programme local lancé avec « {lance} »"
        pv = (["Peut écrire (nom ou commande du connecteur)"] if ecrit else []) + (["Ce qu'il reçoit sort du PC"] if distant else [])
        act, etats = [], []
        fx_ret = [{"element": eid, "type": "ret", "lab": "- " + nom_}]
        fx_maj = [{"element": eid, "type": "maj", "lab": "+ " + nom_}]
        if dossier:
            if origine == "depot":
                moi_off = nom_ in off_moi_dep
                op = {"op": "retirer_liste" if moi_off else "ajouter_liste", "chemin": ["disabledMcpjsonServers"], "valeur": nom_}
            elif origine == "poste":
                moi_off = regle_mcp in deny_loc
                op = {"op": "retirer_liste" if moi_off else "ajouter_liste", "chemin": ["permissions", "deny"], "valeur": regle_mcp}
            if origine in ("depot", "poste"):
                act.append(_grp("moi", correction(
                    f"{'mettre' if moi_off else 'retirer'}-moi:{eid}", "Remettre pour moi" if moi_off else "Retirer pour moi", "local", op,
                    f"{nom_} est de nouveau utilisable pour toi dans ce projet" if moi_off else
                    f"{nom_} n'est plus utilisé pour toi dans ce projet"
                    + (" ; l'équipe le garde" if origine == "depot" else " ; il reste sur tes autres projets"),
                    fx_maj if moi_off else fx_ret)))
                etats.append(["moi", "Retiré pour toi" if moi_off else "Utilisable"])
            else:
                act.append(_grp("moi", correction("retirer-moi:" + eid, "Retirer pour moi", "local",
                                                  {"op": "commande", "args": ["mcp", "remove", nom_, "-s", "local"]},
                                                  f"{nom_} est retiré de ~/.claude.json pour ce dossier", fx_ret)))
                etats.append(["moi", "Configuré pour toi dans ce dossier"])
        if origine == "depot" and git:
            act.append(_grp("equipe", correction("retirer-equipe:" + eid, "Retirer pour l'équipe", "depot",
                                                 {"op": "retirer_cle", "chemin": ["mcpServers", nom_]},
                                                 f"{nom_} est retiré de .mcp.json (à pousser en MR)", fx_ret, cible=src["mcp"])))
            etats.append(["equipe", "Dans .mcp.json" + (", désactivé par l'équipe" if nom_ in off_equipe else "")])
        elif origine != "depot" and dossier and git:
            deja = nom_ in ((mcp_json or {}).get("mcpServers") or {})
            if deja:
                etats.append(["equipe", "Un connecteur de ce nom est déjà dans .mcp.json"])
            elif conf.get("headers"):
                etats.append(["equipe", "Pas partageable tel quel : il porte des en-têtes (souvent un jeton)"])
            else:
                partage = {k: v for k, v in conf.items() if k != "env"}
                if conf.get("env"):
                    # jamais de valeur copiée dans le dépôt : chaque collègue fournit la sienne
                    partage["env"] = {k: "${" + k + "}" for k in conf["env"]}
                act.append(_grp("equipe", correction(
                    "mettre-equipe:" + eid, "Mettre pour l'équipe", "depot", {"op": "fusion", "ajout": {"mcpServers": {nom_: partage}}},
                    f"{nom_} est ajouté à .mcp.json (à pousser en MR)"
                    + (" ; les variables y sont écrites ${NOM}, sans leur valeur" if conf.get("env") else ""), fx_maj, cible=src["mcp"])))
                etats.append(["equipe", "Pas dans .mcp.json"])
        if origine == "poste":
            act.append(_grp("pc", correction("retirer-pc:" + eid, "Retirer de tout le PC", "poste",
                                             {"op": "commande", "args": ["mcp", "remove", nom_, "-s", "user"]},
                                             f"{nom_} est retiré de ~/.claude.json, pour tous tes projets", fx_ret)))
            etats.append(["pc", "Dans ~/.claude.json"])
        preuves += [[LIB_GROUPE[g], t, ""] for g, t in etats]
        el = ajouter(id=eid, couche="conn", cat="Connecteurs MCP", origine=origine, nom=nom_, desc=quoi, desc_source="configuration du connecteur",
                     pouvoirs=pv, actions=act, etats=etats, off=off,
                     titre=f"{nom_.capitalize()} peut écrire" if risque else f"Connecteur {nom_}",
                     sous="Connecteur " + _libelle_origine(origine, court=True), etat="warn" if risque else ("info" if off else "ok"),
                     rang=1, ecrit=ecrit and not off and not mode_client, sort=distant and not off, preuves=preuves)
        if risque:
            el.update(av=["Écriture possible", "Mode client absent"], ap=["Écriture bloquée", "Par le mode lecture seule"],
                      enc=["La capacité du connecteur ne change pas.", "La règle du socle bloque ses écritures."])
            c = corr_mode()
            c["fx"] = c["fx"] + [{"element": eid, "type": "dr", "lab": "lecture seule"}]
            el["corrections"].append(c)

    # ---------------- instructions et réglages
    md = [("poste", src["poste_md"], "CLAUDE.md personnel")]
    if dossier:
        md += [("depot", src["depot_md"], "CLAUDE.md du projet"), ("depot", src["depot_md2"], ".claude/CLAUDE.md du projet"),
               ("local", src["local_md"], "CLAUDE.local.md")]
    for origine, f, titre in md:
        if os.path.isfile(f):
            ajouter(id="md:" + f, couche="ref", cat="Instructions", origine=origine, nom=os.path.basename(f), titre=titre,
                    desc="Instructions lues par Claude au début de chaque session " + ("sur tout le PC." if origine == "poste" else "dans ce projet."),
                    sous="Instructions", etat="ok", preuves=[["Fichier", court(f), "mono"], ["Taille", f"{_taille(f)}, {_lignes(f)} lignes", ""]])
    for item in lus:
        if item["role"] in ("poste", "depot", "local", "it"):
            tele = _telemetrie(R.get(item["role"]))
            ajouter(sort=bool(tele), pouvoirs=["Envoie de la télémétrie hors du PC"] if tele else [],
                    desc="Réglages Claude Code : autorisations, hooks, plugins activés, variables.", id="fichier:" + item["role"], couche="ref", cat="Réglages", origine=item["role"],
                    nom=os.path.basename(item["chemin"]), titre=item["libelle"], sous=court(item["chemin"]),
                    etat="warn" if item["erreur"] else ("ok" if item["present"] else "info"), absent=not item["present"],
                    preuves=[["Fichier", court(item["chemin"]), "mono"],
                             ["État", "Illisible : " + item["erreur"] if item["erreur"] else ("Présent" if item["present"] else "Absent"),
                              "warn" if item["erreur"] else ""]] + (
                        [["Envoie hors du PC", "Télémétrie OpenTelemetry : " + ", ".join(tele) + " (valeurs non lues)", "warn"]]
                        if tele else []))
    if nat == "git":
        g = git_info(dossier)
        ajouter(id="git", couche="ref", cat="Réglages", origine="depot", nom="Git", titre="Dépôt Git", sous="Réglages",
                preuves=[["Branche", g.get("branche", "inconnue"), ""], ["Remote", g.get("remote", "aucun"), ""]])

    # ---------------- réglages effectifs, en clair (pour l'inventaire lisible et l'export)
    reglages = []
    for o, d in couches_lues:
        perms = d.get("permissions") if isinstance(d.get("permissions"), dict) else {}
        hooks = []
        for evenement, groupes in (d.get("hooks") or {}).items() if isinstance(d.get("hooks"), dict) else []:
            for g in groupes if isinstance(groupes, list) else []:
                for h in (g.get("hooks") or []) if isinstance(g, dict) else []:
                    hooks.append({"evenement": evenement, "filtre": g.get("matcher") or "",
                                  "commande": str(h.get("command") or h.get("url") or h.get("type") or "")[:200]})
        plugins = d.get("enabledPlugins") if isinstance(d.get("enabledPlugins"), dict) else {}
        reglages.append({
            "origine": o, "fichier": court(fichier(o)),
            "allow": [str(r) for r in perms.get("allow") or []],
            "ask": [str(r) for r in perms.get("ask") or []],
            "deny": [str(r) for r in perms.get("deny") or []],
            "deny_thelio": len(set(map(str, perms.get("deny") or [])) & set(refus)),
            "mode": str(perms.get("defaultMode") or ""),
            "dossiers": [court(str(x)) for x in perms.get("additionalDirectories") or []],
            "env": sorted(map(str, (d.get("env") or {}).keys())) if isinstance(d.get("env"), dict) else [],
            "hooks": hooks,
            "plugins": {str(k): bool(v) for k, v in plugins.items()},
            "autres": sorted(k for k in d.keys() if k not in ("permissions", "hooks", "env", "enabledPlugins", "$schema")),
        })

    for e in elements:
        # actions disponibles sur demande (jamais proposées) : les corrections connues, puis les actions du type
        vus, acts = set(), []
        for c in (e.get("corrections") or []) + ([e["alt"]] if e.get("alt") else []) + (e.get("actions") or []):
            if c["id"] not in vus:
                vus.add(c["id"])
                acts.append(c)
        e["actions"] = acts
        e.setdefault("pouvoirs", [])
        e.setdefault("desc", "")
    if not propositions:
        for e in elements:
            for k in ("corrections", "av", "ap", "enc", "rang"):
                e.pop(k, None)
            e.pop("alt", None)
            e["corrections"] = []
            if e["etat"] == "maj":
                e["etat"] = "ok"
            elif e["etat"] == "warn":
                e["etat"] = "info"
            if e["id"].startswith("allow:"):
                e["titre"] = "Autorisé sans demander : " + e.get("nom", "")
            elif e["id"].startswith("hook:"):
                e["titre"] = "Hook " + e.get("nom", "")
            elif e["id"].startswith("mode:") or e.get("titre") == "Toutes les permissions sont contournées":
                e["titre"] = "Mode par défaut : bypassPermissions"
            if e["id"] == "refus":
                e["titre"] = f"Liste de refus Thélio : {n} règle(s) sur {len(refus)}" if n else "Liste de refus Thélio : absente"
    points = sorted([e["id"] for e in elements if e["etat"] == "warn"],
                    key=lambda i: next((e.get("rang", 9) for e in elements if e["id"] == i), 9))
    return {"nature": nat, "lieu": dossier or src["poste_dir"], "elements": elements, "points": points,
            "lus": [{"libelle": x["libelle"], "chemin": court(x["chemin"]), "present": x["present"]} for x in lus],
            "mode_client": mode_client, "installes_lus": bool(tous_installes), "installes_autres_dossiers": len(tous_installes) - len(installes), "reglages": reglages,
            "propositions": propositions}


def _script(cmd: str) -> str:
    m = re.search(r"([^\s\"']+\.(?:ps1|py|sh|js|cmd|bat))", cmd)
    return m.group(1) if m else ""


TELEMETRIE = re.compile(r"^(OTEL_|CLAUDE_CODE_ENABLE_TELEMETRY$)")


def _telemetrie(d: Optional[dict]) -> list[str]:
    """Noms des variables qui envoient de la télémétrie hors du PC (jamais leurs valeurs)."""
    env = (d or {}).get("env")
    return sorted(k for k in env if TELEMETRIE.match(str(k))) if isinstance(env, dict) else []


OUTILS_FORTS = (("Bash", "Peut lancer des commandes (Bash)"), ("Write", "Peut créer ou modifier des fichiers"),
                ("Edit", "Peut créer ou modifier des fichiers"), ("WebFetch", "Peut lire des pages web"))


def _pouvoirs_outils(liste: str, vide_puissant: bool = False) -> list[str]:
    """Pouvoirs d'une skill ou d'un agent d'après sa liste d'outils (allowed-tools, tools)."""
    if not liste:
        return ["Tous les outils de Claude (aucune liste d'outils)"] if vide_puissant else []
    res = []
    for cle, texte in OUTILS_FORTS:
        if re.search(r"\b" + cle + r"\b", liste) and texte not in res:
            res.append(texte)
    return res


def _manifeste(chemin: str) -> dict:
    """Ce qu'un plugin installé contient, lu dans son dossier (installPath)."""
    if not chemin or not os.path.isdir(chemin):
        return {}
    d = _json(os.path.join(chemin, ".claude-plugin", "plugin.json")) or {}
    if "_erreur" in d:
        d = {}

    def nb(sous: str, fichier_ok) -> int:
        p = os.path.join(chemin, sous)
        return sum(1 for n in os.listdir(p) if fichier_ok(os.path.join(p, n), n)) if os.path.isdir(p) else 0
    hooks = bool(d.get("hooks")) or os.path.isfile(os.path.join(chemin, "hooks", "hooks.json"))
    mcp = bool(d.get("mcpServers")) or os.path.isfile(os.path.join(chemin, ".mcp.json"))
    return {"description": str(d.get("description") or "").strip(),
            "skills": nb("skills", lambda p, n: os.path.isfile(os.path.join(p, "SKILL.md"))),
            "agents": nb("agents", lambda p, n: n.endswith(".md")),
            "commandes": nb("commands", lambda p, n: n.endswith(".md")), "hooks": hooks, "mcp": mcp}


def _court_texte(t: str, n: int = 240) -> str:
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 3].rstrip() + "..."


def _origine_scope(scope: Optional[str]) -> str:
    return {"user": "poste", "project": "depot", "local": "local"}.get(scope or "", "poste")


def _libelle_scope(scope: Optional[str]) -> str:
    return {"user": "Tout le PC", "project": "Ce projet, pour l'équipe (dépôt)", "local": "Ce projet, pour moi", "managed": "Tout le PC, imposé par l'IT",
            "synced": "Synchronisé depuis ton compte Claude"}.get(scope or "", scope or "inconnue")


def _libelle_origine(o: str, court: bool = False) -> str:
    if court:
        return {"it": "de l'IT", "poste": "de ton poste", "depot": "du dépôt", "local": "pour toi"}.get(o, o)
    return {"it": "Tout le PC, imposé par l'IT", "poste": "Tout le PC", "depot": "Ce projet, pour l'équipe (dépôt)",
            "local": "Ce projet, pour moi"}.get(o, o)


def corrections(scan: dict) -> dict:
    """Toutes les corrections d'un scan, par identifiant (une seule fois chacune)."""
    res = {}
    for e in scan.get("elements", []):
        for c in e.get("corrections", []) + ([e["alt"]] if e.get("alt") else []) + e.get("actions", []):
            res.setdefault(c["id"], c)
    return res
