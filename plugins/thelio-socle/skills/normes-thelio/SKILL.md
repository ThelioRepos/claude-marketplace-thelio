---
name: normes-thelio
description: Normes de développement Thélio à appliquer pour écrire ou relire du code, du SQL, du dbt, une branche, un commit ou une MR dans une mission Thélio.
---

# Normes de développement Thélio

## Ordre de priorité

**Normes du client > normes par technologie > normes générales.**

Quand la mission a ses propres normes client, elles priment. Lis-les d'abord : `CONTRIBUTING`, `CLAUDE.md` du projet, wiki, document de normes. Applique ensuite ce référentiel pour tout ce qu'elles ne couvrent pas.

Un écart à une norme se déclare. Il cite la règle qu'il remplace et donne sa raison. Un écart non déclaré se signale, il ne s'applique pas en silence.

## Règles communes

**Secrets**
- Aucun secret dans le dépôt.
- Le fichier `.env` est ignoré par git. Un `.env.example` sans valeur explique comment obtenir chaque valeur, jamais la valeur elle-même.
- En production, les secrets vivent dans un coffre (Key Vault ou équivalent) ou dans des variables secrètes de la CI.

**Git**
- Branches nommées `feat/<sujet>`, `fix/<sujet>`, `docs/<sujet>` ou `chore/<sujet>`.
- Jamais de commit direct sur `main`, jamais de `push --force` : utiliser `--force-with-lease` sur sa propre branche.
- Commits au format Conventional Commits : `feat(dbt): ...`, `fix: ...`, `docs: ...`.
- Chaque PR a un relecteur qui n'est pas l'auteur, une build verte et le ticket `AB#<numéro>`.

**Langue**
- Code, identifiants et commentaires techniques en anglais.
- Documentation, messages de commit et textes d'interface en français.
- Une seule langue pour les noms de données dans un même projet.

**Prudence**
- Lecture seule et simulation par défaut (`--simulation`, `-WhatIf`, `what-if`, `terraform plan`) avant toute écriture.
- Écrire en DEV, lire là où le problème se voit, jamais d'écriture en production sans accord explicite.
- Une image se déploie avec un tag versionné (date ou SHA), jamais `latest`.
- Une donnée absente vaut `inconnu` : jamais d'estimation silencieuse, de valeur inventée ou de zéro par défaut.
- Un rapport d'agent, d'audit ou de linter est une piste, pas un constat. Vérifier avant de corriger.

**Typographie** : jamais de tiret cadratin ni demi-cadratin, uniquement « - ».

## Références

| Sujet | Fichier |
|---|---|
| dbt et SQL : couches, nommage, matérialisations, macros, tests, types, écarts connus | `references/dbt-sql.md` |
| Configuration SQLFluff de référence (mots-clés en MAJUSCULES) | `references/sqlfluff.cfg` |
| Branches, commits, PR, revue (Bloquant / À améliorer / Bien) | `references/git-mr.md` |

Pour relire du dbt, signale chaque écart au référentiel avec le fichier, la ligne et la règle concernée. Une variante listée dans « Écarts connus » est **à signaler, pas bloquante**, sauf si les normes client l'interdisent.

## Sources

Référentiel dbt et SQL repris du dépôt Thélio `dbt_template` (catalogue `output/regles/`, fichiers généraux et par technologie). Règles communes recoupées dans `standards-thelio`, `thelio-wiki`, `Knowledge Base`, `IA PORTAIL`, `BTS - Baby ChampionShip`, `querymind`, `ia-rag_sharepoint`, `ia-ppt_Generator`, `ia_linkedin_assistant`, `poc-pbi-devops` et `ia-migration_Talend2DBT` (projet ADO THELIO-CAPITALISATION).
