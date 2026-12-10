---
description: Ancien nom de la console Thélio (/thelio-socle:console). Ouvre la console dans le navigateur.
disable-model-invocation: true
allowed-tools: Bash(python:*)
---

Lance la console Thélio (ex-boutique) avec l'outil Bash, exactement cette commande :

```
python "${CLAUDE_PLUGIN_ROOT}/boutique/serveur.py" --detache
```

Elle rend la main tout de suite et affiche une ligne `Console Thélio : http://127.0.0.1:...`.
Le navigateur s'ouvre seul. Réponds en une phrase avec cette adresse, pour que la personne
puisse la rouvrir si l'onglet ne s'est pas ouvert.

Si la commande échoue (Python absent, marketplace introuvable), dis-le en une phrase et donne
le message d'erreur. N'essaie pas d'installer les plugins toi-même à la place de la boutique.
