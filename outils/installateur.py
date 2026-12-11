"""Lance la console Thélio depuis le dépôt (développement et test).

    python outils/installateur.py

La console elle-même vit dans plugins/thelio/console/ : une fois le plugin thelio
installé, elle s'ouvre avec /thelio:console (jamais toute seule).
Option utile : --dossier <chemin> pour pré-remplir le référentiel.
"""

from __future__ import annotations

import os
import runpy
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVEUR = os.path.join(RACINE, "plugins", "thelio", "console", "serveur.py")

if __name__ == "__main__":
    sys.argv = [SERVEUR, "--racine", RACINE] + sys.argv[1:]
    runpy.run_path(SERVEUR, run_name="__main__")
