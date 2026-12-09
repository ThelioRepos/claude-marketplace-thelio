"""Tests de gouvernance : réglages gérés d'exemple, Codex, et outils/verifier.py."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "outils"))

import verifier  # noqa: E402


def lire(chemin: str) -> dict:
    with open(os.path.join(RACINE, chemin), encoding="utf-8") as f:
        return json.load(f)


class ReglagesGeres(unittest.TestCase):
    def setUp(self):
        self.m = lire("gouvernance/managed-settings.example.json")
        self.mp = lire(".claude-plugin/marketplace.json")

    def test_liste_de_refus_identique_a_celle_du_socle(self):
        attendu = lire("plugins/thelio-socle/config/liste-refus.json")["permissions"]["deny"]
        self.assertEqual(self.m["permissions"]["deny"], attendu)

    def test_socle_impose(self):
        self.assertIs(self.m["enabledPlugins"].get("thelio-socle@thelio"), True)
        self.assertIn("thelio-socle", [p["name"] for p in self.mp["plugins"]])

    def test_mods_et_chargement_lateral_fermes(self):
        options = self.m["pluginConfigs"]["cc-plugin-sec-default@builtin"]["options"]
        self.assertIs(options["allowManagedModsOnly"], True)
        self.assertNotIn("allowManagedModsOnly", self.m)
        self.assertIs(self.m["disableSideloadFlags"], True)

    def test_marketplaces_enregistrees_sont_dans_la_liste_blanche(self):
        blanche = self.m["strictKnownMarketplaces"]
        for nom, decl in self.m["extraKnownMarketplaces"].items():
            with self.subTest(marketplace=nom):
                self.assertIn(decl["source"], blanche)

    def test_entrees_de_liste_blanche_bien_formees(self):
        for e in self.m["strictKnownMarketplaces"]:
            with self.subTest(entree=e):
                self.assertIn(e["source"], ("github", "git", "url", "hostPattern", "skills-dir"))
                if e["source"] == "github":
                    self.assertRegex(e["repo"], r"^[\w.-]+/[\w.-]+$")


class Selection(unittest.TestCase):
    """Règles de la doctrine sur la sélection d'outils généraux."""

    def setUp(self):
        self.entrees = {e["name"]: e for e in lire(".claude-plugin/marketplace.json")["plugins"]}

    def test_desactives_par_defaut(self):
        for nom in ("context7", "superpowers", "code-review", "pr-review-toolkit"):
            with self.subTest(plugin=nom):
                self.assertIs(self.entrees[nom].get("defaultEnabled"), False)

    def test_externes_pointent_vers_la_source(self):
        for nom, e in self.entrees.items():
            if isinstance(e["source"], dict):
                with self.subTest(plugin=nom):
                    self.assertTrue(e["source"]["url"].startswith("https://github.com/"))
                    self.assertRegex(e["source"]["sha"], r"^[0-9a-f]{40}$")


