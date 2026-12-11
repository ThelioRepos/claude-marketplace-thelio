# Marketplace Claude Code Thélio

Diffuser les bonnes inventions de développement de Thélio, avec des garde-fous intégrés.
L'IA propose, l'automatisation vérifie, l'humain approuve.

![Console Thélio : la configuration Claude Code d'un dossier, en couches](docs/captures/3-inspecteur.png)

La marketplace `thelio` regroupe :

- **un socle imposé** (`thelio-socle`) : garde des commandes dangereuses, liste de refus,
  alerte d'anonymisation, normes de développement Thélio et la console Thélio ;
- **des skills par stack** d'éditeurs officiels (Azure, GCP, AWS, Snowflake, Databricks,
  Fabric, dbt, Power BI...), chacun figé sur un commit ;
- **des connecteurs MCP** (Azure DevOps, Power BI, Tableau, Qlik, DataHub, Collibra...),
  désactivés par défaut tant que la mission ne les valide pas ;
- **des outils de dev** (revue de code, commits, documentation) ;
- **de la R&D**, jamais activée par défaut.

## Démarrer en 2 minutes

Prérequis : Claude Code et Python 3.10 ou plus (`python` dans le PATH).

```
claude plugin marketplace add ThelioRepos/claude-marketplace-thelio#main
claude plugin install thelio-socle@thelio
```

`#main` installe la version publiée. Pour tester la version en cours d'intégration,
remplace par `#dev`.

L'installation n'ajoute que le socle et n'ouvre rien d'elle-même. Pour voir et régler la
configuration de Claude Code, lance `/thelio-socle:console` dans Claude Code : la console
s'ouvre dans le navigateur, sur le dossier où tu as lancé Claude Code.

## Mettre à jour

```
claude plugin marketplace update thelio
claude plugin update thelio-socle@thelio
```

Puis redémarre Claude Code. La console signale aussi un socle ou un plugin Thélio en
retard et propose la mise à jour dans son plan.

## Utiliser la console

La console montre ce que Claude Code applique vraiment là où tu travailles, couche par
couche (IT, poste, dépôt, pour toi), avant de proposer quoi que ce soit.

### 1. Choisir le référentiel

À l'ouverture, une fenêtre demande quoi analyser : **ce dossier** (pré-rempli avec le
dossier de lancement, avec ses réglages de dépôt et les tiens) ou **tout le poste**.

![Choix du référentiel](docs/captures/1-referentiel.png)

### 2. Scanner, en lecture seule

Le scan lit les réglages (autorisations, hooks, mode client), les plugins installés, les
skills, agents, connecteurs MCP et `CLAUDE.md`, sans rien écrire. Les valeurs des
variables d'environnement et des secrets ne sont jamais lues à l'écran, seulement leurs noms.

![Scan de la configuration](docs/captures/2-scan.png)

### 3. Inspecter les points à vérifier

Le schéma range chaque élément dans sa couche : socle, outils, connecteurs, référentiel.
L'inspecteur s'ouvre sur le premier point à vérifier, avec ses preuves (fichier, clé,
origine), l'effet attendu et la correction proposée. Exemples : un connecteur qui peut
écrire sans mode client, une autorisation trop large comme `Bash(*)`, un socle en retard.

![Inspecteur](docs/captures/3-inspecteur.png)

Un clic sur une couche du schéma zoome dessus : ce qui y est installé est séparé entre
**ce projet** et **tout le PC**, et chaque élément ouvre l'inspecteur.

![Zoom sur une couche](docs/captures/8-zoom.png)

Le bouton **Inventaire** donne la liste en clair de ce que Claude Code a et peut faire ici :
plugins, skills, agents, connecteurs, `CLAUDE.md`, mode par défaut, règles autorisées,
demandées ou interdites avec le fichier qui les définit, hooks. Elle se copie en texte ou
s'exporte en JSON, par exemple pour la joindre à une demande d'aide.

![Inventaire](docs/captures/7-inventaire.png)

### 4. Comparer « Actuel » et « Après changements »

Un bouton bascule le schéma entre l'état actuel et l'état après les corrections
retenues, pour voir ce qui change avant d'écrire.

![Après changements](docs/captures/4-apres.png)

