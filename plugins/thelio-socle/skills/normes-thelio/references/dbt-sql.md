# Référentiel dbt et SQL

Repris du catalogue `dbt_template`. **[M]** = règle établie par une mesure sur un projet réel, non négociable sauf mesure contraire. **[C]** = convention, négociable.

Une règle client surcharge une règle technologique, qui surcharge une règle générale. Toute surcharge se déclare, avec la règle remplacée et sa raison.

## 1. Couches

| Dossier | Contenu | Lit | Matérialisation |
|---|---|---|---|
| `01_source/` | YAML `sources:` uniquement, aucun SQL | - | - |
| `02_bronze/<source>/` | reprise à l'identique et typage | `source()` | `view` |
| `03_silver/<source>/` | transformation, renommage fonctionnel, intégrité | bronze | `table` |
| `04_gold/<domaine>/` | modèle métier et historisation | silver | `incremental` si historisé, sinon `table` |
| `04_gold/datamart/` | consolidation, aucune règle métier nouvelle | gold | `table` |

- [C] Les dossiers de couche sont numérotés.
- Jamais de lecture à rebours. Les seules exceptions sont silver vers silver et gold vers gold, et uniquement pour éviter d'appliquer deux fois la même transformation.
- [M] **`source()` désigne ce que dbt ne produit pas. `ref()` désigne ce que dbt produit.** Sinon : défaut bloquant, détecté via `manifest.json` (casse normalisée, macros comprises).
- Cycles, par ordre de préférence : remodeler, puis un snapshot, puis une source dédiée justifiée par écrit (c'est une dette).
- **Bronze** : noms source conservés. Chaque colonne est typée par `format_column`. Une colonne `SOURCE` constante est ajoutée. La clé `AK_<TABLE>` est produite par `create_ak` avec `SOURCE` comme premier composant.
- **Silver** : renommage fonctionnel ; lignes `N_REN` (non renseigné) et `N_REF` (non référencé) par `insert_default_values` en post-hook, [M] idempotente ; clés étrangères dans une CTE `DATA_SET_LKP` via `replace_ak`, [M] qui reçoit la valeur source brute ; une clé n'est jamais NULL.
- **Gold** : seule couche non reconstructible ; `--full-refresh` protégé en CI.
- [M] Les gabarits de modèles vivent hors du projet.

## 2. Nommage

| Objet | Règle |
|---|---|
| modèle bronze | `brz_<source>_<table source>` |
| modèle silver | `slv_<source>_<entité>` |
| modèle gold, datamart | `gld_<objet>`, `gld_dtm_<objet>` |
| clé primaire | `AK_<NOM DU MODÈLE EN MAJUSCULES>` |
| clé étrangère | `FK_<NOM DU MODÈLE RÉFÉRENCÉ>` |
| colonnes | MAJUSCULES, séparateur `_` simple |
| `alias` | seulement pour imposer un nom physique existant (reprise) |
| schéma | dans `dbt_project.yml` uniquement |
| macro | verbe ou fonction, jamais un nom d'entité seul |
| test singulier | `<intention>_<modèle>.sql` |

- [M] Le préfixe `<source>` est obligatoire dès qu'un projet porte plusieurs sources, car les noms de modèles doivent être uniques dans tout le projet.
- [M] Jamais `schema=` dans le `config()` d'un modèle.
- [M] Ne jamais déduire une valeur ou un type d'un nom (`IS_`, `CODE_`) : vérifier dans le catalogue.
- [C] Pas de suffixe `_V2`, `_OLD`, `_2`, `_new` ou `_bis`. Une macro remplacée se supprime, git garde l'historique.

## 3. SQL

- Mots-clés SQL en MAJUSCULES et Jinja en minuscules (voir `sqlfluff.cfg`). Indentation de 4 espaces, virgules en début de ligne.
- CTE systématiques (`DATA_SET`, `DATA_SET_LKP`, ...) et un `SELECT` final lisible.
- Aucune table écrite en dur : toujours `ref()` ou `source()`.
- Pas de fonction sur la colonne dans un filtre : `DT_X >= '2022-01-01'`, pas `YEAR(DT_X) = 2022`.
- [M] Une expression SQL ne se transforme pas à la regex : une regex ne sait pas apparier des parenthèses.

## 4. Matérialisations

- Par défaut, la matérialisation de la couche. L'incrémental appartient au gold ; ailleurs, il doit être justifié par une mesure de coût.
- [M] `unique_key` se déclare, ne se devine jamais, et se teste.
- [M] La stratégie incrémentale se décide à l'écriture, jamais à l'exécution.
- [M] `on_schema_change` se déclare toujours :

  | Valeur | Usage |
  |---|---|
  | `append_new_columns` | défaut |
  | `sync_all_columns` | seulement si la suppression de colonnes est validée |
  | `ignore` | jamais |

- [M] Reprise d'une table existante : `CAST(NULL AS <type>) AS <col>` plutôt que supprimer la colonne.

## 5. Macros

- [M] Une conversion = une implémentation partagée.
- [C] Un fichier `.sql` = une macro, qui lui donne son nom.
- [M] Un socle de macros commun à plusieurs projets est un package dbt versionné. Ne jamais renommer une macro du socle.
- [M] Surcharger `generate_schema_name` dès la création du projet. L'isolation par développeur se fait dans le profil.
- [M] Un `ref()` conditionnel se déclare par `-- depends_on: {{ ref('...') }}` en tête du modèle.

## 6. Types (bronze, un type par groupe) [C]

| Groupe | Databricks | Fabric | Snowflake |
|---|---|---|---|
| texte | `STRING` | `VARCHAR(MAX)` | `VARCHAR` |
| entier | `DECIMAL(38,0)` | `DECIMAL(38,0)` | `NUMBER(38,0)` |
| décimal | `DECIMAL(38,6)` | `DECIMAL(38,6)` | `NUMBER(38,6)` |
| date | `TIMESTAMP_NTZ` | `DATETIME2(6)` | `TIMESTAMP_NTZ` |

- Le type est déclaré, jamais inféré. [M] Une date texte se convertit avec son format déclaré, en gardant `TXT_<colonne>`.

## 7. Tests, seeds, documentation

- [M] Sur tout modèle incrémental ou snapshot : `unique` sur la `unique_key` et `not_null` sur chaque colonne de la clé.
- À ajouter : test de volume contre la source, test de conflit d'attribut. [M] Un comptage sur chaque vue.
- [M] `dbt parse` ne valide pas la syntaxe SQL.
- [M] Les seeds déclarent leurs `column_types`. Un seed et un modèle ne visent jamais la même relation.
- [M] Une convention se pose avec son moyen de vérification, et un contrôle qui a servi une fois devient un test dbt (`+store_failures: true`).

## 8. Projet et livraison

- [M] Le `.gitignore` contient au minimum `target/`, `dbt_packages/`, `logs/`, `venv/`, `.env`, `*.p8`, `*.pem` et `*.key`.
- [M] Catalogue et schéma résolus par le profil ou une `var()`, jamais en dur ; une cible inconnue échoue.
- [M] Livrer par `var()`, tags ou cible, jamais en éditant `dbt_project.yml` à la main.
- [C] Journalisation : `dbt_artifacts` en `on-run-end`.
- [M] Code généré : corriger le générateur, jamais le SQL généré ; chaque modèle porte son origine.

## 9. Par technologie

**Databricks**
- [M] `quoting: database: true` dès qu'un catalog porte un tiret. Le catalog se déclare nu.
- [M] Un fan-out de jointure doit continuer d'échouer : ne pas l'absorber en `delete+insert`.
- [M] Une concaténation SQL Server se traduit par `CONCAT`. `CONCAT_WS` ignore les NULL, il n'est utilisé que par choix documenté.

**Fabric**
- [M] Jamais `merge` : `delete+insert`, ou `append` avec purge.
- [M] Le bronze se termine par une ligne nulle en `UNION ALL`, jamais en `UNION`.
- [C] Identifiants entre crochets.
- [M] Conversion de date par `TRY_CONVERT` avec un style explicite.
- [M] Test de grain systématique sur la cible.
- Journalisation par `execution_log`.

**Snowflake**
- [M] `transient` déclaré par couche (gold à `false`).
- [M] `+copy_grants: true` à la racine.
- [C] Authentification par paire de clés.
- [C] Un compte de service et un rôle par environnement.

## 10. Écarts connus (à signaler, non bloquants)

Variantes d'autres dépôts Thélio, admises si les normes client les imposent :
- préfixes `stg_`, `int_`, `fct_`, `dim_`, `cal_`, `dtm_` ou `bronze_`, `silver_`, `gold_` au lieu de `brz_`, `slv_`, `gld_` ;
- séparateur double `__` (`stg_<source>__<entité>`) ;
- mots-clés SQL, colonnes ou schémas en minuscules et `snake_case` ;
- clés `<entité>_id`, `SK_` ou FK nommées `AK_` ;
- préfixes de colonnes `CD_`, `LB_`, `DT_` ou `CODE_`, `LIB_`, `DATE_` ;
- dossiers numérotés `0001_` ou `001_`, ou non numérotés ;
- `alias` systématique en majuscules ;
- `SELECT DISTINCT *` en fin de modèle ;
- sentinelles `-1`/`-2` ou `'#'`/`0` au lieu de `N_REN`/`N_REF` ;
- virgules en fin de ligne.

Sources : `dbt_template` (`output/regles/00_INDEX.md`, `10_`, `20_`, `21_`, `22_`), recoupées avec `Knowledge Base`, `thelio-wiki`, `THELIO-CAPITALISATION`, `ia-migration_Talend2DBT` et `IA PORTAIL`.
