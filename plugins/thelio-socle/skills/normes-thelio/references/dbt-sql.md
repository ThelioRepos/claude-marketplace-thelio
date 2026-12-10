# Référentiel dbt et SQL

Repris de `dbt_template`. **[M]** = établi par une mesure sur un projet réel, non négociable sauf mesure contraire. **[C]** = convention, négociable.

Règle client > règle technologique > règle générale. Toute surcharge se déclare, avec la règle remplacée et sa raison.

## 1. Couches

| Dossier | Contenu | Lit | Matérialisation |
|---|---|---|---|
| `01_source/` | YAML `sources:` seul, aucun SQL | - | - |
| `02_bronze/<source>/` | reprise à l'identique, typage | `source()` | `view` |
| `03_silver/<source>/` | transformation, renommage fonctionnel, intégrité | bronze | `table` |
| `04_gold/<domaine>/` | modèle métier, historisation | silver | `incremental` si historisé, sinon `table` |
| `04_gold/datamart/` | consolidation, aucune règle métier nouvelle | gold | `table` |

- [C] Dossiers de couche numérotés.
- Jamais de lecture à rebours. Seules exceptions : silver vers silver et gold vers gold, pour ne pas appliquer deux fois une transformation.
- [M] **`source()` = ce que dbt ne produit pas, `ref()` = ce que dbt produit.** Sinon défaut bloquant, détecté via `manifest.json` (casse normalisée, macros comprises).
- Cycle : remodeler, sinon snapshot, sinon source dédiée justifiée par écrit (dette).
- **Bronze** : noms source conservés ; chaque colonne typée par `format_column` ; colonne `SOURCE` constante ; clé `AK_<TABLE>` par `create_ak`, `SOURCE` en premier composant.
- **Silver** : renommage fonctionnel ; lignes `N_REN` (non renseigné) et `N_REF` (non référencé) par `insert_default_values` en post-hook, [M] idempotente ; FK dans une CTE `DATA_SET_LKP` via `replace_ak`, [M] avec la valeur source brute ; une clé n'est jamais NULL.
- **Gold** : seule couche non reconstructible ; `--full-refresh` protégé en CI.
- [M] Gabarits de modèles hors du projet.

## 2. Nommage

| Objet | Règle |
|---|---|
| bronze / silver | `brz_<source>_<table source>` / `slv_<source>_<entité>` |
| gold / datamart | `gld_<objet>` / `gld_dtm_<objet>` |
| clé primaire / étrangère | `AK_<MODÈLE EN MAJUSCULES>` / `FK_<MODÈLE RÉFÉRENCÉ>` |
| colonnes | MAJUSCULES, séparateur `_` simple |
| `alias` | seulement pour imposer un nom physique existant (reprise) |
| schéma | dans `dbt_project.yml` uniquement |
| macro | verbe ou fonction, jamais un nom d'entité seul |
| test singulier | `<intention>_<modèle>.sql` |

- [M] Préfixe `<source>` obligatoire dès que le projet a plusieurs sources (noms de modèles uniques dans tout le projet).
- [M] Jamais `schema=` dans le `config()` d'un modèle.
- [M] Ne jamais déduire valeur ou type d'un nom (`IS_`, `CODE_`) : vérifier dans le catalogue.
- [C] Pas de suffixe `_V2`, `_OLD`, `_2`, `_new`, `_bis` : une macro remplacée se supprime, git garde l'historique.

## 3. SQL

- Mots-clés SQL en MAJUSCULES, Jinja en minuscules (`sqlfluff.cfg`), indentation 4 espaces, virgules en début de ligne.
- CTE systématiques (`DATA_SET`, `DATA_SET_LKP`...) et `SELECT` final lisible.
- Aucune table en dur : toujours `ref()` ou `source()`.
- Pas de fonction sur la colonne filtrée : `DT_X >= '2022-01-01'`, pas `YEAR(DT_X) = 2022`.
- [M] Pas de transformation d'expression SQL par regex (elle n'apparie pas les parenthèses).

## 4. Matérialisations

- Par défaut celle de la couche. L'incrémental est au gold ; ailleurs, justifié par une mesure de coût.
- [M] `unique_key` déclarée (jamais devinée) et testée.
- [M] Stratégie incrémentale décidée à l'écriture, jamais à l'exécution.
- [M] `on_schema_change` toujours déclaré : `append_new_columns` par défaut ; `sync_all_columns` seulement si la suppression de colonnes est validée ; `ignore` jamais.
- [M] Reprise d'une table existante : `CAST(NULL AS <type>) AS <col>` plutôt que supprimer la colonne.

