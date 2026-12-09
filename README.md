# Marketplace Claude Code Thélio

Diffuser les bonnes inventions de développement de Thélio, avec des garde-fous intégrés.
L'IA propose, l'automatisation vérifie, l'humain approuve.

![Boutique Thélio : le catalogue](docs/captures/1-catalogue.png)

La marketplace `thelio` regroupe :

- **un socle imposé** (`thelio-socle`) : garde des commandes dangereuses, liste de refus,
  alerte d'anonymisation, normes de développement Thélio et la boutique d'installation ;
- **des skills par stack** d'éditeurs officiels (Azure, GCP, AWS, Snowflake, Databricks,
  Fabric, dbt, Power BI...), chacun figé sur un commit ;
- **des connecteurs MCP** (Azure DevOps, Power BI, Tableau, Qlik, DataHub, Collibra...),
  désactivés par défaut tant que la mission ne les valide pas ;
- **des outils de dev** (revue de code, commits, documentation) ;
- **de la R&D**, jamais activée par défaut.

## Démarrer en 2 minutes

Prérequis : Claude Code et Python 3.10 ou plus (`python` dans le PATH).

```
claude plugin marketplace add ThelioRepos/claude-marketplace-thelio
claude plugin install thelio-socle@thelio
```

Au démarrage suivant de Claude Code, **la boutique Thélio s'ouvre une fois dans le
navigateur**. Ensuite, `/thelio-socle:boutique` la rouvre quand tu veux. Pour ne pas
l'ouvrir automatiquement : `THELIO_BOUTIQUE=non`.

## Utiliser la boutique

### 1. Parcourir et ouvrir une fiche

Filtre par type (garde-fous, skills par stack, connecteurs MCP, outils de dev, R&D), par
stack, ou cherche un mot (`dbt`, `Power BI`, `revue`). Chaque fiche montre ce que
l'élément contient, ce qu'il permet à Claude, sa source et son commit figé. La fiche du
socle liste chaque règle avec un exemple refusé et son jumeau autorisé.

![Fiche du socle : règles et exemples](docs/captures/2-fiche.png)

### 2. Remplir le panier

Ajoute ce dont ta mission a besoin, ou la sélection recommandée Thélio. Le socle est
toujours inclus. Un élément qui peut écrire dans un système externe est signalé.

![Panier](docs/captures/3-panier.png)

### 3. Choisir où installer et voir les droits

Trois portées : **tout ton poste** (tous tes projets), **un dépôt, pour l'équipe**
(`.claude/settings.json`, à committer et faire relire en PR) ou **un dossier, pour toi**
(`.claude/settings.local.json`, non versionné). Le bouton Parcourir ouvre le sélecteur de
dossier. L'écran suivant liste ce que Claude ne pourra pas faire, ce qui reste permis, et
ce qui n'est pas garanti.

![Ce que Claude pourra faire](docs/captures/5-droits.png)

### 4. Vérifier, puis installer

Le plan affiche chaque commande `claude plugin ...` et chaque fichier de réglages qui
sera écrit. **Rien n'est écrit avant le clic sur Installer.** Chaque fichier de réglages
existant est copié en `.bak` avant fusion.

![Plan d'installation](docs/captures/6-plan.png)

La boutique tourne en local (127.0.0.1) avec un jeton à usage unique et s'arrête seule
après 30 minutes d'inactivité. Les secrets des connecteurs ne passent jamais par elle :
ils se saisissent dans Claude Code (`claude plugin configure <plugin>@thelio`).

## Sans la boutique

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
| `plugins/thelio-socle/` | Socle imposé et boutique (`boutique/`) |
| `plugins/mcp-*/` | Plugins fins qui lancent un MCP d'éditeur à version figée |
| `docs/packs.md` | Packs par stack : contenu, défauts, ce qui n'est pas couvert |
| `docs/captures/` | Captures de la boutique pour ce README |
| `rnd/` | R&D : plugins expérimentaux, jamais activés par défaut |
| `gouvernance/` | Exemple de réglages gérés (non appliqué) et sa documentation |
| `outils/verifier.py` | Vérifications de gouvernance lancées par la CI |
| `outils/installateur.py` | Lance la boutique depuis le dépôt (développement) |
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
