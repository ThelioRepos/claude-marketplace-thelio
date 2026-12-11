"""Console Thélio (ex-boutique) : configuration Claude Code et marketplace thelio.

    python serveur.py                   ouvre la console dans le navigateur
    python serveur.py --detache         lance la console en arrière-plan, affiche l'adresse et rend la main
    python serveur.py --dossier <dir>   référentiel proposé à l'ouverture (sinon le dossier courant)
    python serveur.py --racine <dir>    dossier de la marketplace (sinon trouvé automatiquement)
    python serveur.py --sans-navigateur

La console scanne en lecture seule ce qui s'applique à Claude Code sur un
référentiel (poste ou dossier), montre les points à vérifier avec leurs
preuves, compare l'état actuel et l'état après changements, puis applique
les changements par lot, une portée à la fois, avec le vrai diff montré avant.

Jamais lancée toute seule : seulement avec /thelio:console.

Serveur local sur 127.0.0.1 uniquement, protégé par un jeton à usage unique.
Rien n'est écrit tant que l'utilisateur n'a pas cliqué sur « Installer » :
les étapes précédentes ne font que simuler. Chaque fichier de réglages
existant est copié en .bak avant d'être modifié. Python stdlib, 3.10 ou plus.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)

import inventaire as I  # noqa: E402
import logique as L  # noqa: E402

PAGE = os.path.join(ICI, "page", "index.html")
LOGO = os.path.join(ICI, "page", "logo.png")
HOME = os.path.expanduser("~")
JETON = os.environ.pop("THELIO_BOUTIQUE_JETON", "") or secrets.token_urlsafe(24)
ETAT = {"en_cours": False, "resultats": [], "total": 0, "fini": False}
VERROU = threading.Lock()
RACINE = ""
SOURCE = ""
LANCEMENT = ""  # dossier d'où la console a été ouverte, proposé par défaut comme référentiel
SCAN: dict = {}  # dernier inventaire : les corrections demandées sont reprises d'ici, jamais du navigateur
PORTEES_CLAUDE = {"poste": "user", "depot": "project", "local": "local"}
INACTIVITE = 30 * 60  # la boutique s'arrête seule après 30 minutes sans requête
DERNIERE = [time.time()]


def claude() -> str | None:
    return shutil.which("claude")


def lancer(args: list[str], cwd: str, entree: str | None = None, delai: int = 300) -> tuple[int, str, str]:
    exe = claude()
    if not exe:
        return 1, "", "commande claude introuvable dans le PATH"
    p = subprocess.run([exe] + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=delai,
                       input=entree if entree is not None else "")
    return p.returncode, p.stdout, p.stderr


def version_claude() -> str:
    try:
        code, out, err = lancer(["--version"], HOME, delai=30)
        return out.strip().splitlines()[0] if code == 0 and out.strip() else ""
    except Exception:  # noqa: BLE001
        return ""


DIAG: dict = {}  # dernière erreur de `claude plugin list`, reprise dans le scan pour l'export


def installes(dossier: str | None) -> list[dict]:
    DIAG["liste_plugins"] = ""
    try:
        code, out, err = lancer(["plugin", "list", "--json"], dossier if dossier and os.path.isdir(dossier) else HOME, delai=60)
        if code != 0 or not out.strip():
            DIAG["liste_plugins"] = f"code {code} : {(err or out).strip()[:300]}"
            return []
        try:
            data = json.loads(out)
        except ValueError:
            data = json.loads(out.strip().splitlines()[-1])
        return [{"id": d.get("id", ""), "scope": d.get("scope", ""), "enabled": d.get("enabled", False),
                 "version": d.get("version", ""), "installPath": d.get("installPath", ""),
                 "projectPath": d.get("projectPath", "")} for d in data if isinstance(d, dict)]
    except Exception as e:  # noqa: BLE001
        DIAG["liste_plugins"] = f"{type(e).__name__} : {str(e)[:300]}"
        return []


def regles_socle() -> dict:
    """Messages des règles du socle, lus dans la marketplace (le socle est optionnel)."""
    chemin = os.path.join(RACINE, "plugins", "thelio-socle", "scripts", "regles.py")
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("regles_socle", chemin)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return dict(getattr(mod, "MESSAGES", {}))
    except Exception:  # noqa: BLE001
        return {}


def version_console() -> str:
    try:
        with open(os.path.join(os.path.dirname(ICI), ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("version", "")
    except (OSError, ValueError):
        return ""


def reglages_geres() -> str | None:
    candidats = [r"C:\Program Files\ClaudeCode\managed-settings.json",
                 "/Library/Application Support/ClaudeCode/managed-settings.json",
                 "/etc/claude-code/managed-settings.json"]
    return next((c for c in candidats if os.path.exists(c)), None)


def exemples_garde() -> list[dict]:
    chemin = os.path.join(RACINE, "tests", "golden", "garde.jsonl")
    if not os.path.exists(chemin):
        return []
    lignes = [json.loads(l) for l in open(chemin, encoding="utf-8") if l.strip()]
    par_id = {d["id"]: d for d in lignes}

    def montrer(d):
        e = d["entree"]
        return e.get("command") or e.get("query") or e.get("file_path", "") + (" : " + (e.get("content") or e.get("new_string") or "")).rstrip(" :")
    return [{"regle": d["regle"], "refus": montrer(d), "jumeau": montrer(par_id[d["jumeau"]]), "mode": d["mode"]}
            for d in lignes if d.get("attendu") == "refus"]


def parcourir() -> str:
    """Ouvre le sélecteur de dossier du système dans un processus à part (tkinter)."""
    code = ("import tkinter as t, tkinter.filedialog as f; r=t.Tk(); r.withdraw(); "
            "r.attributes('-topmost', True); print(f.askdirectory(title='Dossier de travail de Claude') or '')")
    try:
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600)
        return os.path.normpath(p.stdout.strip()) if p.stdout.strip() else ""
    except Exception:  # noqa: BLE001
        return ""


def refus_thelio() -> list[str]:
    with open(os.path.join(RACINE, "plugins", "thelio-socle", "config", "liste-refus.json"), encoding="utf-8") as f:
        return json.load(f)["permissions"]["deny"]


def dossier_valide(d) -> str | None:
    if not d:
        return None
    d = os.path.normpath(str(d))
    return d if os.path.isabs(d) and os.path.isdir(d) else ""


def lot(corps: dict, catalogue: list[dict]) -> tuple[list[dict], list[str]]:
    """Actions d'un lot (une seule portée), reconstruites depuis le dernier scan."""
    portee = corps.get("portee")
    if portee not in PORTEES_CLAUDE:
        return [], ["portée inconnue"]
    if not SCAN:
        return [], ["relance le scan avant d'appliquer"]
    dossier = SCAN.get("dossier")
    if portee != "poste" and not dossier:
        return [], ["cette portée demande un dossier"]
    connues = I.corrections(SCAN)
    erreurs, editions, commandes = [], {}, []
    for cid in corps.get("corrections") or []:
        c = connues.get(cid)
        if not c:
            erreurs.append(f"correction inconnue : {cid}")
        elif c["portee"] != portee:
            erreurs.append(f"{c['libelle']} : appartient à un autre lot")
        elif c["op"]["op"] == "suite":
            # plusieurs étapes : les éditions d'abord (relues dans le diff), puis les commandes
            for et in c["op"]["etapes"]:
                if et["op"] == "commande":
                    commandes.append({"type": "commande", "libelle": c["libelle"] + " : " + et.get("libelle", " ".join(et["args"][:2])),
                                      "args": et["args"], "cwd": dossier or HOME, "bloquant": False,
                                      "facultatif": et.get("facultatif", False)})
                else:
                    e = editions.setdefault(et["fichier"], {"type": "edition", "fichier": et["fichier"], "ops": [], "libs": []})
                    e["ops"].append({k: v for k, v in et.items() if k != "fichier"})
                    e["libs"].append(c["libelle"])
        elif c["op"]["op"] == "copier":
            commandes.append({"type": "copier", "libelle": c["libelle"] + " : " + os.path.basename(c["op"]["source"]),
                              "source": c["op"]["source"], "cible": c["op"]["cible"]})
        elif c["op"]["op"] == "corbeille":
            commandes.append({"type": "corbeille", "libelle": c["libelle"] + " : " + os.path.basename(c["op"]["chemin"]),
                              "chemin": c["op"]["chemin"], "home": HOME})
        elif c["op"]["op"] == "commande":
            commandes.append({"type": "commande", "libelle": c["libelle"], "args": c["op"]["args"],
                              "cwd": dossier or HOME, "bloquant": False})
        else:
            e = editions.setdefault(c["fichier"], {"type": "edition", "fichier": c["fichier"], "ops": [], "libs": []})
            e["ops"].append(c["op"])
            e["libs"].append(c["libelle"])
    actions = [{"type": "edition", "libelle": " ; ".join(e["libs"]), "fichier": f, "ops": e["ops"]}
               for f, e in editions.items()] + commandes
    ajouts = [a for a in corps.get("ajouts") or [] if a != L.CONSOLE]
    if ajouts:
        choix = {"portee": PORTEES_CLAUDE[portee], "dossier": dossier, "plugins": ajouts, "options": [], "source": SOURCE}
        err = L.valider(choix, catalogue)
        if err:
            erreurs += err
        else:
            actions += L.plan(choix, catalogue, RACINE, HOME, L.version_tuple(version_claude()))
    connus = {a["id"] for a in catalogue}
    for n in dict.fromkeys(corps.get("activer") or []):
        if n not in connus:
            erreurs.append(f"plugin inconnu : {n}")
            continue
        # déjà installé mais désactivé : on le recharge à cette portée, sans réinstaller
        actions.append({"type": "commande", "libelle": f"Activer {n}", "cwd": dossier or HOME, "bloquant": False,
                        "tolere": "already_in_goal_state",
                        "args": ["plugin", "enable", f"{n}@{L.MARKETPLACE}", "--scope", PORTEES_CLAUDE[portee], "--json"]})
    if not actions and not erreurs:
        erreurs.append("lot vide")
    return actions, erreurs


