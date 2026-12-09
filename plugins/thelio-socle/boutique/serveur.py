"""Boutique et installateur de la marketplace thelio.

    python serveur.py                   ouvre la boutique dans le navigateur
    python serveur.py --detache         lance la boutique en arrière-plan, affiche l'adresse et rend la main
    python serveur.py --racine <dir>    dossier de la marketplace (sinon trouvé automatiquement)
    python serveur.py --sans-navigateur

Lancée automatiquement une fois, au premier démarrage de Claude Code après
l'installation du socle (hook SessionStart), puis avec /thelio-socle:boutique.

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
SOCLE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(SOCLE, "scripts"))

import logique as L  # noqa: E402
from regles import MESSAGES  # noqa: E402

PAGE = os.path.join(ICI, "page", "index.html")
LOGO = os.path.join(ICI, "page", "logo.png")
HOME = os.path.expanduser("~")
JETON = os.environ.pop("THELIO_BOUTIQUE_JETON", "") or secrets.token_urlsafe(24)
ETAT = {"en_cours": False, "resultats": [], "total": 0, "fini": False}
VERROU = threading.Lock()
RACINE = ""
SOURCE = ""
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


def installes(dossier: str | None) -> list[dict]:
    try:
        code, out, _ = lancer(["plugin", "list", "--json"], dossier if dossier and os.path.isdir(dossier) else HOME, delai=60)
        if code != 0 or not out.strip():
            return []
        try:
            data = json.loads(out)
        except ValueError:
            data = json.loads(out.strip().splitlines()[-1])
        return [{"id": d.get("id", ""), "scope": d.get("scope", ""), "enabled": d.get("enabled", False),
                 "version": d.get("version", "")} for d in data if isinstance(d, dict)]
    except Exception:  # noqa: BLE001
        return []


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
                "catalogue": catalogue, "options": L.OPTIONS, "regles": MESSAGES, "exemples": exemples_garde(),
                "refus": deny, "claude": version_claude(), "installes": installes(dossier),
                "reglages_geres": reglages_geres(), "racine": RACINE, "source": SOURCE, "home": HOME,
            })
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


def detacher(racine: str | None) -> int:
    """Relance la boutique dans un processus indépendant de Claude Code, puis rend la main."""
    port, jeton = port_libre(), secrets.token_urlsafe(24)
    args = [sys.executable, os.path.abspath(__file__), "--port", str(port)]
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
    print(f"Boutique Thélio : http://127.0.0.1:{port}/#{jeton}")
    return 0


def main(argv: list[str] | None = None) -> int:
    global RACINE, SOURCE
    p = argparse.ArgumentParser(description="Boutique et installateur de la marketplace thelio")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--racine", help="dossier de la marketplace thelio")
    p.add_argument("--sans-navigateur", action="store_true")
    p.add_argument("--detache", action="store_true")
    args = p.parse_args(argv)
    if args.detache:
        return detacher(args.racine)
    RACINE, SOURCE = L.trouver_racine(ICI, args.racine, HOME)
    if not RACINE:
        print("Marketplace thelio introuvable : ajoute-la avec claude plugin marketplace add, "
              "ou passe --racine.", file=sys.stderr)
        return 2
    serveur = ThreadingHTTPServer(("127.0.0.1", args.port), Gestionnaire)
    url = f"http://127.0.0.1:{serveur.server_address[1]}/#{JETON}"
    print("Boutique Thélio : " + url, flush=True)
    print("Rien n'est installé sans clic sur « Installer ». Arrêt seul après 30 minutes d'inactivité.", flush=True)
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