### 5. Ajouter depuis la marketplace

Le bouton Marketplace ouvre le catalogue Thélio (skills par stack, connecteurs, outils de
dev). Chaque fiche montre ce que l'élément permet à Claude, sa source et son commit figé.
Un élément qui peut écrire dans un système externe est signalé.

![Marketplace](docs/captures/5-marketplace.png)

### 6. Vérifier le plan, lot par lot, puis appliquer

Le plan est découpé en lots par portée : **ce dépôt** (`.claude/settings.json`, à
committer et faire relire en PR), **pour toi** (`.claude/settings.local.json`, non
versionné) et **tout le poste** (`~/.claude/settings.json`). Un lot ne mélange jamais deux
portées. Chaque lot affiche les commandes `claude plugin ...` et le vrai diff de chaque
fichier, calculé par la console. **Rien n'est écrit avant le clic sur « Appliquer ce lot »**, et
chaque fichier modifié est d'abord copié en `.bak`.

![Plan par lots](docs/captures/6-plan.png)

La console tourne en local (127.0.0.1) avec un jeton à usage unique et s'arrête seule
après 30 minutes d'inactivité. Les corrections sont recalculées par la console à partir
de son propre scan, jamais reprises du navigateur. Les secrets des connecteurs ne passent
jamais par elle : ils se saisissent dans Claude Code (`claude plugin configure <plugin>@thelio`).

## Sans la console

```
claude plugin install <plugin>@thelio --scope project   # activer pour une mission
claude plugin disable <plugin>@thelio --scope project   # fin de mission
claude plugin marketplace update thelio                 # récupérer les nouveautés
```

Mode lecture seule chez un client : `THELIO_MODE=client`, ou un fichier
`.claude/thelio.json` contenant `{ "mode": "client" }` dans le projet.

Noms de clients pour l'alerte d'anonymisation : un fichier local, hors dépôt,
`~/.thelio/clients.txt` (un nom par ligne).

## Garde-fous

| Couche | Si elle plante |
| --- | --- |
| Liste de refus (`permissions.deny`, 32 motifs) | échoue fermé : Claude Code refuse |
| Garde PreToolUse (14 règles : Git, suppressions, SQL, Terraform, prod, secrets) | échoue ouvert : l'appel passe, avec un avertissement |
| Alerte d'anonymisation avant les outils web et MCP | échoue ouvert |

Détail des règles et de **ce qui n'est pas appliqué** :
[`plugins/thelio-socle/README.md`](plugins/thelio-socle/README.md).

## Contenu du dépôt

| Dossier | Rôle |
| --- | --- |
| `.claude-plugin/marketplace.json` | Marketplace `thelio` (Claude Code) |
| `.agents/plugins/marketplace.json` | Marketplace `thelio` pour Codex (socle seulement) |
| `plugins/thelio-socle/` | Socle imposé et console Thélio (`boutique/`) |
| `plugins/mcp-*/` | Plugins fins qui lancent un MCP d'éditeur à version figée |
| `docs/packs.md` | Packs par stack : contenu, défauts, ce qui n'est pas couvert |
| `docs/captures/` | Captures de la console pour ce README |
| `rnd/` | R&D : plugins expérimentaux, jamais activés par défaut |
| `gouvernance/` | Exemple de réglages gérés (non appliqué) et sa documentation |
| `outils/verifier.py` | Vérifications de gouvernance lancées par la CI |
| `outils/installateur.py` | Lance la console depuis le dépôt (développement) |
| `tests/` | Tests stdlib et golden sets (chaque refus avec son jumeau autorisé) |

## Contribuer

`main` est la production, `dev` l'intégration. Une branche `feat/...` depuis `dev`, une PR
vers `dev`, puis `dev` vers `main` pour une release. Chaque PR passe le pipeline
**Validation PR** (tests Linux et Windows, gouvernance, `claude plugin validate --strict`,
titre et flux de branches) et une revue humaine.

Avant d'ouvrir une PR :

```
python -m unittest discover -s tests
python outils/verifier.py --base origin/dev
claude plugin validate --strict .
```

Règles complètes : [`CONTRIBUTING.md`](CONTRIBUTING.md).