def apercu(actions: list[dict]) -> dict:
    exe = os.path.basename(claude() or "claude")
    fichiers, commandes = [], []
    for a in actions:
        if a["type"] == "edition":
            fichiers.append({**L.apercu_fichier(a["fichier"], a["ops"]), "libelle": a["libelle"]})
        elif a["type"] == "fusion":
            fichiers.append({**L.apercu_fichier(a["fichier"], [{"op": "fusion", "ajout": a["ajout"]}]), "libelle": a["libelle"]})
        elif a["type"] == "corbeille":
            commandes.append({"libelle": a["libelle"], "ligne": f"déplacer {a['chemin']} vers ~/.thelio/corbeille/ (rien n'est effacé)"})
        elif a["type"] == "copier":
            commandes.append({"libelle": a["libelle"], "ligne": f"copier {a['source']} vers {a['cible']}"})
        else:
            commandes.append({"libelle": a["libelle"], "ligne": " ".join([exe] + a["args"])})
    return {"fichiers": fichiers, "commandes": commandes, "claude": bool(claude())}


def installer(actions: list[dict]) -> None:
    def rapport(i, r):
        with VERROU:
            ETAT["resultats"].append(r)
    try:
        L.executer(actions, lancer, rapport)
    finally:
        with VERROU:
            ETAT["en_cours"], ETAT["fini"] = False, True


