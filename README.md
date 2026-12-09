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
| `outils/installateur.py` | Lance la boutique du socle depuis le dépôt (développement) |
| `tests/` | Tests stdlib et golden sets (chaque refus avec son jumeau autorisé) |

## Installer (poste de consultant)

```
claude plugin marketplace add <url du dépôt thelio>
claude plugin install thelio-socle@thelio
```

Au démarrage suivant de Claude Code, la boutique Thélio s'ouvre une fois dans le
navigateur : parcourir les garde-fous, skills, connecteurs et outils, ouvrir leur fiche,
remplir le panier, choisir la portée (poste, dépôt, dossier), voir les droits laissés à
Claude, vérifier le plan, puis installer. Ensuite, `/thelio-socle:boutique` la rouvre.
Depuis le dépôt : `python outils/installateur.py`.

Serveur local sur 127.0.0.1 avec un jeton à usage unique. Rien n'est écrit avant le clic
sur « Installer » ; chaque fichier de réglages existant est copié en `.bak`. Les secrets
des connecteurs ne passent jamais par la boutique : ils se saisissent dans Claude Code
(`claude plugin configure <plugin>@thelio`).


## Vérifier avant une MR

```
python -m unittest discover -s tests
python outils/verifier.py --base main
claude plugin validate --strict .
```

Règles de contribution : voir `CONTRIBUTING.md`.
