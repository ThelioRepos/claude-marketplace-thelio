"""Tests de la logique de l'installateur : catalogue, validation, plan, fusion, exécution."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "plugins", "thelio-socle", "boutique"))
sys.path.insert(0, os.path.join(RACINE, "plugins", "thelio-socle", "scripts"))

import boutique_premier_lancement as B  # noqa: E402
import logique as L  # noqa: E402


class Catalogue(unittest.TestCase):
    def setUp(self):
        self.cat = {a["id"]: a for a in L.charger_catalogue(RACINE)}

    def test_toutes_les_entrees_et_socle_impose(self):
        with open(os.path.join(RACINE, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            n = len(json.load(f)["plugins"])
        self.assertEqual(len(self.cat), n)
        self.assertTrue(self.cat["thelio-socle"]["impose"])
        self.assertFalse(self.cat["dbt"]["impose"])

    def test_composants_du_socle(self):
        c = self.cat["thelio-socle"]["composants"]
        self.assertIn("normes-thelio", c["skills"])
        self.assertIn("PreToolUse", c["hooks"])

    def test_types(self):
        self.assertEqual(self.cat["thelio-socle"]["type"], "garde-fous")
        self.assertEqual(self.cat["security-guidance"]["type"], "garde-fous")
        self.assertEqual(self.cat["mcp-tableau"]["type"], "connecteurs")
        self.assertEqual(self.cat["dbt"]["type"], "skills")
        self.assertEqual(self.cat["activite-live"]["type"], "r-et-d")

    def test_mcp_qui_ecrivent_signales(self):
        self.assertTrue(self.cat["mcp-collibra"]["ecrit"])
        self.assertTrue(self.cat["mcp-confluent"]["ecrit"])
        self.assertTrue(self.cat["azure"]["ecrit"])
        self.assertFalse(self.cat["mcp-powerbi-modeling"]["ecrit"])

    def test_config_secrete_marquee(self):
        cfg = {c["cle"]: c for c in self.cat["mcp-tableau"]["config"]}
        self.assertTrue(cfg["pat_valeur"]["sensible"])
        self.assertFalse(cfg["serveur"]["sensible"])


class Validation(unittest.TestCase):
    def setUp(self):
        self.cat = L.charger_catalogue(RACINE)
        self.tmp = tempfile.mkdtemp()

    def choix(self, **k):
        c = {"portee": "local", "dossier": self.tmp, "plugins": ["dbt"], "options": [], "source": RACINE}
        c.update(k)
        return c

    def test_choix_valide(self):
        self.assertEqual(L.valider(self.choix(), self.cat), [])

    def test_refus(self):
        self.assertTrue(L.valider(self.choix(portee="global"), self.cat))
        self.assertTrue(L.valider(self.choix(dossier="relatif"), self.cat))
        self.assertTrue(L.valider(self.choix(plugins=["inconnu"]), self.cat))
        self.assertTrue(L.valider(self.choix(plugins=["dbt & calc"]), self.cat))
        self.assertTrue(L.valider(self.choix(source="https://exemple.io/a b"), self.cat))
        self.assertTrue(L.valider(self.choix(config={"mcp-tableau": {"pat_valeur": "x"}}), self.cat))
        self.assertTrue(L.valider(self.choix(config={"mcp-tableau": {"serveur": "a&calc"}}), self.cat))

    def test_jumeaux_acceptes(self):
        self.assertEqual(L.valider(self.choix(portee="user", dossier=""), self.cat), [])
        self.assertEqual(L.valider(self.choix(source="https://dev.azure.com/thelio/P/_git/marketplace-claude"), self.cat), [])
        self.assertEqual(L.valider(self.choix(source="ThelioRepos/claude-marketplace-thelio#dev"), self.cat), [])
        self.assertEqual(L.valider(self.choix(source="https://dev.azure.com/thelio/P/_git/m#main"), self.cat), [])
        self.assertEqual(L.valider(self.choix(config={"mcp-tableau": {"serveur": "https://x.online.tableau.com"}}), self.cat), [])


class Plan(unittest.TestCase):
    def setUp(self):
        self.cat = L.charger_catalogue(RACINE)
        self.tmp = tempfile.mkdtemp()

    def test_socle_toujours_installe_en_premier_apres_la_marketplace(self):
        p = L.plan({"portee": "project", "dossier": self.tmp, "plugins": ["dbt"], "options": [], "source": RACINE},
                   self.cat, RACINE, "/home/x")
        self.assertEqual(p[0]["args"][:3], ["plugin", "marketplace", "add"])
        self.assertIn("thelio-socle@thelio", p[1]["args"])
        self.assertIn("dbt@thelio", p[2]["args"])
        self.assertTrue(all("--scope" in a["args"] and "project" in a["args"] for a in p))
        self.assertTrue(all(a["cwd"] == self.tmp for a in p))
        self.assertEqual(len(p), 3)

    def test_options_ecrivent_les_bons_fichiers(self):
        p = L.plan({"portee": "local", "dossier": self.tmp, "plugins": [], "source": RACINE,
                    "options": ["liste-refus", "mode-client", "anonymisation-demander"]}, self.cat, RACINE, "/h")
        fus = [a for a in p if a["type"] == "fusion"]
        self.assertEqual(fus[0]["fichier"], os.path.join(self.tmp, ".claude", "settings.local.json"))
        self.assertEqual(len(fus[0]["ajout"]["permissions"]["deny"]), 32)
        self.assertEqual(fus[0]["ajout"]["env"], {"THELIO_ANONYMISATION": "demander"})
        self.assertEqual(fus[1]["fichier"], os.path.join(self.tmp, ".claude", "thelio.json"))

    def test_mode_client_sur_le_poste_passe_par_env(self):
        p = L.plan({"portee": "user", "plugins": [], "source": RACINE, "options": ["mode-client"]}, self.cat, RACINE, "/h")
        fus = [a for a in p if a["type"] == "fusion"]
        self.assertEqual(fus[0]["fichier"], os.path.join("/h", ".claude", "settings.json"))
        self.assertEqual(fus[0]["ajout"], {"env": {"THELIO_MODE": "client"}})

    def test_config_passee_en_option(self):
        p = L.plan({"portee": "user", "plugins": ["mcp-qlik"], "source": RACINE, "options": [],
                    "config": {"mcp-qlik": {"tenant": "x.eu.qlikcloud.com"}}}, self.cat, RACINE, "/h")
        cfg = [a for a in p if a["libelle"] == "Configurer mcp-qlik"][0]
        self.assertEqual(json.loads(cfg["entree"]), {"tenant": "x.eu.qlikcloud.com"})
        self.assertNotIn("x.eu.qlikcloud.com", " ".join(cfg["args"]))
        libelles = [a["libelle"] for a in p]
        self.assertLess(libelles.index("Activer mcp-qlik"), libelles.index("Configurer mcp-qlik"))

    def test_marketplace_add_sans_json(self):
        p = L.plan({"portee": "user", "plugins": [], "source": RACINE, "options": []}, self.cat, RACINE, "/h")
        self.assertNotIn("--json", p[0]["args"])

    def test_claude_ancien_config_a_l_installation(self):
        p = L.plan({"portee": "user", "plugins": ["mcp-qlik"], "source": RACINE, "options": [],
                    "config": {"mcp-qlik": {"tenant": "x.eu.qlikcloud.com"}}}, self.cat, RACINE, "/h", (2, 1, 283))
        self.assertFalse(any("configure" in a["args"] for a in p if a["type"] == "commande"))
        inst = [a for a in p if a["libelle"] == "Installer mcp-qlik"][0]
        self.assertIn("tenant=x.eu.qlikcloud.com", inst["args"])
        self.assertEqual(L.version_tuple("2.1.283 (Claude Code)"), (2, 1, 283))

    def test_plugin_actif_par_defaut_pas_d_activation(self):
        p = L.plan({"portee": "user", "plugins": ["dbt"], "source": RACINE, "options": []}, self.cat, RACINE, "/h")
        self.assertFalse(any(a["args"][1] == "enable" for a in p if a["type"] == "commande"))


class Fusion(unittest.TestCase):
    def test_fusion_sans_perte_ni_doublon(self):
        a = {"permissions": {"deny": ["A"], "allow": ["X"]}, "model": "m"}
        r = L.fusionner(a, {"permissions": {"deny": ["A", "B"]}, "env": {"K": "v"}})
        self.assertEqual(r, {"permissions": {"deny": ["A", "B"], "allow": ["X"]}, "model": "m", "env": {"K": "v"}})
        self.assertEqual(a["permissions"]["deny"], ["A"])

    def test_ecriture_avec_sauvegarde_et_idempotente(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, ".claude", "settings.json")
        os.makedirs(os.path.dirname(f))
        with open(f, "w", encoding="utf-8") as h:
            json.dump({"model": "m"}, h)
        self.assertIn(".bak", L.ecrire_fusion(f, {"permissions": {"deny": ["A"]}}))
        self.assertTrue(os.path.exists(f + ".bak"))
        self.assertEqual(L.lire_reglages(f)["model"], "m")
        self.assertEqual(L.ecrire_fusion(f, {"permissions": {"deny": ["A"]}}), "déjà à jour")

    def test_json_invalide_rien_ecrit(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "s.json")
        with open(f, "w", encoding="utf-8") as h:
            h.write("{pas du json")
        with self.assertRaises(ValueError):
            L.ecrire_fusion(f, {"a": 1})
        self.assertFalse(os.path.exists(f + ".bak"))


class Execution(unittest.TestCase):
    def test_deja_active_tolere(self):
        def lancer(args, cwd, entree=None):
            return 1, '{"outcome":"failed","failureCode":"already_in_goal_state","message":"déjà"}', ""
        r = L.executer([{"type": "commande", "libelle": "a", "args": ["x"], "cwd": ".", "tolere": "already_in_goal_state"}], lancer)
        self.assertTrue(r[0]["ok"])

    def test_arret_si_la_marketplace_echoue(self):
        actions = [{"type": "commande", "libelle": "m", "args": ["a"], "cwd": "."},
                   {"type": "commande", "libelle": "p", "args": ["b"], "cwd": "."}]
        appels = []

        def lancer(args, cwd, entree=None):
            appels.append(args)
            return 1, '{"command":"add","outcome":"failed","message":"source invalide"}', ""
        r = L.executer(actions, lancer)
        self.assertEqual(len(appels), 1)
        self.assertEqual(r[0]["message"], "source invalide")
        self.assertEqual(r[1]["message"], "non lancé")

    def test_etapes_dependantes_non_lancees_apres_un_echec(self):
        actions = [{"type": "commande", "libelle": "m", "args": ["marketplace"], "cwd": "."},
                   {"type": "commande", "libelle": "Installer x", "args": ["install", "x"], "cwd": ".", "id": "installer:x"},
                   {"type": "commande", "libelle": "Activer x", "args": ["enable", "x"], "cwd": ".", "depend": "installer:x"},
                   {"type": "commande", "libelle": "Configurer x", "args": ["configure", "x"], "cwd": ".", "depend": "installer:x"},
                   {"type": "commande", "libelle": "Installer y", "args": ["install", "y"], "cwd": ".", "id": "installer:y"}]
        appels = []

        def lancer(args, cwd, entree=None):
            appels.append(args)
            if args == ["install", "x"]:
                return 1, '{"outcome":"failed","message":"node trop ancien"}', ""
            return 0, '{"outcome":"ok","message":"fait"}', ""
        r = L.executer(actions, lancer)
        self.assertNotIn(["enable", "x"], appels)
        self.assertNotIn(["configure", "x"], appels)
        self.assertIn(["install", "y"], appels)
        self.assertEqual([x["ok"] for x in r], [True, False, False, False, True])
        self.assertTrue(r[2]["non_lance"] and r[3]["non_lance"])
        self.assertFalse(r[1].get("non_lance"))
        self.assertIn("Installer x", r[2]["message"])

    def test_plan_lie_activation_et_configuration_a_l_installation(self):
        cat = L.charger_catalogue(RACINE)
        choix = {"portee": "user", "source": RACINE, "plugins": ["mcp-tableau"], "options": [],
                 "config": {"mcp-tableau": {k: "v" for k in [c["cle"] for c in {a["id"]: a for a in cat}["mcp-tableau"]["config"] if not c["sensible"]]}}}
        actions = L.plan(choix, cat, RACINE, tempfile.gettempdir())
        ids = {a.get("id") for a in actions}
        dependantes = [a for a in actions if a.get("depend")]
        self.assertTrue(dependantes)
        for a in dependantes:
            self.assertIn(a["depend"], ids)
            self.assertIn("mcp-tableau", a["depend"])

    def test_resultat_json_lu_sur_la_derniere_ligne(self):
        def lancer(args, cwd, entree=None):
            return 0, 'texte\n{"command":"install","outcome":"ok","message":"Successfully installed"}\n', ""
        r = L.executer([{"type": "commande", "libelle": "p", "args": ["b"], "cwd": "."}], lancer)
        self.assertTrue(r[0]["ok"])

    def test_echec_json_malgre_code_zero(self):
        def lancer(args, cwd, entree=None):
            return 0, '{"outcome":"failed","message":"refusé"}', ""
        r = L.executer([{"type": "commande", "libelle": "p", "args": ["b"], "cwd": "."}], lancer)
        self.assertFalse(r[0]["ok"])

    def test_echec_texte_montre_la_sortie_erreur(self):
        def lancer(args, cwd, entree=None):
            return 1, "Adding marketplace…\n", "× Failed to add marketplace: source doesn't match\n"
        r = L.executer([{"type": "commande", "libelle": "m", "args": ["a"], "cwd": "."}], lancer)
        self.assertIn("source doesn't match", r[0]["message"])


class Racine(unittest.TestCase):
    def test_depot_trouve_depuis_le_plugin(self):
        ici = os.path.join(RACINE, "plugins", "thelio-socle", "boutique")
        racine, source = L.trouver_racine(ici, None, tempfile.mkdtemp())
        self.assertEqual(os.path.realpath(racine), os.path.realpath(RACINE))
        self.assertEqual(source, racine)

    def test_marketplace_enregistree_dans_claude_code(self):
        home = tempfile.mkdtemp()
        os.makedirs(os.path.join(home, ".claude", "plugins"))
        with open(os.path.join(home, ".claude", "plugins", "known_marketplaces.json"), "w", encoding="utf-8") as f:
            json.dump({"thelio": {"source": {"source": "git", "url": "https://dev.azure.com/thelio/P/_git/m"},
                                  "installLocation": RACINE}}, f)
        ancien = os.environ.pop("CLAUDE_CONFIG_DIR", None)
        try:
            racine, source = L.trouver_racine(os.path.join(home, "a", "b", "c"), None, home)
        finally:
            if ancien is not None:
                os.environ["CLAUDE_CONFIG_DIR"] = ancien
        self.assertEqual(racine, os.path.abspath(RACINE))
        self.assertEqual(source, "https://dev.azure.com/thelio/P/_git/m")

    def test_ref_github_conservee(self):
        home = tempfile.mkdtemp()
        os.makedirs(os.path.join(home, ".claude", "plugins"))
        with open(os.path.join(home, ".claude", "plugins", "known_marketplaces.json"), "w", encoding="utf-8") as f:
            json.dump({"thelio": {"source": {"source": "github", "repo": "ThelioRepos/claude-marketplace-thelio",
                                             "ref": "dev"}, "installLocation": RACINE}}, f)
        ancien = os.environ.pop("CLAUDE_CONFIG_DIR", None)
        try:
            source = L.trouver_racine(os.path.join(home, "a", "b", "c"), None, home)[1]
        finally:
            if ancien is not None:
                os.environ["CLAUDE_CONFIG_DIR"] = ancien
        self.assertEqual(source, "ThelioRepos/claude-marketplace-thelio#dev")

    def test_introuvable(self):
        home = tempfile.mkdtemp()
        self.assertEqual(L.trouver_racine(os.path.join(home, "a", "b", "c"), None, home)[0], "")


class PremierLancement(unittest.TestCase):
    def test_une_seule_fois_et_seulement_au_demarrage(self):
        d = tempfile.mkdtemp()
        repere = os.path.join(d, "boutique-ouverte")
        self.assertTrue(B.doit_ouvrir({"source": "startup"}, {}, repere))
        self.assertFalse(B.doit_ouvrir({"source": "resume"}, {}, repere))
        self.assertFalse(B.doit_ouvrir({"source": "startup"}, {"CI": "true"}, repere))
        self.assertFalse(B.doit_ouvrir({"source": "startup"}, {"THELIO_BOUTIQUE": "non"}, repere))
        open(repere, "w").close()
        self.assertFalse(B.doit_ouvrir({"source": "startup"}, {}, repere))


if __name__ == "__main__":
    unittest.main()