class Gestionnaire(BaseHTTPRequestHandler):
    server_version = "thelio-installateur"

    def log_message(self, *a):  # silence
        pass

    def _hote_ok(self) -> bool:
        DERNIERE[0] = time.time()
        return self.headers.get("Host", "") == f"127.0.0.1:{self.server.server_address[1]}"

    def _envoyer(self, code: int, corps: bytes, type_: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'; img-src 'self'")
        self.end_headers()
        self.wfile.write(corps)

    def _json(self, obj, code=200):
        self._envoyer(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        if not self._hote_ok():
            return self._envoyer(403, b"")
        chemin = urlparse(self.path).path
        if chemin in ("/", "/index.html"):
            with open(PAGE, "rb") as f:
                return self._envoyer(200, f.read(), "text/html; charset=utf-8")
        if chemin == "/logo.png":
            with open(LOGO, "rb") as f:
                return self._envoyer(200, f.read(), "image/png")
        return self._envoyer(404, b"")

    def do_POST(self):
        if not self._hote_ok() or self.headers.get("X-Thelio-Jeton") != JETON:
            return self._envoyer(403, b"")
        longueur = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
        try:
            corps = json.loads(self.rfile.read(longueur) or b"{}")
        except ValueError:
            return self._json({"erreur": "JSON invalide"}, 400)
        route = urlparse(self.path).path
        catalogue = L.charger_catalogue(RACINE)
        if route == "/api/etat":
            dossier = corps.get("dossier") or None
            with open(os.path.join(RACINE, "plugins", "thelio-socle", "config", "liste-refus.json"), encoding="utf-8") as f:
                deny = json.load(f)["permissions"]["deny"]
            return self._json({
                "catalogue": catalogue, "options": L.OPTIONS, "regles": regles_socle(), "exemples": exemples_garde(),
                "refus": deny, "claude": version_claude(), "installes": installes(dossier),
                "reglages_geres": reglages_geres(), "racine": RACINE, "source": SOURCE, "home": HOME,
            })
        if route == "/api/console":
            return self._json({"catalogue": catalogue, "lancement": LANCEMENT, "home": HOME,
                               "detection": I.detecter(LANCEMENT) if LANCEMENT else None,
                               "nb_refus": len(refus_thelio()), "refus": refus_thelio(), "source": SOURCE})
        if route == "/api/detecter":
            d = corps.get("dossier")
            return self._json(I.detecter(os.path.normpath(d) if d else None))
        if route == "/api/scan":
            dossier = dossier_valide(corps.get("dossier"))
            if dossier == "":
                return self._json({"erreur": "dossier introuvable"}, 400)
            res = I.scanner(dossier, HOME, installes(dossier), catalogue, refus_thelio(), reglages_geres(),
                            os.environ.get("CLAUDE_CONFIG_DIR"),
                            propositions=os.environ.get("THELIO_CONSOLE_PROPOSITIONS", "").lower() == "oui")
            res["dossier"] = dossier
            res["claude"] = bool(claude())
            res["diagnostic"] = {"console": version_console(), "claude": version_claude(), "systeme": sys.platform,
                                 "python": sys.version.split()[0], "liste_plugins": DIAG.get("liste_plugins", "")}
            SCAN.clear()
            SCAN.update(res)
            return self._json(res)
        if route in ("/api/apercu", "/api/appliquer"):
            actions, erreurs = lot(corps, catalogue)
            if erreurs:
                return self._json({"erreurs": erreurs}, 400)
            if route == "/api/apercu":
                return self._json(apercu(actions))
            with VERROU:
                if ETAT["en_cours"]:
                    return self._json({"erreur": "une application est déjà en cours"}, 409)
                ETAT.update(en_cours=True, resultats=[], total=len(actions), fini=False)
            threading.Thread(target=installer, args=(actions,), daemon=True).start()
            return self._json({"total": len(actions)})
        if route == "/api/parcourir":
            return self._json({"dossier": parcourir()})
        if route in ("/api/plan", "/api/installer"):
            erreurs = L.valider(corps, catalogue)
            if erreurs:
                return self._json({"erreurs": erreurs}, 400)
            actions = L.plan(corps, catalogue, RACINE, HOME, L.version_tuple(version_claude()))
            if route == "/api/plan":
                exe = claude() or "claude"
                return self._json({"actions": [
                    {**a, "affichage": " ".join([os.path.basename(exe)] + a["args"]) if a["type"] == "commande" else a["fichier"]}
                    for a in actions], "claude": bool(claude())})
            with VERROU:
                if ETAT["en_cours"]:
                    return self._json({"erreur": "une installation est déjà en cours"}, 409)
                ETAT.update(en_cours=True, resultats=[], total=len(actions), fini=False)
            threading.Thread(target=installer, args=(actions,), daemon=True).start()
            return self._json({"total": len(actions)})
        if route == "/api/progression":
            with VERROU:
                return self._json(dict(ETAT))
        if route == "/api/quitter":
            self._json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return None
        return self._envoyer(404, b"")


def surveiller(serveur) -> None:
    while True:
        time.sleep(60)
        with VERROU:
            occupe = ETAT["en_cours"]
        if not occupe and time.time() - DERNIERE[0] > INACTIVITE:
            serveur.shutdown()
            return


def port_libre() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def detacher(racine: str | None, dossier: str | None = None) -> int:
    """Relance la console dans un processus indépendant de Claude Code, puis rend la main."""
    port, jeton = port_libre(), secrets.token_urlsafe(24)
    args = [sys.executable, os.path.abspath(__file__), "--port", str(port), "--dossier", dossier or os.getcwd()]
    if racine:
        args += ["--racine", racine]
    env = dict(os.environ, THELIO_BOUTIQUE_JETON=jeton)
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
               "close_fds": True, "env": env, "cwd": HOME}
    if os.name == "nt":
        options["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    subprocess.Popen(args, **options)
    print(f"Console Thélio : http://127.0.0.1:{port}/#{jeton}")
    return 0


def main(argv: list[str] | None = None) -> int:
    global RACINE, SOURCE, LANCEMENT
    p = argparse.ArgumentParser(description="Console Thélio : configuration Claude Code et marketplace thelio")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--racine", help="dossier de la marketplace thelio")
    p.add_argument("--sans-navigateur", action="store_true")
    p.add_argument("--detache", action="store_true")
    p.add_argument("--dossier", help="référentiel proposé à l'ouverture (par défaut, le dossier courant)")
    args = p.parse_args(argv)
    if args.detache:
        return detacher(args.racine, args.dossier)
    lance = os.path.normpath(args.dossier or os.getcwd())
    LANCEMENT = lance if os.path.isdir(lance) and os.path.normcase(lance) != os.path.normcase(HOME) else ""
    RACINE, SOURCE = L.trouver_racine(ICI, args.racine, HOME)
    if not RACINE:
        print("Marketplace thelio introuvable : ajoute-la avec claude plugin marketplace add, "
              "ou passe --racine.", file=sys.stderr)
        return 2
    serveur = ThreadingHTTPServer(("127.0.0.1", args.port), Gestionnaire)
    url = f"http://127.0.0.1:{serveur.server_address[1]}/#{JETON}"
    print("Console Thélio : " + url, flush=True)
    print("Le scan ne fait que lire. Rien n'est écrit sans clic sur « Appliquer ». Arrêt seul après 30 minutes d'inactivité.", flush=True)
    if not args.sans_navigateur:
        webbrowser.open(url)
    threading.Thread(target=surveiller, args=(serveur,), daemon=True).start()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
