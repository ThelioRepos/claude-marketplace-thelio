# thelio-socle

Garde-fous Thélio pour Claude Code, imposés à tous les consultants. Deux couches qui
échouent en sens opposés, plus une alerte d'anonymisation.

| Couche | Fichier | Si elle plante |
| --- | --- | --- |
| Liste de refus (permissions.deny) | `config/liste-refus.json`, posée par `scripts/installer_refus.py` ou les réglages gérés | échoue fermé : Claude Code refuse |
| Garde PreToolUse | `scripts/garde.py` + `scripts/regles.py` | échoue ouvert : l'appel passe, avertissement |
| Anonymisation PreToolUse (alerte) | `scripts/anonymisation.py` | échoue ouvert |

Python stdlib uniquement (3.10 ou plus), appelé avec `python`.

```
claude plugin marketplace add <url du dépôt thelio>
claude plugin install thelio-socle@thelio
```

## Ce que la garde refuse

Chaque refus dit quoi faire à la place, et chaque règle est testée avec son jumeau
autorisé dans `tests/golden/garde.jsonl`.

| Règle | Refusé | Jumeau autorisé |
| --- | --- | --- |
| G1 | `git reset --hard` | `git reset --soft`, `git stash` |
| G2 | push sur `main`, `master`, `dev`, `develop`, `--all`, `--mirror` | push d'une branche de travail |
| G3 | `git push --force` / `-f` / refspec `+` | `--force-with-lease` |
| G4 | `git clean -f` | `git clean -n` |
| F1 | `rm -rf` (ou `Remove-Item -Recurse -Force`) hors dossiers régénérables | `rm -rf node_modules`, `.venv`, `dist`, `build`... |
| S1, S2, S3 | `DROP`, `TRUNCATE`, `DELETE` sans `WHERE` via un client SQL ou un outil MCP SQL | `SELECT`, `DELETE ... WHERE`, `grep "DROP"` |
| S4 | mode client : toute écriture SQL ou DDL | `SELECT` |
| S5 | mode client : outil MCP dont le nom indique une écriture | outils MCP de lecture |
| T1 | `terraform apply` / `destroy` | `terraform plan` |
| P1 | écriture sur une cible contenant `prod`, `prd` ou `production` | la même commande en lecture, ou sur dev |
| K1 | lecture de `.env`, clés privées, `.pem`... | `.env.example`, `.pub` |
| K2 | secret en clair écrit dans un fichier ou une commande | variable d'environnement |

## Skill normes-thelio

Normes de développement Thélio (`skills/normes-thelio/`) : priorité client > technologie > général, règles communes (secrets, Git, PR, langue, prudence) et références `dbt-sql.md` (référentiel `dbt_template` : `brz_`/`slv_`/`gld_`, SQL en MAJUSCULES), `sqlfluff.cfg` et `git-mr.md`. Les variantes des autres dépôts sont des écarts à signaler, non bloquants.

## Mode lecture seule client

Activé par `THELIO_MODE=client`, ou par un fichier `.claude/thelio.json` du projet :

```json
{ "mode": "client" }
```

## Anonymisation (alerte)

Avant `WebFetch`, `WebSearch` et tout outil MCP, le hook cherche des noms de clients et
des identifiants (email, IBAN, NIR, SIRET, téléphone, clés d'API). Il affiche une alerte
sans recopier la valeur. Un nom de client demande une confirmation avant l'envoi ; les
autres identifiants alertent sans bloquer. `THELIO_ANONYMISATION=demander` demande une
confirmation pour tout, `THELIO_ANONYMISATION=alerte` n'en demande jamais.

Les noms de clients viennent d'un fichier local, hors dépôt : `THELIO_CLIENTS_FICHIER`,
sinon `~/.thelio/clients.txt` (un nom par ligne). Aucun nom de client dans ce dépôt.

## security-guidance (recommandé)

Activer `security-guidance@claude-plugins-official` et partir de
`modeles/claude-security-guidance.md`. Attention : ce plugin envoie les diffs à un
modèle pour sa revue, et ses hooks s'appuient sur `bash` (Git Bash sous Windows).
À valider avant de l'activer chez un client sensible.

## Ce qui n'est PAS appliqué

- La garde lit des chaînes de commande : un script (`python -c`, `.sh`, `.ps1`), un alias
  ou une commande obfusquée peut passer.
- La détection de production repose sur les mots `prod`, `prd`, `production` dans la
  commande : une cible de prod nommée autrement n'est pas reconnue.
- `git push` sans argument depuis `main` n'est pas reconnu (la branche courante n'est pas lue).
- L'anonymisation ne bloque jamais seule (alerte, ou confirmation pour un nom de client), ne lit pas les réponses des outils, et ne connaît
  que les noms listés dans le fichier local.
