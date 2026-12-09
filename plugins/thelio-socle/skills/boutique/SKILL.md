---
description: Ouvre la boutique Thélio dans le navigateur pour choisir et installer garde-fous, skills, connecteurs MCP et outils de la marketplace thelio.
disable-model-invocation: true
allowed-tools: Bash(python:*)
---

Lance la boutique Thélio avec l'outil Bash, exactement cette commande :

```
python "${CLAUDE_PLUGIN_ROOT}/boutique/serveur.py" --detache
```

Elle rend la main tout de suite et affiche une ligne `Boutique Thélio : http://127.0.0.1:...`.
Le navigateur s'ouvre seul. Réponds en une phrase avec cette adresse, pour que la personne
puisse la rouvrir si l'onglet ne s'est pas ouvert.

Si la commande échoue (Python absent, marketplace introuvable), dis-le en une phrase et donne
le message d'erreur. N'essaie pas d'installer les plugins toi-même à la place de la boutique.
