# Réglages gérés : exemple documenté (NON appliqué)

`managed-settings.example.json` est un exemple. Rien dans ce dépôt ne l'installe. Il est
en JSON strict (pas de commentaires), d'où cette page qui explique chaque clé.

Où le poser, le jour où Thélio le décide : réglages gérés depuis la console claude.ai
(Organisation > Claude Code > Managed settings), politique MDM, ou fichier
`managed-settings.json` dans le dossier système de chaque poste. Une seule de ces sources
s'applique sur un poste (la console d'abord). Les clés de cet exemple ne prennent effet
que depuis les réglages gérés : dans un fichier utilisateur ou projet, la plupart sont
ignorées.

| Clé | Rôle | Remarque |
| --- | --- | --- |
| `strictKnownMarketplaces` | Liste blanche des sources de marketplaces : `thelio` (Azure DevOps), l'officielle Anthropic et les dépôts éditeurs retenus. | Elle n'enregistre rien et ne bloque pas `--plugin-dir`. L'URL `thelio` est à remplacer quand le dépôt ADO existera : la correspondance est exacte (même URL, pas de `.git` en plus). Sans entrée `{ "source": "skills-dir" }`, les plugins placés dans `~/.claude/skills/` ne se chargent plus : c'est voulu. |
| `extraKnownMarketplaces` | Enregistre `thelio` et l'officielle sur chaque poste. | `autoUpdate` à `true` pour `thelio` : les versions sont figées par les SHA, la mise à jour suit donc les MR fusionnées. |
| `enabledPlugins` | Impose `thelio-socle` et `security-guidance` (tous deux depuis `thelio`, donc à SHA figé). | Une valeur `true` ici ne peut pas être désactivée par l'utilisateur. `security-guidance` envoie les diffs à un modèle pour sa revue : le retirer (ou le passer à `false`) pour une mission où ce n'est pas acceptable. |
| `pluginConfigs."cc-plugin-sec-default@builtin".options.allowManagedModsOnly` | Seuls les mods de l'organisation tournent. | Ce n'est pas une clé de premier niveau : c'est une option du garde intégré. `activite-live` (R&D) serait refusé tant qu'il n'est pas déclaré mod de l'organisation. |
| `disableSideloadFlags` | Refuse `--plugin-dir`, `--plugin-url`, `--agents`, `--mcp-config`. | Ferme le contournement de la liste blanche par un dossier local. |
| `permissions.deny` | La liste de refus du socle (couche qui échoue fermé). | Copie exacte de `plugins/thelio-socle/config/liste-refus.json`, vérifiée par un test. |

Volontairement absent :
- Context7, superpowers et les packs ne sont pas imposés : ils s'activent par mission
  (Context7 et les MCP qui écrivent sont `defaultEnabled: false` dans la marketplace).
- `allowManagedHooksOnly` : il bloquerait aussi les hooks des projets des consultants.
- `disableAllHooks` : il couperait la garde du socle elle-même.

Sources : [plugins pour une organisation](https://code.claude.com/docs/en/plugins/org.md),
[mods pour une organisation](https://code.claude.com/docs/en/plugins/mods/admin.md).
