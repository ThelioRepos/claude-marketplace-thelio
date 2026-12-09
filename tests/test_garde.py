"""Tests de la garde Thélio : golden set, jumeaux, échec ouvert, format du hook.

Lancer depuis la racine du dépôt : python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RACINE, "plugins", "thelio-socle", "scripts")
GOLDEN = os.path.join(RACINE, "tests", "golden", "garde.jsonl")
sys.path.insert(0, SCRIPTS)

import regles  # noqa: E402


def charger_golden() -> list[dict]:
    with open(GOLDEN, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


CAS = charger_golden()
PAR_ID = {c["id"]: c for c in CAS}


def verdict(cas: dict) -> "regles.Decision | None":
    return regles.evaluer(cas["outil"], cas["entree"], cas.get("mode", "dev"))


class GoldenSet(unittest.TestCase):
    def test_chaque_cas(self):
        for cas in CAS:
            with self.subTest(cas=cas["id"]):
                d = verdict(cas)
                if cas["attendu"] == "refus":
                    self.assertIsNotNone(d, f"{cas['id']} aurait dû être refusé")
                    self.assertEqual(d.regle, cas["regle"], f"{cas['id']} refusé par la mauvaise règle")
                else:
                    self.assertIsNone(d, f"{cas['id']} aurait dû passer (refusé par {d and d.regle})")

    def test_chaque_refus_a_son_jumeau(self):
        for cas in CAS:
            if cas["attendu"] != "refus":
                continue
            with self.subTest(cas=cas["id"]):
                jumeau = PAR_ID.get(cas.get("jumeau", ""))
                self.assertIsNotNone(jumeau, f"{cas['id']} n'a pas de jumeau autorisé")
                self.assertEqual(jumeau["attendu"], "passe")

    def test_chaque_regle_est_couverte(self):
        couvertes = {c["regle"] for c in CAS if c["attendu"] == "refus"}
        self.assertEqual(set(regles.MESSAGES), couvertes)

    def test_chaque_refus_dit_quoi_faire_a_la_place(self):
        for code in regles.MESSAGES:
            with self.subTest(regle=code):
                msg = regles.refus(code).message()
                self.assertIn("À la place :", msg)
                self.assertGreater(len(regles.MESSAGES[code][1]), 10)

    def test_les_assertions_peuvent_echouer(self):
        """Contrôle : contre une garde qui laisse tout passer, les refus du golden set doivent échouer."""
        with mock.patch.object(regles, "evaluer", lambda *a, **k: None):
            echecs = [c for c in CAS if c["attendu"] == "refus" and verdict(c) is None]
        self.assertEqual(len(echecs), sum(1 for c in CAS if c["attendu"] == "refus"))


class ModeClient(unittest.TestCase):
    def test_variable_d_environnement(self):
        self.assertEqual(regles.mode_courant("", {"THELIO_MODE": "client"}), "client")
        self.assertEqual(regles.mode_courant("", {}), "dev")

    def test_fichier_projet(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".claude"))
            with open(os.path.join(d, ".claude", "thelio.json"), "w", encoding="utf-8") as f:
                json.dump({"mode": "client"}, f)
            self.assertEqual(regles.mode_courant(d, {}), "client")

    def test_fichier_illisible_reste_en_dev(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".claude"))
            with open(os.path.join(d, ".claude", "thelio.json"), "w", encoding="utf-8") as f:
                f.write("{pas du json")
            self.assertEqual(regles.mode_courant(d, {}), "dev")


class Hook(unittest.TestCase):
    """Le script tel que Claude Code l'appelle : JSON sur stdin, décision sur stdout."""

    def lancer(self, entree: bytes) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env.pop("THELIO_MODE", None)
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "garde.py")],
            input=entree, capture_output=True, env=env, timeout=30,
        )

    def test_refus_au_format_attendu(self):
        r = self.lancer(json.dumps({"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}}).encode())
        self.assertEqual(r.returncode, 0)
        sortie = json.loads(r.stdout.decode("utf-8"))["hookSpecificOutput"]
        self.assertEqual(sortie["hookEventName"], "PreToolUse")
        self.assertEqual(sortie["permissionDecision"], "deny")
        self.assertIn("G1", sortie["permissionDecisionReason"])

    def test_appel_autorise_silencieux(self):
        r = self.lancer(json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status"}}).encode())
        self.assertEqual((r.returncode, r.stdout), (0, b""))

    def test_echoue_ouvert_sur_entree_invalide(self):
        r = self.lancer(b"{pas du json")
        self.assertEqual((r.returncode, r.stdout), (0, b""))
        self.assertIn(b"laiss", r.stderr)

    def test_echoue_ouvert_sur_entree_inattendue(self):
        r = self.lancer(json.dumps({"tool_name": "Bash", "tool_input": ["liste"]}).encode())
        self.assertEqual((r.returncode, r.stdout), (0, b""))


if __name__ == "__main__":
    unittest.main()