- Un mod installé par l'utilisateur peut contourner les hooks de plugin. Seul
  `allowManagedModsOnly` dans les réglages gérés ferme cette porte.
- La correspondance de la liste de refus est faite par Claude Code ; nos tests l'approchent
  par préfixe et ne remplacent pas un essai réel.

## Console (ex-boutique)

`boutique/serveur.py` sert la console Thélio : une page locale (127.0.0.1, jeton à usage
unique, arrêt après 30 minutes d'inactivité) qui montre ce qui s'applique à Claude Code sur
un référentiel, puis aide à le corriger et à le compléter avec la marketplace.

- À l'ouverture, on choisit le référentiel : un dossier (pré-rempli avec le dossier d'où la
  console a été lancée) ou tout le poste.
- Le scan (`boutique/inventaire.py`) ne fait que lire : réglages de l'IT, du poste
  (`~/.claude/settings.json`, `~/.claude.json`), du dépôt (`.claude/settings.json`,
  `.mcp.json`, `.claude/thelio.json`) et ceux qui ne sont que pour soi
  (`.claude/settings.local.json`), plus les plugins (`claude plugin list`), skills, agents,
  commandes et `CLAUDE.md`. Aucune valeur de variable d'environnement ni de secret n'est lue
  pour l'affichage : seulement des noms de clés.
- Les éléments sont rangés en quatre couches (socle et garde-fous, outils, connecteurs,
  réglages). L'inspecteur montre les preuves de chaque élément (fichier, règle, portée).
- Par défaut, la console ne propose rien (décision du 11/12) : ni point à vérifier, ni
  correction, ni mise à jour. `THELIO_CONSOLE_PROPOSITIONS=oui` rétablit les propositions
  (relecture par Thélio) : connecteur qui peut écrire sans mode lecture seule client, autorisation
  trop large (`Bash(*)`...), `bypassPermissions`, hook déclaré hors marketplace, liste de
  refus absente ou incomplète, socle ou plugin thelio pas à jour, réglage illisible.
- Un clic sur une couche du schéma zoome dessus : ses éléments sont séparés entre « ce
  projet » (dépôt, pour soi) et « tout le PC » (poste, IT) ; chaque élément ouvre l'inspecteur.
- Par défaut, aucune correction ne vise le PC entier quand un dossier est analysé (liste de
  refus écrite dans `.claude/settings.json` du projet) ; le PC reste un choix explicite.
- Le bouton **Inventaire** liste en clair ce que Claude Code a et peut faire sur le
  référentiel : plugins (portée, état), skills, agents et commandes hors plugins,
  connecteurs MCP, `CLAUDE.md`, mode par défaut, règles `allow`, `ask` et `deny` avec le
  fichier qui les définit, hooks, dossiers en plus, noms des variables d'environnement. Il se
  copie en texte ou s'exporte en JSON (scan complet avec un diagnostic : versions, système,
  erreur éventuelle de `claude plugin list`), pour le joindre à une demande d'aide.
- « Actuel / Après changements » montre sur le schéma ce qui apparaîtrait, disparaîtrait ou
  changerait de droits. Le plan est découpé en lots par portée (ce dépôt, ce dossier pour
  moi, tout le poste) : chaque lot s'applique seul, après affichage du vrai diff calculé par
  le serveur sur les fichiers actuels. Copie `.bak` avant chaque écriture, puis nouveau scan.
- Les corrections appliquées sont reprises du dernier scan côté serveur, jamais du navigateur.
- Ne s'ouvre jamais toute seule : seulement avec `/thelio-socle:console` (`/thelio-socle:boutique` reste accepté).
- Pas encore : dépôt distant, analyse par Claude (avec validation de ce qui est envoyé).
- Limite : en portée dépôt ou dossier, la configuration d'un connecteur ne s'applique que si
  le dossier a déjà été déclaré de confiance dans Claude Code.

## Codex

- Installation : `codex plugin marketplace add ThelioRepos/claude-marketplace-thelio`, puis
  `codex plugin add thelio-socle@thelio`.
- Les hooks de plugin doivent être relus et approuvés une fois dans Codex (`/hooks` en CLI,
  Settings > Hooks dans l'app) avant de s'exécuter.
- Seul le socle est proposé dans Codex (manifeste `.codex-plugin/plugin.json` : skill
  normes-thelio, garde et alerte d'anonymisation via `hooks/hooks.codex.json`). Ni la
  boutique ni la liste de refus (`permissions.deny`, propre à Claude Code) n'y sont
  disponibles.
