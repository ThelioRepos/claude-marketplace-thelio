# Marketplace Claude Code Thélio

Diffuser les bonnes inventions de développement de Thélio, avec des garde-fous intégrés.
L'IA propose, l'automatisation vérifie, l'humain approuve.

## Contenu

| Dossier | Rôle |
| --- | --- |
| `.claude-plugin/marketplace.json` | Marketplace `thelio` (Claude Code) |
| `.agents/plugins/marketplace.json` | Marketplace `thelio` pour Codex (socle seulement) |
| `plugins/thelio-socle/` | Socle imposé : garde, anonymisation, liste de refus, skill de normes `normes-thelio`. Voir son README |
| `plugins/mcp-*/` | Plugins fins qui lancent un MCP d'éditeur à version figée |
| `docs/packs.md` | Packs par stack : contenu, défauts, ce qui n'est pas couvert |
| `rnd/` | R&D : plugins expérimentaux, jamais activés par défaut |
| `gouvernance/` | Exemple de réglages gérés (non appliqué) et sa documentation |
| `outils/verifier.py` | Vérifications de gouvernance pour la CI de MR |
| `tests/` | Tests stdlib et golden sets (chaque refus avec son jumeau autorisé) |

## Installer (poste de consultant)

```
claude plugin marketplace add <url du dépôt thelio>
claude plugin install thelio-socle@thelio
```

## Vérifier avant une MR

```
python -m unittest discover -s tests
python outils/verifier.py --base main
claude plugin validate --strict .
```

Règles de contribution : voir `CONTRIBUTING.md`.
