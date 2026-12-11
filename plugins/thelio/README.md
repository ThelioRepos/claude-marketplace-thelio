# thelio : la console Thélio

Plugin léger qui donne accès à la console Thélio, et rien d'autre : **aucun hook, aucun
garde-fou, aucune règle imposée**. Il s'installe seul ; le socle de garde-fous
(`thelio-socle`) et les autres plugins s'ajoutent ensuite, sur choix, depuis la console.

```
claude plugin install thelio@thelio
```

Puis, dans Claude Code : `/thelio:console`. La console ne s'ouvre jamais toute seule.

## Ce que fait la console

`console/serveur.py` sert une page locale (127.0.0.1, jeton à usage unique, arrêt après
30 minutes d'inactivité) :

- À l'ouverture, on choisit le référentiel : un dossier (pré-rempli avec le dossier d'où la
  console a été lancée) ou tout le PC.
- Le scan (`console/inventaire.py`) ne fait que lire : réglages de l'IT, du PC
  (`~/.claude/settings.json`, `~/.claude.json`), du dépôt (`.claude/settings.json`,
  `.mcp.json`, `.claude/thelio.json`) et ceux qui ne sont que pour soi
  (`.claude/settings.local.json`), plus les plugins (`claude plugin list`), skills, agents,
  commandes et `CLAUDE.md`. Aucune valeur de variable d'environnement ni de secret n'est lue
  pour l'affichage : seulement des noms de clés.
- Le schéma range les éléments en quatre couches (garde-fous, outils, connecteurs,
  réglages). Un clic sur une couche zoome dessus et sépare « ce projet » de « tout le PC » ;
  chaque élément ouvre l'inspecteur avec ses preuves (fichier, règle, portée).
- **Rien n'est proposé d'office** : ni point à vérifier, ni correction, ni mise à jour.
  `THELIO_CONSOLE_PROPOSITIONS=oui` rétablit les propositions (relecture par Thélio).
- Le bouton **Inventaire** liste en clair ce qui est installé et autorisé, à copier en texte
  ou exporter en JSON (avec un diagnostic : versions, système, erreur de `claude plugin list`).
- La marketplace intégrée ajoute des plugins sur choix. Le plan est découpé en lots par
  portée (ce dépôt, ce dossier pour moi, tout le PC), avec le vrai diff calculé par le
  serveur avant écriture et une copie `.bak` de chaque fichier modifié.
- Les changements sont recalculés par le serveur à partir de son scan et de son catalogue,
  jamais repris du navigateur. Les secrets des connecteurs ne passent jamais par la console.
- Limite : en portée dépôt ou dossier, la configuration d'un connecteur ne s'applique que si
  le dossier a déjà été déclaré de confiance dans Claude Code.
- Pas encore : dépôt distant, analyse par Claude (avec validation de ce qui est envoyé).
