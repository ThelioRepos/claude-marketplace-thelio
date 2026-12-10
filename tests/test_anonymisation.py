"""Tests du hook d'anonymisation : golden set, jumeaux, format, échec ouvert."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RACINE, "plugins", "thelio-socle", "scripts")
GOLDEN = os.path.join(RACINE, "tests", "golden", "anonymisation.jsonl")
CLIENTS = os.path.join(RACINE, "tests", "donnees", "clients-fictifs.txt")
sys.path.insert(0, SCRIPTS)

import anonymisation  # noqa: E402

with open(GOLDEN, encoding="utf-8") as f:
    CAS = [json.loads(l) for l in f if l.strip()]
PAR_ID = {c["id"]: c for c in CAS}
NOMS = anonymisation.charger_clients(CLIENTS)


class GoldenSet(unittest.TestCase):
    def test_chaque_cas(self):
        for cas in CAS:
            with self.subTest(cas=cas["id"]):
                types = anonymisation.analyser(cas["outil"], cas["entree"], NOMS)
                if cas["attendu"] == "alerte":
                    self.assertEqual(types, cas["types"])
                else:
                    self.assertEqual(types, [], f"{cas['id']} ne devait pas alerter")

    def test_chaque_alerte_a_son_jumeau(self):
        for cas in CAS:
            if cas["attendu"] == "alerte":
                with self.subTest(cas=cas["id"]):
                    self.assertEqual(PAR_ID[cas["jumeau"]]["attendu"], "silence")

    def test_les_assertions_peuvent_echouer(self):
        sans_liste = [c for c in CAS if c["attendu"] == "alerte"
                      and anonymisation.analyser(c["outil"], c["entree"], []) != c["types"]]
        self.assertTrue(sans_liste, "sans liste de clients, les cas 'nom de client' doivent échouer")

    def test_fichier_de_test_fictif(self):
        self.assertEqual(NOMS, ["Société Fictive Alpha"])

    def test_accents_et_casse_ignores(self):
        self.assertTrue(anonymisation.contient_client("chez SOCIETE fictive alpha", NOMS))
        self.assertFalse(anonymisation.contient_client("Société Fictive Alphabet", NOMS))


class Hook(unittest.TestCase):
    def lancer(self, entree: bytes, **env_sup) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env.pop("THELIO_ANONYMISATION", None)
        env.update(THELIO_CLIENTS_FICHIER=CLIENTS, **env_sup)
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "anonymisation.py")],
                              input=entree, capture_output=True, env=env, timeout=30)

    def appel(self, query: str) -> bytes:
        return json.dumps({"tool_name": "WebSearch", "tool_input": {"query": query}}).encode()

    def test_alerte_sans_recopier_la_valeur(self):
        r = self.lancer(self.appel("écrire à jean.dupont@entreprise-fictive.fr"))
        sortie = json.loads(r.stdout.decode("utf-8"))
        self.assertIn("email", sortie["systemMessage"])
        self.assertNotIn("jean.dupont", sortie["systemMessage"])
        self.assertIn("À la place", sortie["systemMessage"])

    def test_nom_de_client_demande_par_defaut(self):
        r = self.lancer(self.appel("Societe Fictive Alpha"))
        sortie = json.loads(r.stdout.decode("utf-8"))["hookSpecificOutput"]
        self.assertEqual(sortie["permissionDecision"], "ask")

    def test_mode_alerte_ne_demande_jamais(self):
        r = self.lancer(self.appel("Societe Fictive Alpha"), THELIO_ANONYMISATION="alerte")
        self.assertIn("nom de client", json.loads(r.stdout.decode("utf-8"))["systemMessage"])

    def test_mode_demander(self):
        r = self.lancer(self.appel("Societe Fictive Alpha"), THELIO_ANONYMISATION="demander")
        sortie = json.loads(r.stdout.decode("utf-8"))["hookSpecificOutput"]
        self.assertEqual(sortie["permissionDecision"], "ask")

    def test_silence_si_rien(self):
        r = self.lancer(self.appel("bonnes pratiques dbt"))
        self.assertEqual((r.returncode, r.stdout), (0, b""))

    def test_sortie_ascii_quel_que_soit_l_encodage_console(self):
        # sous Windows, la sortie d'un hook est encodée en cp1252 : seul l'ASCII passe intact
        r = self.lancer(self.appel("écrire à jean.dupont@entreprise-fictive.fr"), PYTHONIOENCODING="cp1252")
        self.assertTrue(r.stdout.isascii())
        self.assertIn("Thélio anonymisation", json.loads(r.stdout)["systemMessage"])

    def test_fichier_clients_avec_bom(self):
        import tempfile
        chemin = os.path.join(tempfile.mkdtemp(), "clients.txt")
        with open(chemin, "w", encoding="utf-8-sig") as f:
            f.write("Société Fictive Alpha\n")
        self.assertEqual(anonymisation.charger_clients(chemin), ["Société Fictive Alpha"])

    def test_echoue_ouvert(self):
        r = self.lancer(b"{pas du json")
        self.assertEqual((r.returncode, r.stdout), (0, b""))


if __name__ == "__main__":
    unittest.main()
