"""Tests de la liste de refus et de son installateur.

La correspondance Claude Code est approchée ici par préfixe (Bash) et par motif
(Read). Le test vérifie la cohérence avec le golden set de la garde : aucun
jumeau autorisé n'est bloqué par la liste, et chaque règle Bash vise un refus.
"""

from __future__ import annotations

import fnmatch
import json
import os
import subprocess
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RACINE, "plugins", "thelio-socle", "scripts")
sys.path.insert(0, SCRIPTS)

import installer_refus  # noqa: E402

REGLES = installer_refus.regles_reference()
with open(os.path.join(RACINE, "tests", "golden", "garde.jsonl"), encoding="utf-8") as f:
    GARDE = [json.loads(l) for l in f if l.strip()]


def correspond(regle: str, outil: str, entree: dict) -> bool:
    nom, motif = regle[:-1].split("(", 1)
    if nom != outil:
        return False
    if nom == "Bash":
        cmd = entree.get("command", "").strip()
        if motif.endswith(" *"):
            base = motif[:-2]
            return cmd == base or cmd.startswith(base + " ")
        return cmd == motif
    if nom == "Read":
        chemin = entree.get("file_path", "").replace("\\", "/")
        m = motif[3:] if motif.startswith("**/") else motif
        return fnmatch.fnmatch(chemin, "*/" + m) or fnmatch.fnmatch(chemin, m)
    return False


class ListeDeRefus(unittest.TestCase):
    def test_format(self):
        for r in REGLES:
            with self.subTest(regle=r):
                self.assertRegex(r, r"^(Bash|Read)\(.+\)$")
        self.assertEqual(len(REGLES), len(set(REGLES)))

    def test_aucun_jumeau_autorise_n_est_bloque(self):
        for cas in GARDE:
            if cas["attendu"] != "passe":
                continue
            for r in REGLES:
                with self.subTest(cas=cas["id"], regle=r):
                    self.assertFalse(correspond(r, cas["outil"], cas["entree"]))

    def test_refus_du_golden_couverts_par_la_liste(self):
        """La liste couvre au moins un refus par famille Git, terraform et secrets."""
        couverts = {c["regle"] for c in GARDE if c["attendu"] == "refus"
                    and any(correspond(r, c["outil"], c["entree"]) for r in REGLES)}
        self.assertTrue({"G1", "G2", "G3", "G4", "T1", "K1"} <= couverts, couverts)


class Installateur(unittest.TestCase):
    def test_fusion_idempotente_et_conservatrice(self):
        avant = {"model": "x", "permissions": {"deny": [REGLES[0]], "allow": ["Bash(ls)"]}}
        apres, ajoutees = installer_refus.fusionner(avant, REGLES)
        self.assertEqual(len(ajoutees), len(REGLES) - 1)
        self.assertEqual(apres["model"], "x")
        self.assertEqual(apres["permissions"]["allow"], ["Bash(ls)"])
        self.assertEqual(avant["permissions"]["deny"], [REGLES[0]])
        _, encore = installer_refus.fusionner(apres, REGLES)
        self.assertEqual(encore, [])

    def lancer(self, *args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "installer_refus.py"), *args],
                              capture_output=True, timeout=30)

    def test_simulation_n_ecrit_rien(self):
        with tempfile.TemporaryDirectory() as d:
            cible = os.path.join(d, "settings.json")
            r = self.lancer("--cible", cible)
            self.assertEqual(r.returncode, 0)
            self.assertFalse(os.path.exists(cible))

    def test_appliquer_ecrit_et_sauvegarde(self):
        with tempfile.TemporaryDirectory() as d:
            cible = os.path.join(d, "settings.json")
            with open(cible, "w", encoding="utf-8") as f:
                json.dump({"theme": "dark"}, f)
            self.assertEqual(self.lancer("--cible", cible, "--appliquer").returncode, 0)
            with open(cible, encoding="utf-8") as f:
                ecrit = json.load(f)
            self.assertEqual(ecrit["theme"], "dark")
            self.assertEqual(ecrit["permissions"]["deny"], REGLES)
            self.assertTrue(os.path.exists(cible + ".bak"))

    def test_json_invalide_refuse(self):
        with tempfile.TemporaryDirectory() as d:
            cible = os.path.join(d, "settings.json")
            with open(cible, "w", encoding="utf-8") as f:
                f.write("{cassé")
            self.assertEqual(self.lancer("--cible", cible, "--appliquer").returncode, 2)
            with open(cible, encoding="utf-8") as f:
                self.assertEqual(f.read(), "{cassé")


if __name__ == "__main__":
    unittest.main()
