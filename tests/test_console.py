"""Tests de la console : inventaire en lecture seule, corrections, diff réel et application."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "plugins", "thelio", "console"))

import inventaire as I  # noqa: E402
import logique as L  # noqa: E402

with open(os.path.join(RACINE, "plugins", "thelio-socle", "config", "liste-refus.json"), encoding="utf-8") as f:
    REFUS = json.load(f)["permissions"]["deny"]


def ecrire(chemin: str, contenu) -> None:
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(contenu if isinstance(contenu, str) else json.dumps(contenu, indent=2))


def lire(chemin: str) -> str:
    with open(chemin, encoding="utf-8") as f:
        return f.read()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.dossier = os.path.join(self.tmp, "mission")
        self.reglages_poste = {
            "permissions": {"allow": ["Bash(*)", "Read(**)"]},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                {"type": "command", "command": "powershell -File ~/scripts/journal.ps1"}]}]},
        }
        ecrire(os.path.join(self.home, ".claude", "settings.json"), self.reglages_poste)
        ecrire(os.path.join(self.home, ".claude.json"), {
            "mcpServers": {"github": {"type": "http", "url": "https://exemple.invalid/mcp"}},
            "projects": {self.dossier: {"mcpServers": {}}}, "autreCle": {"historique": ["secret"]}})
        ecrire(os.path.join(self.home, ".claude", "skills", "notes", "SKILL.md"), "---\nname: notes\n---\nCorps\n")
        ecrire(os.path.join(self.home, ".claude", "agents", "relecteur.md"), "---\nname: relecteur\n---\n")
        ecrire(os.path.join(self.dossier, ".git", "HEAD"), "ref: refs/heads/main\n")
        ecrire(os.path.join(self.dossier, ".mcp.json"), {"mcpServers": {"snowflake": {
            "command": "uvx", "args": ["snowflake-labs-mcp"], "env": {"SNOWFLAKE_PASSWORD": "ne-pas-afficher"}}}})
        ecrire(os.path.join(self.dossier, ".claude", "settings.json"), {"enabledPlugins": {"dbt@thelio": True}})
        ecrire(os.path.join(self.dossier, "CLAUDE.md"), "# Projet\n")
        self.cat = L.charger_catalogue(RACINE)
        self.installes = [{"id": "thelio-socle@thelio", "scope": "user", "enabled": True, "version": "0.0.1"},
                          {"id": "dbt@thelio", "scope": "project", "enabled": True, "version": "0.0.1"}]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def scan(self, dossier="__defaut__"):
        d = self.dossier if dossier == "__defaut__" else dossier
        return I.scanner(d, self.home, self.installes, self.cat, REFUS, propositions=True)

    def el(self, scan, eid):
        return next(e for e in scan["elements"] if e["id"] == eid)


class Inventaire(Fixture):
    def test_premier_point_connecteur_qui_ecrit_sans_mode_client(self):
        s = self.scan()
        self.assertEqual(s["nature"], "git")
        self.assertEqual(s["points"][0], "mcp:depot:snowflake")
        e = self.el(s, "mcp:depot:snowflake")
        self.assertEqual(e["etat"], "warn")
        self.assertIn(["Mode client détecté", "Absent", ""], e["preuves"])
        self.assertEqual(e["corrections"][0]["id"], "mode-client")
        self.assertEqual(e["corrections"][0]["portee"], "depot")

    def test_aucune_valeur_secrete_dans_l_inventaire(self):
        texte = json.dumps(self.scan(), ensure_ascii=False)
        self.assertNotIn("ne-pas-afficher", texte)
        self.assertNotIn("historique", texte)
        self.assertIn("SNOWFLAKE_PASSWORD", texte)

    def test_points_du_poste(self):
        s = self.scan()
        ids = s["points"]
        self.assertIn("allow:poste:Bash(*)", ids)
        self.assertIn("refus", ids)
        self.assertTrue(any(i.startswith("hook:poste:PreToolUse") for i in ids))
        c = I.corrections(s)
        # Par défaut le projet ; le PC entier seulement sur choix explicite.
        self.assertEqual(c["refus"]["portee"], "depot")
        self.assertEqual(c["refus"]["fichier"], os.path.join(self.dossier, ".claude", "settings.json"))
        self.assertEqual(c["refus-poste"]["portee"], "poste")
        self.assertEqual(c["retirer:allow:poste:Bash(*)"]["portee"], "poste")

    def test_mises_a_jour_proposees(self):
        s = self.scan()
        self.assertEqual(self.el(s, "socle")["etat"], "maj")
        self.assertEqual(self.el(s, "plugin:dbt@thelio")["etat"], "maj")
        self.assertIn("maj:dbt", I.corrections(s))
        self.assertEqual(I.corrections(s)["maj:dbt"]["portee"], "depot")

    def test_mode_client_actif_leve_le_point(self):
        ecrire(os.path.join(self.dossier, ".claude", "thelio.json"), {"mode": "client"})
        s = self.scan()
        self.assertNotIn("mcp:depot:snowflake", s["points"])
        self.assertTrue(s["mode_client"])

    def test_dossier_non_versionne_tout_reste_local(self):
        shutil.rmtree(os.path.join(self.dossier, ".git"))
        s = self.scan()
        self.assertEqual(s["nature"], "local")
        self.assertEqual(I.corrections(s)["mode-client"]["portee"], "local")

    def test_poste_seul(self):
        s = self.scan(dossier=None)
        self.assertEqual(s["nature"], "poste")
        self.assertFalse(any(e["origine"] == "depot" for e in s["elements"] if e["couche"] == "conn"))
        self.assertEqual(I.corrections(s).get("mode-client"), None)

    def test_dossier_sous_le_profil_chemins_relatifs_au_dossier(self):
        dossier = os.path.join(self.home, "missions", "entrepot")
        ecrire(os.path.join(dossier, ".mcp.json"), {"mcpServers": {"snowflake": {"command": "uvx"}}})
        s = self.scan(dossier=dossier)
        e = self.el(s, "mcp:depot:snowflake")
        self.assertEqual(e["preuves"][0][1], ".mcp.json")
        lus = {x["libelle"]: x["chemin"] for x in s["lus"]}
        self.assertEqual(lus["Réglages du poste"], os.path.join("~", ".claude", "settings.json"))

    def test_reglages_en_clair_pour_l_inventaire(self):
        ecrire(os.path.join(self.dossier, ".claude", "settings.local.json"), {
            "permissions": {"ask": ["Bash(git push:*)"], "deny": REFUS[:3] + ["WebFetch"], "defaultMode": "acceptEdits",
                            "additionalDirectories": [os.path.join(self.dossier, "..", "partage")]},
            "env": {"JETON_API": "ne-pas-afficher"}})
        s = self.scan()
        r = {x["origine"]: x for x in s["reglages"]}
        self.assertEqual(r["poste"]["allow"], ["Bash(*)", "Read(**)"])
        self.assertEqual(r["poste"]["hooks"][0]["evenement"], "PreToolUse")
        self.assertEqual(r["depot"]["plugins"], {"dbt@thelio": True})
        self.assertEqual(r["local"]["mode"], "acceptEdits")
        self.assertEqual(r["local"]["ask"], ["Bash(git push:*)"])
        self.assertEqual(r["local"]["deny_thelio"], 3)
        self.assertEqual(r["local"]["env"], ["JETON_API"])
        self.assertEqual(r["local"]["fichier"], os.path.join(".claude", "settings.local.json"))
        self.assertNotIn("ne-pas-afficher", json.dumps(s))

    def test_plugin_synchronise_et_version_inconnue(self):
        self.installes += [{"id": "outil@synced", "scope": "synced", "enabled": True, "version": "1.0.0"},
                           {"id": "revue@claude-plugins-official", "scope": "project", "enabled": False, "version": "unknown"}]
        s = self.scan()
        sy = self.el(s, "plugin:outil@synced")
        self.assertEqual(sy["origine"], "poste")
        self.assertIn(["Portée", "Synchronisé depuis ton compte Claude", ""], sy["preuves"])
        self.assertNotIn("alt", sy)
        self.assertEqual(self.el(s, "plugin:revue@claude-plugins-official")["titre"], "revue")

    def test_telemetrie_du_poste_signalee_sans_valeur(self):
        self.reglages_poste["env"] = {"CLAUDE_CODE_ENABLE_TELEMETRY": "1", "OTEL_EXPORTER_OTLP_ENDPOINT": "https://collecte.invalid",
                                      "AUTRE": "x"}
        ecrire(os.path.join(self.home, ".claude", "settings.json"), self.reglages_poste)
        s = I.scanner(self.dossier, self.home, self.installes, self.cat, REFUS)
        p = self.el(s, "fichier:poste")
        self.assertTrue(p["sort"])
        self.assertIn("OTEL_EXPORTER_OTLP_ENDPOINT", json.dumps(p["preuves"]))
        self.assertNotIn("collecte.invalid", json.dumps(s))
        self.assertFalse(self.el(s, "fichier:depot")["sort"])

    def test_actions_description_et_pouvoirs(self):
        ecrire(os.path.join(self.home, ".claude", "skills", "notes", "SKILL.md"),
               "---\nname: notes\ndescription: Résume une réunion.\nallowed-tools: Read, Bash\n---\nCorps\n")
        plug = os.path.join(self.tmp, "cache", "dbt")
        ecrire(os.path.join(plug, ".claude-plugin", "plugin.json"), {"name": "dbt", "description": "Modèles dbt."})
        ecrire(os.path.join(plug, "hooks", "hooks.json"), {"hooks": {}})
        ecrire(os.path.join(plug, "skills", "a", "SKILL.md"), "x")
        self.installes[1]["installPath"] = plug
        s = I.scanner(self.dossier, self.home, self.installes, self.cat, REFUS)
        sk = self.el(s, "skill:poste:notes")
        self.assertEqual(sk["desc"], "Résume une réunion.")
        self.assertEqual(sk["pouvoirs"], ["Peut lancer des commandes (Bash)"])
        pc = next(a for a in sk["actions"] if a["groupe"] == "pc")
        self.assertEqual(pc["op"], {"op": "corbeille", "chemin": os.path.join(self.home, ".claude", "skills", "notes")})
        self.assertEqual(pc["portee"], "poste")
        dbt = self.el(s, "plugin:dbt@thelio")
        self.assertEqual(dbt["desc"], "Modèles dbt.")
        self.assertIn("S'exécute automatiquement (hooks)", dbt["pouvoirs"])
        ids = {a["id"]: a for a in dbt["actions"]}
        self.assertEqual(ids["retirer-moi:dbt@thelio"]["portee"], "local")
        self.assertEqual(ids["retirer-equipe:dbt@thelio"]["op"]["etapes"][1]["args"],
                         ["plugin", "uninstall", "dbt@thelio", "--scope", "project", "--json"])
        self.assertIn("retirer-equipe:mcp:depot:snowflake", I.corrections(s))
        self.assertEqual(self.el(s, "agent:poste:relecteur.md")["pouvoirs"], ["Tous les outils de Claude (aucune liste d'outils)"])

    def test_mettre_de_cote_deplace_sans_effacer(self):
        sk = os.path.join(self.home, ".claude", "skills", "notes")
        msg = L.mettre_de_cote(sk, self.home)
        self.assertFalse(os.path.exists(sk))
        self.assertIn("corbeille", msg)
        cor = os.path.join(self.home, ".thelio", "corbeille")
        self.assertTrue(any(os.path.isfile(os.path.join(r, "SKILL.md")) for r, _, _ in os.walk(cor)))

    def test_poste_seul_refus_sur_le_poste(self):
        c = I.corrections(self.scan(None))
        self.assertEqual(c["refus"]["portee"], "poste")
        self.assertNotIn("refus-poste", c)

    def test_sans_propositions_par_defaut(self):
        s = I.scanner(self.dossier, self.home, self.installes, self.cat, REFUS)
        self.assertEqual(s["points"], [])
        self.assertFalse(any(e["corrections"] for e in s["elements"]))
        # rien n'est proposé, mais chaque élément garde ses actions, à choisir explicitement
        self.assertIn("retirer-moi:dbt@thelio", [a["id"] for a in self.el(s, "plugin:dbt@thelio")["actions"]])
        self.assertFalse(any(e.get("alt") or e["etat"] in ("warn", "maj") for e in s["elements"]))
        self.assertEqual(self.el(s, "refus")["titre"], "Liste de refus Thélio : absente")
        self.assertTrue(self.el(s, "mcp:depot:snowflake")["ecrit"])

    def test_detecter(self):
        self.assertTrue(I.detecter(self.dossier)["ok"])
        self.assertEqual(I.detecter(self.dossier)["nature"], "git")
        self.assertFalse(I.detecter(os.path.join(self.tmp, "absent"))["ok"])
        self.assertFalse(I.detecter("relatif")["ok"])

    def test_json_illisible_signale_sans_planter(self):
        ecrire(os.path.join(self.dossier, ".claude", "settings.json"), "{ pas du json")
        s = self.scan()
        self.assertEqual(self.el(s, "fichier:depot")["etat"], "warn")


class Corrections(Fixture):
    def test_retirer_bash_et_hook_garde_le_reste(self):
        s = self.scan()
        c = I.corrections(s)
        hook = next(k for k in c if k.startswith("retirer:hook:poste"))
        ops = [c["retirer:allow:poste:Bash(*)"]["op"], c[hook]["op"]]
        res = L.appliquer_ops(self.reglages_poste, ops)
        self.assertEqual(res["permissions"]["allow"], ["Read(**)"])
        self.assertNotIn("hooks", res)

    def test_ajouter_liste_et_retirer_cle(self):
        res = L.appliquer_ops({"permissions": {"defaultMode": "bypassPermissions", "allow": []}}, [
            {"op": "retirer_cle", "chemin": ["permissions", "defaultMode"]},
            {"op": "ajouter_liste", "chemin": ["disabledMcpjsonServers"], "valeur": "snowflake"},
            {"op": "ajouter_liste", "chemin": ["disabledMcpjsonServers"], "valeur": "snowflake"}])
        self.assertEqual(res, {"permissions": {"allow": []}, "disabledMcpjsonServers": ["snowflake"]})

    def test_apercu_montre_le_vrai_diff_sans_ecrire(self):
        chemin = os.path.join(self.home, ".claude", "settings.json")
        avant = lire(chemin)
        a = L.apercu_fichier(chemin, [{"op": "retirer_liste", "chemin": ["permissions", "allow"], "valeur": "Bash(*)"}])
        self.assertIn('-      "Bash(*)",', a["diff"])
        self.assertEqual(lire(chemin), avant)

    def test_apercu_refus_complet(self):
        chemin = os.path.join(self.home, ".claude", "settings.json")
        a = L.apercu_fichier(chemin, [{"op": "fusion", "ajout": {"permissions": {"deny": REFUS}}}])
        ajouts = [l for l in a["diff"] if l.startswith("+") and "Bash(" in l or l.startswith("+") and "Read(" in l]
        self.assertGreaterEqual(len(ajouts), len(REFUS))

    def test_ecrire_ops_garde_une_copie(self):
        chemin = os.path.join(self.home, ".claude", "settings.json")
        msg = L.ecrire_ops(chemin, [{"op": "retirer_liste", "chemin": ["permissions", "allow"], "valeur": "Bash(*)"}])
        self.assertIn(".bak", msg)
        self.assertTrue(os.path.exists(chemin + ".bak"))
        self.assertEqual(L.lire_reglages(chemin)["permissions"]["allow"], ["Read(**)"])

    def test_pas_de_bak_dans_un_depot(self):
        chemin = os.path.join(self.dossier, ".claude", "settings.json")
        ancien = os.environ.get("HOME"), os.environ.get("USERPROFILE")
        os.environ["HOME"] = os.environ["USERPROFILE"] = self.home
        try:
            msg = L.ecrire_ops(chemin, [{"op": "retirer_cle", "chemin": ["enabledPlugins", "dbt@thelio"]}])
        finally:
            for k, v in zip(("HOME", "USERPROFILE"), ancien):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertFalse(os.path.exists(chemin + ".bak"))
        self.assertIn(os.path.join(self.home, ".thelio", "sauvegardes"), msg)
        self.assertEqual(L.lire_reglages(chemin)["enabledPlugins"], {})

    def test_etape_facultative_ne_fait_pas_echouer_le_lot(self):
        def lancer(args, cwd, entree=None):
            return 1, '{"outcome":"failed","failureCode":"not_installed","message":"not found in installed plugins"}', ""
        r = L.executer([{"type": "commande", "libelle": "nettoyer", "args": ["plugin", "uninstall"], "cwd": self.tmp,
                         "bloquant": False, "facultatif": True}], lancer)
        self.assertTrue(r[0]["ok"])
        self.assertIn("not found in installed plugins", r[0]["message"])

    def test_desinstaller_un_plugin_du_depot_retire_son_entree(self):
        self.installes[1]["enabled"] = False  # « Activé : Non » selon claude plugin list, réglages du projet : oui
        s = I.scanner(self.dossier, self.home, self.installes, self.cat, REFUS)
        dbt = self.el(s, "plugin:dbt@thelio")
        self.assertIn("Oui (réglage de l'équipe)", json.dumps(dbt["preuves"], ensure_ascii=False))
        a = next(x for x in dbt["actions"] if x["id"] == "retirer-equipe:dbt@thelio")
        self.assertEqual(a["op"]["op"], "suite")
        self.assertEqual(a["op"]["etapes"][0]["chemin"], ["enabledPlugins", "dbt@thelio"])
        self.assertTrue(a["op"]["etapes"][1]["facultatif"])

    def test_nouveau_fichier_mode_client(self):
        cible = os.path.join(self.dossier, ".claude", "thelio.json")
        a = L.apercu_fichier(cible, [{"op": "fusion", "ajout": {"mode": "client"}}])
        self.assertTrue(a["nouveau"])
        self.assertIn('+  "mode": "client"', a["diff"])
        L.executer([{"type": "edition", "libelle": "mode", "fichier": cible, "ops": [{"op": "fusion", "ajout": {"mode": "client"}}]}],
                   lambda *a: (0, "", ""))
        self.assertEqual(L.lire_reglages(cible), {"mode": "client"})

    def test_une_mise_a_jour_qui_echoue_ne_bloque_pas_le_lot(self):
        actions = [{"type": "commande", "libelle": "maj", "args": ["plugin", "update", "x@thelio"], "cwd": self.tmp, "bloquant": False},
                   {"type": "commande", "libelle": "maj2", "args": ["plugin", "update", "y@thelio"], "cwd": self.tmp, "bloquant": False}]
        r = L.executer(actions, lambda args, cwd, e=None: (1, "", "échec") if "x@thelio" in args else (0, "", ""))
        self.assertEqual([x["ok"] for x in r], [False, True])


class Matrice(Fixture):
    """Pour chaque élément : mettre ou retirer pour moi, pour l'équipe, ou de tout le PC."""

    def acts(self, s, eid):
        return {a["groupe"]: a for a in self.el(s, eid)["actions"] if a.get("groupe")}

    def test_installation_d_un_autre_dossier_ignoree(self):
        autre = os.path.join(self.tmp, "autre-mission")
        self.installes += [{"id": "gitlab@claude-plugins-official", "scope": "project", "enabled": False, "projectPath": autre},
                           {"id": "data@claude-plugins-official", "scope": "local", "enabled": False, "projectPath": autre}]
        s = self.scan()
        ids = [e["id"] for e in s["elements"]]
        self.assertNotIn("plugin:gitlab@claude-plugins-official", ids)
        self.assertNotIn("plugin:data@claude-plugins-official", ids)
        self.assertEqual(s["installes_autres_dossiers"], 2)

    def test_installation_de_ce_dossier_gardee(self):
        self.installes[1]["projectPath"] = self.dossier + os.sep
        self.assertIn("plugin:dbt@thelio", [e["id"] for e in self.scan()["elements"]])

    def test_plugin_de_l_equipe(self):
        a = self.acts(self.scan(), "plugin:dbt@thelio")
        self.assertEqual(a["moi"]["libelle"], "Retirer pour moi")
        self.assertEqual(a["moi"]["op"], {"op": "fusion", "ajout": {"enabledPlugins": {"dbt@thelio": False}}})
        self.assertEqual(a["equipe"]["libelle"], "Retirer pour l'équipe")
        self.assertNotIn("pc", a)

    def test_retire_pour_moi_puis_remis(self):
        ecrire(os.path.join(self.dossier, ".claude", "settings.local.json"), {"enabledPlugins": {"dbt@thelio": False}})
        s = self.scan()
        e = self.el(s, "plugin:dbt@thelio")
        self.assertTrue(e["off"])
        self.assertIn(["moi", "Retiré pour toi"], e["etats"])
        a = self.acts(s, "plugin:dbt@thelio")
        self.assertEqual(a["moi"]["libelle"], "Mettre pour moi")
        self.assertEqual(a["moi"]["op"]["etapes"][0]["ajout"], {"enabledPlugins": {"dbt@thelio": True}})

    def test_retire_partout_n_apparait_plus(self):
        # l'équipe l'a retiré, l'installation a été nettoyée, il ne reste que « retiré pour moi »
        ecrire(os.path.join(self.dossier, ".claude", "settings.json"), {"enabledPlugins": {}})
        ecrire(os.path.join(self.dossier, ".claude", "settings.local.json"), {"enabledPlugins": {"dbt@thelio": False}})
        self.assertNotIn("plugin:dbt@thelio", [e["id"] for e in I.scanner(self.dossier, self.home, self.installes[:1], self.cat, REFUS)["elements"]])

    def test_plugin_pour_moi_seulement(self):
        ecrire(os.path.join(self.dossier, ".claude", "settings.local.json"), {"enabledPlugins": {"outil@x": True}})
        self.installes.append({"id": "outil@x", "scope": "local", "enabled": True, "projectPath": self.dossier})
        s = self.scan()
        self.assertEqual(self.el(s, "plugin:outil@x")["origine"], "local")
        a = self.acts(s, "plugin:outil@x")
        self.assertEqual([x["op"] for x in a["moi"]["op"]["etapes"]],
                         ["retirer_cle", "commande"])
        self.assertEqual(a["moi"]["op"]["etapes"][1]["args"][3:5], ["--scope", "local"])
        self.assertEqual(a["equipe"]["libelle"], "Mettre pour l'équipe")
        self.assertEqual(a["equipe"]["portee"], "depot")

    def test_plugin_du_pc(self):
        self.installes.append({"id": "outil@x", "scope": "user", "enabled": True})
        a = self.acts(self.scan(), "plugin:outil@x")
        self.assertEqual(a["moi"]["op"], {"op": "fusion", "ajout": {"enabledPlugins": {"outil@x": False}}})
        self.assertEqual(a["pc"]["op"]["args"], ["plugin", "uninstall", "outil@x", "--scope", "user", "--json"])

    def test_skill_et_agent(self):
        ecrire(os.path.join(self.dossier, ".claude", "agents", "revue.md"), "---\nname: revue\n---\n")
        ecrire(os.path.join(self.dossier, ".claude", "settings.local.json"), {"skillOverrides": {"notes": "off"}})
        s = self.scan()
        sk = self.acts(s, "skill:poste:notes")
        self.assertEqual(sk["moi"]["libelle"], "Remettre pour moi")
        self.assertEqual(sk["moi"]["op"], {"op": "retirer_cle", "chemin": ["skillOverrides", "notes"]})
        self.assertEqual(sk["equipe"]["op"], {"op": "copier", "source": os.path.join(self.home, ".claude", "skills", "notes"),
                                              "cible": os.path.join(self.dossier, ".claude", "skills", "notes")})
        self.assertTrue(self.el(s, "skill:poste:notes")["off"])
        ag = self.acts(s, "agent:depot:revue.md")
        self.assertEqual(ag["moi"]["op"], {"op": "ajouter_liste", "chemin": ["permissions", "deny"], "valeur": "Agent(revue)"})
        self.assertEqual(ag["equipe"]["op"]["op"], "corbeille")
        self.assertNotIn("pc", ag)

    def test_connecteurs(self):
        cj = json.loads(lire(os.path.join(self.home, ".claude.json")))
        cj["projects"][self.dossier]["mcpServers"] = {"base": {"command": "uvx", "args": ["base-mcp"], "env": {"JETON": "valeur-secrete"}}}
        ecrire(os.path.join(self.home, ".claude.json"), cj)
        s = self.scan()
        loc = self.acts(s, "mcp:local:base")
        self.assertEqual(loc["moi"]["op"]["args"], ["mcp", "remove", "base", "-s", "local"])
        self.assertEqual(loc["equipe"]["op"]["ajout"]["mcpServers"]["base"]["env"], {"JETON": "${JETON}"})
        self.assertNotIn("valeur-secrete", json.dumps(s))
        dep = self.acts(s, "mcp:depot:snowflake")
        self.assertEqual(dep["moi"]["op"], {"op": "ajouter_liste", "chemin": ["disabledMcpjsonServers"], "valeur": "snowflake"})
        self.assertEqual(dep["equipe"]["op"], {"op": "retirer_cle", "chemin": ["mcpServers", "snowflake"]})
        pc = self.acts(s, "mcp:poste:github")
        self.assertEqual(pc["moi"]["op"]["valeur"], "mcp__github")
        self.assertEqual(pc["pc"]["op"]["args"], ["mcp", "remove", "github", "-s", "user"])
        self.assertEqual(pc["equipe"]["op"]["ajout"]["mcpServers"]["github"]["url"], "https://exemple.invalid/mcp")

    def test_connecteur_avec_en_tetes_pas_partage(self):
        cj = json.loads(lire(os.path.join(self.home, ".claude.json")))
        cj["mcpServers"]["github"]["headers"] = {"Authorization": "Bearer jeton-secret"}
        ecrire(os.path.join(self.home, ".claude.json"), cj)
        s = self.scan()
        self.assertNotIn("equipe", self.acts(s, "mcp:poste:github"))
        self.assertNotIn("jeton-secret", json.dumps(s))

    def test_copier_ne_remplace_rien(self):
        src = os.path.join(self.home, ".claude", "skills", "notes")
        cible = os.path.join(self.dossier, ".claude", "skills", "notes")
        r = L.executer([{"type": "copier", "libelle": "c", "source": src, "cible": cible}], lambda *a: (0, "", ""))
        self.assertTrue(r[0]["ok"])
        self.assertTrue(os.path.isfile(os.path.join(cible, "SKILL.md")))
        self.assertTrue(os.path.isdir(src))
        r = L.executer([{"type": "copier", "libelle": "c", "source": src, "cible": cible}], lambda *a: (0, "", ""))
        self.assertFalse(r[0]["ok"])


if __name__ == "__main__":
    unittest.main()
