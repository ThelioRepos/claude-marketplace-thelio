---
description: Ouvre la console Thélio dans le navigateur pour voir ce qui s'applique à Claude Code ici (garde-fous, autorisations, hooks, plugins, skills, agents, connecteurs), corriger les points à vérifier et compléter avec la marketplace thelio.
disable-model-invocation: true
allowed-tools: Bash(python:*)
---

Lance la console Thélio avec l'outil Bash, exactement cette commande :

```
python "${CLAUDE_PLUGIN_ROOT}/boutique/serveur.py" --detache
```

Elle rend la main tout de suite et affiche une ligne `Console Thélio : http://127.0.0.1:...`.
Le navigateur s'ouvre seul, sur le dossier courant proposé comme référentiel. Réponds en une
phrase avec cette adresse, pour que la personne puisse la rouvrir si l'onglet ne s'est pas ouvert.

Si la commande échoue (Python absent, marketplace introuvable), dis-le en une phrase et donne
le message d'erreur. Ne modifie pas toi-même les réglages ni les plugins à la place de la console.
