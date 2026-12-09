# Branches, commits, PR et revue

Quand le client a ses propres règles (nommage des branches, modèle de PR, politique de fusion), elles priment.

## Branches

- `main` est protégée : on n'y pousse jamais directement.
- Une branche de travail par évolution, nommée selon son type :

  | Type | Branche |
  |---|---|
  | nouvelle fonctionnalité | `feat/<sujet>` |
  | correction | `fix/<sujet>` |
  | documentation | `docs/<sujet>` |
  | maintenance | `chore/<sujet>` |

- Le ticket peut figurer dans le sujet : `feat/1234-modele-ventes`.
- Les branches sont courtes : on fusionne vite, on ne laisse pas vivre une branche longue.
- Jamais de `push --force`. Sur sa propre branche, utiliser `--force-with-lease`.
- Ne jamais réécrire l'historique d'une branche partagée (pas de rebase, d'`--amend` ni de squash après le push).
- Renommer ou déplacer un fichier suivi avec `git mv`.

## Commits

- Format Conventional Commits, en français : `<type>(<portée>): <description courte>`.
  - Types : `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `style`.
  - Exemples : `feat(dbt): ajoute slv_erp_client`, `fix(api): corrige le calcul de marge`.
- Le message dit le pourquoi, pas seulement le fichier touché.
- Un commit par sous-tâche logique.
- Le ticket `AB#<numéro>` figure dans le message ou dans la PR.
- Ajouter les fichiers un par un (`git add <chemin>`), jamais `git add -A` à l'aveugle.
- Ne jamais commiter de secret, de `.env`, d'artefact de build (`target/`, `logs/`) ni de donnée client.

## Pull request

- PR vers `main`, ou vers la branche d'intégration du client.
- La description dit :
  - ce qui change ;
  - pourquoi ;
  - comment c'est testé ;
  - l'impact sur les données en production ;
  - le ticket `AB#<numéro>`.
- Au moins un relecteur, qui n'est pas l'auteur.
- La build valide la PR : lint, format, tests (dbt : `dbt build` sur le périmètre modifié).
- Une PR qui touche l'interface joint une capture d'écran.
- L'humain fusionne. Un agent ne fusionne, n'approuve et ne complète jamais une PR, et n'ouvre ni ne pousse sans confirmation explicite.
- Avant d'ouvrir la PR, vérifier :
  - le lint et les tests ;
  - l'absence de secret dans le diff ;
  - un résumé du diff ;
  - sans correction automatique.

## Revue

Le relecteur vérifie :
- la logique métier ;
- le respect des normes (nommage, SQL, dbt) ;
- les tests ;
- la documentation.

Chaque constat cite `fichier:ligne` et la règle concernée. Ne signaler que les problèmes à fort signal : pas de pinaillage de style qu'un linter détecte déjà, et un seul commentaire par problème.

Format de sortie :

```
### Bloquant
- fichier:ligne - constat - règle (doit être corrigé avant fusion)

### À améliorer
- fichier:ligne - constat - suggestion

### Bien
- ce qui est réussi et mérite d'être repris
```

Sont **bloquants** :
- un secret en dur ;
- un `.env` versionné ;
- un test cassé ou absent sur une clé ;
- une règle [M] du référentiel dbt non respectée sans surcharge déclarée ;
- une écriture en production non prévue ;
- une donnée personnelle dans les journaux, les tests ou la documentation.

Un écart connu du référentiel (voir `dbt-sql.md` §10) va en **À améliorer**, sauf si les normes client l'interdisent.

Sources : dépôts Thélio `Knowledge Base` (`bib-git-revue.md`), `BTS - Baby ChampionShip`, `thelio-wiki`, `standards-thelio`, `IA PORTAIL` (ANVIL, MEDIC), `ia-ppt_Generator` et `ia_linkedin_assistant` (sous-agent reviewer), `POC_NAO` (skill code-review), `querymind`, `poc-pbi-devops`.