class Packs(unittest.TestCase):
    """Les MCP qui écrivent, et tous les plugins mcp-*, sont désactivés par défaut."""

    def setUp(self):
        self.entrees = {e["name"]: e for e in lire(".claude-plugin/marketplace.json")["plugins"]}

    def test_mcp_desactives_par_defaut(self):
        ecrivains = ["azure", "mcp-powerbi-modeling", "mcp-confluent", "mcp-collibra"]
        mcp = [n for n in self.entrees if n.startswith("mcp-")]
        for nom in set(ecrivains + mcp):
            with self.subTest(plugin=nom):
                self.assertIs(self.entrees[nom].get("defaultEnabled"), False)

    def test_powerbi_en_lecture_seule(self):
        with open(os.path.join(RACINE, "plugins", "mcp-powerbi-modeling", ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            args = json.load(f)["mcpServers"]["powerbi-modeling"]["args"]
        self.assertIn("--readonly", args)

    def test_versions_npm_figees(self):
        for nom in self.entrees:
            if not nom.startswith("mcp-"):
                continue
            with open(os.path.join(RACINE, "plugins", nom, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
                serveurs = json.load(f)["mcpServers"]
            for s in serveurs.values():
                for a in s.get("args", []):
                    if a.startswith("@") or a.startswith("mcp-server"):
                        with self.subTest(plugin=nom, paquet=a):
                            self.assertRegex(a, r"@\d+\.\d+\.\d+$")
                            self.assertNotIn("latest", a)

    def test_aucun_secret_dans_les_mcp(self):
        for nom in self.entrees:
            if nom.startswith("mcp-"):
                with open(os.path.join(RACINE, "plugins", nom, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
                    texte = f.read()
                for v in json.loads(texte)["mcpServers"].values():
                    for cle, val in v.get("env", {}).items():
                        with self.subTest(plugin=nom, variable=cle):
                            self.assertTrue(val.startswith("${user_config."), val)


class Codex(unittest.TestCase):
    def test_marketplace_codex(self):
        cx = lire(".agents/plugins/marketplace.json")
        self.assertEqual(cx["name"], "thelio")
        for p in cx["plugins"]:
            with self.subTest(plugin=p["name"]):
                chemin = p["source"]["path"]
                self.assertTrue(chemin.startswith("./"))
                self.assertTrue(os.path.isdir(os.path.join(RACINE, chemin)))
                self.assertIn("installation", p["policy"])
                self.assertIn("category", p)


class VerifierSurLeDepot(unittest.TestCase):
    def test_depot_actuel_coherent_et_propre(self):
        self.assertEqual(verifier.coherence(RACINE), [])
        self.assertEqual(verifier.depot_propre(RACINE), [])


@unittest.skipUnless(shutil.which("git"), "git absent")
class VerifierVersions(unittest.TestCase):
    """Dépôt Git jetable : une modification de plugin sans incrément doit échouer."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "test")
        self.ecrire(".claude-plugin/marketplace.json", {"name": "t", "owner": {"name": "t"}, "plugins": [
            {"name": "p1", "source": "./plugins/p1", "version": "1.0.0"},
            {"name": "ext", "version": "1.0.0", "source": {"source": "url", "url": "https://x/y.git",
                                                           "sha": "a" * 40}}]})
        self.ecrire("plugins/p1/.claude-plugin/plugin.json", {"name": "p1", "version": "1.0.0"})
        self.ecrire_texte("plugins/p1/skills/s/SKILL.md", "v1\n")
        self.ecrire_texte("CHANGELOG.md", "# Changelog\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("branch", "-f", "base")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.tmp, check=True, capture_output=True)

    def ecrire_texte(self, chemin, texte):
        complet = os.path.join(self.tmp, chemin)
        os.makedirs(os.path.dirname(complet), exist_ok=True)
        with open(complet, "w", encoding="utf-8") as f:
            f.write(texte)

    def ecrire(self, chemin, donnees):
        self.ecrire_texte(chemin, json.dumps(donnees, indent=2))

    def lire_mp(self):
        with open(os.path.join(self.tmp, ".claude-plugin/marketplace.json"), encoding="utf-8") as f:
            return json.load(f)

    def bump_p1(self, version):
        mp = self.lire_mp()
        mp["plugins"][0]["version"] = version
        self.ecrire(".claude-plugin/marketplace.json", mp)
        self.ecrire("plugins/p1/.claude-plugin/plugin.json", {"name": "p1", "version": version})

    def test_rien_ne_change(self):
        self.assertEqual(verifier.versions_et_changelog(self.tmp, "base"), [])

    def test_modification_sans_increment_echoue(self):
        self.ecrire_texte("plugins/p1/skills/s/SKILL.md", "v2\n")
        self.ecrire_texte("CHANGELOG.md", "# Changelog\n- p1 : v2\n")
        pbs = verifier.versions_et_changelog(self.tmp, "base")
        self.assertTrue(any("p1 : modifié sans incrément" in p for p in pbs), pbs)

    def test_modification_sans_changelog_echoue(self):
        self.ecrire_texte("plugins/p1/skills/s/SKILL.md", "v2\n")
        self.bump_p1("1.0.1")
        pbs = verifier.versions_et_changelog(self.tmp, "base")
        self.assertTrue(any("CHANGELOG" in p for p in pbs), pbs)

    def test_modification_complete_passe(self):
        self.ecrire_texte("plugins/p1/skills/s/SKILL.md", "v2\n")
        self.bump_p1("1.0.1")
        self.ecrire_texte("CHANGELOG.md", "# Changelog\n- p1 1.0.1 : v2\n")
        self.assertEqual(verifier.versions_et_changelog(self.tmp, "base"), [])

    def test_sha_externe_change_sans_increment_echoue(self):
        mp = self.lire_mp()
        mp["plugins"][1]["source"]["sha"] = "b" * 40
        self.ecrire(".claude-plugin/marketplace.json", mp)
        self.ecrire_texte("CHANGELOG.md", "# Changelog\n- ext : nouveau SHA\n")
        pbs = verifier.versions_et_changelog(self.tmp, "base")
        self.assertTrue(any("ext : modifié sans incrément" in p for p in pbs), pbs)

    def test_coherence_detecte_les_ecarts(self):
        self.ecrire("plugins/p1/.claude-plugin/plugin.json", {"name": "p1", "version": "9.9.9"})
        mp = self.lire_mp()
        del mp["plugins"][1]["source"]["sha"]
        self.ecrire(".claude-plugin/marketplace.json", mp)
        pbs = verifier.coherence(self.tmp)
        self.assertTrue(any("version 9.9.9" in p for p in pbs), pbs)
        self.assertTrue(any("sans SHA" in p for p in pbs), pbs)


if __name__ == "__main__":
    unittest.main()