## 5. Macros

- [M] Une conversion = une implémentation partagée. [C] Un fichier `.sql` = une macro, du même nom.
- [M] Socle commun à plusieurs projets = package dbt versionné ; ne jamais y renommer une macro.
- [M] Surcharger `generate_schema_name` dès la création ; isolation par développeur dans le profil.
- [M] `ref()` conditionnel déclaré par `-- depends_on: {{ ref('...') }}` en tête du modèle.

## 6. Types bronze, un par groupe [C]

| Groupe | Databricks | Fabric | Snowflake |
|---|---|---|---|
| texte | `STRING` | `VARCHAR(MAX)` | `VARCHAR` |
| entier | `DECIMAL(38,0)` | `DECIMAL(38,0)` | `NUMBER(38,0)` |
| décimal | `DECIMAL(38,6)` | `DECIMAL(38,6)` | `NUMBER(38,6)` |
| date | `TIMESTAMP_NTZ` | `DATETIME2(6)` | `TIMESTAMP_NTZ` |

- Type déclaré, jamais inféré. [M] Date texte convertie avec son format déclaré, en gardant `TXT_<colonne>`.

## 7. Tests, seeds, documentation

- [M] Incrémental ou snapshot : `unique` sur la `unique_key`, `not_null` sur chaque colonne de la clé.
- À ajouter : volume contre la source, conflit d'attribut. [M] Un comptage sur chaque vue.
- [M] `dbt parse` ne valide pas la syntaxe SQL.
- [M] Seeds avec `column_types` ; un seed et un modèle ne visent jamais la même relation.
- [M] Une convention vient avec son moyen de vérification ; un contrôle utilisé une fois devient un test dbt (`+store_failures: true`).

## 8. Projet et livraison

- [M] `.gitignore` minimal : `target/`, `dbt_packages/`, `logs/`, `venv/`, `.env`, `*.p8`, `*.pem`, `*.key`.
- [M] Catalogue et schéma par le profil ou une `var()`, jamais en dur ; une cible inconnue échoue.
- [M] Livrer par `var()`, tags ou cible, jamais en éditant `dbt_project.yml` à la main.
- [C] Journalisation : `dbt_artifacts` en `on-run-end`.
- [M] Code généré : corriger le générateur, jamais le SQL généré ; chaque modèle porte son origine.

## 9. Par technologie

**Databricks** : [M] `quoting: database: true` dès qu'un catalog porte un tiret, catalog déclaré nu. [M] Un fan-out de jointure doit continuer d'échouer (pas d'absorption en `delete+insert`). [M] Concaténation SQL Server traduite par `CONCAT` ; `CONCAT_WS` ignore les NULL, seulement par choix documenté.

**Fabric** : [M] jamais `merge` : `delete+insert`, ou `append` avec purge. [M] Bronze terminé par une ligne nulle en `UNION ALL`, jamais `UNION`. [C] Identifiants entre crochets. [M] Dates par `TRY_CONVERT` avec style explicite. [M] Test de grain systématique sur la cible. Journalisation par `execution_log`.

**Snowflake** : [M] `transient` déclaré par couche (gold à `false`). [M] `+copy_grants: true` à la racine. [C] Authentification par paire de clés. [C] Un compte de service et un rôle par environnement.

## 10. Écarts connus (à signaler, non bloquants)

Variantes d'autres dépôts Thélio, admises si les normes client les imposent : préfixes `stg_`/`int_`/`fct_`/`dim_`/`cal_`/`dtm_` ou `bronze_`/`silver_`/`gold_` au lieu de `brz_`/`slv_`/`gld_` ; séparateur `__` (`stg_<source>__<entité>`) ; mots-clés, colonnes ou schémas en minuscules `snake_case` ; clés `<entité>_id`, `SK_` ou FK nommées `AK_` ; préfixes de colonnes `CD_`/`LB_`/`DT_` ou `CODE_`/`LIB_`/`DATE_` ; dossiers `0001_`, `001_` ou non numérotés ; `alias` systématique en majuscules ; `SELECT DISTINCT *` final ; sentinelles `-1`/`-2` ou `'#'`/`0` au lieu de `N_REN`/`N_REF` ; virgules en fin de ligne.

Sources : `dbt_template` (`output/regles/00_INDEX.md`, `10_`, `20_`, `21_`, `22_`), recoupé avec `Knowledge Base`, `thelio-wiki`, `THELIO-CAPITALISATION`, `ia-migration_Talend2DBT` et `IA PORTAIL`.
