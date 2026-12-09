"""Hook PreToolUse de la garde Thélio.

Lit l'appel d'outil en JSON sur l'entrée standard. Si une règle le refuse,
écrit une décision "deny" avec la raison et l'alternative. Sinon, ne dit rien.

Échoue ouvert : toute erreur interne laisse passer l'appel, avec un
avertissement sur la sortie d'erreur. La liste de refus (permissions.deny),
elle, échoue fermé : c'est la couche d'en face.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def decider(evenement: dict) -> dict | None:
    import regles

    outil = str(evenement.get("tool_name", ""))
    entree = evenement.get("tool_input") or {}
    mode = regles.mode_courant(str(evenement.get("cwd", "")))
    decision = regles.evaluer(outil, entree, mode)
    if decision is None:
        return None
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": decision.message(),
        }
    }


def main() -> int:
    try:
        brut = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        sortie = decider(json.loads(brut))
    except Exception as exc:  # échoue ouvert, volontairement
        sys.stderr.write(f"thelio-socle garde : erreur interne, appel laissé passer ({type(exc).__name__})\n")
        return 0
    if sortie is not None:
        sys.stdout.write(json.dumps(sortie, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
