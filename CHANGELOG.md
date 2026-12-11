# Changelog

Une ligne par changement de comportement, la plus récente en haut.

## Non publié

- thelio-socle 0.4.1 : console, chemins affichés relatifs au dossier analysé avant le profil (`~`), comparés sans tenir compte de la casse sous Windows (un dossier sous le profil s'affichait avec tout son chemin depuis `~`). README réécrit pour la console (installation épinglée sur `#main`, mise à jour, parcours en six étapes, nouvelles captures).
- thelio-socle 0.4.0 : la boutique devient la console Thélio (`/thelio-socle:console`, l'ancienne commande reste acceptée). Choix du référentiel à l'ouverture (dossier de lancement pré-rempli, ou tout le poste), scan en lecture seule de la configuration Claude Code (IT, poste, dépôt, pour soi : autorisations, hooks, plugins, skills, agents, connecteurs MCP, CLAUDE.md), schéma en quatre couches, inspecteur avec preuves et effet attendu, vue « Actuel / Après changements », plan découpé en lots par portée avec le vrai diff avant écriture (copie `.bak`), marketplace intégrée. Une mise à jour en échec ne bloque plus le reste d'un lot.
- thelio-socle 0.3.4 : la boutique n'active plus et ne configure plus un plugin dont l'installation a échoué. Ces étapes s'affichent « non lancé », avec le nom de l'étape en échec, au lieu d'être tentées (l'activation pouvait s'afficher « fait » après un échec d'installation).
- thelio-socle 0.3.3 : la boutique garde la branche épinglée de la marketplace (`#dev`, `#main`) quand elle la redéclare ; sans elle, Claude Code refusait l'ajout (« source doesn't match ») et toute l'installation échouait. En cas d'échec, le message d'erreur de Claude Code est affiché. Sous Windows : messages des hooks écrits en ASCII échappé (les accents arrivaient abîmés, « Th\ufffdlio »), et `~/.thelio/clients.txt` lu même avec un BOM (le premier nom était ignoré). Anonymisation : un nom de client demande désormais une confirmation avant l'envoi (les autres identifiants alertent toujours sans bloquer) ; `THELIO_ANONYMISATION=alerte` rétablit l'alerte seule.
- thelio-socle 0.3.2 : support Codex. Manifeste `.codex-plugin/plugin.json` (skill normes-thelio seule, sans la boutique ni le hook de premier lancement, propres à Claude Code) et `hooks/hooks.codex.json`. La garde couvre `apply_patch` (K2). verifier.py contrôle le nom et la version du manifeste Codex.
- thelio-socle 0.3.1 : référence `dbt-sql.md` de normes-thelio resserrée (7,4 Ko au lieu de 8,2 Ko, sous la limite de 8 Ko), aucune règle retirée (36 [M], 9 [C]).
- thelio-socle 0.3.0 : boutique d'installation (`boutique/`) : fiches par élément, panier, portée poste, dépôt ou dossier, droits affichés, plan simulé puis installation réelle (marketplace, plugins, activation, configuration non secrète, liste de refus, mode client), copie `.bak` avant écriture. Ouverte une seule fois au premier démarrage (hook SessionStart, échoue ouvert, `THELIO_BOUTIQUE=non` pour la couper), puis avec `/thelio-socle:boutique`.
- thelio-socle 0.2.0 : skill normes-thelio (référentiel dbt_template, écarts signalés).
- packs : 21 entrées éditeurs épinglées par SHA et 8 plugins `mcp-*` fins (versions npm figées, désactivés par défaut, Power BI Modeling en `--readonly`) ; voir docs/packs.md.
- sélection : 8 entrées épinglées par SHA (security-guidance, commit-commands, code-review, pr-review-toolkit, feature-dev, document-skills, context7, superpowers) ; context7, superpowers et les revues de PR désactivés par défaut.
- gouvernance : exemple de réglages gérés documenté (non appliqué), `outils/verifier.py` (cohérence, SHA figés, dépôt propre, version incrémentée et CHANGELOG par MR), marketplace Codex pour le socle.
- thelio-socle 0.1.0 : liste de refus de référence (32 règles) et installateur (simulation par défaut, `--appliquer`, `--bloc-gere`).
- thelio-socle 0.1.0 : hook d'anonymisation en mode alerte (noms de clients depuis un fichier local, email, IBAN, NIR, SIRET, téléphone, clés d'API).
- thelio-socle 0.1.0 : garde PreToolUse (règles G1 à G4, F1, S1 à S5, T1, P1, K1, K2), golden set de 27 refus avec leur jumeau autorisé.
- activite-live 0.7.1 : ajout du champ `author` (validation stricte) ; tiret demi-cadratin remplacé par « - » dans les compteurs vides.
- marketplace : renommée `thelio` ; `activite-live` rangé en R&D (`rnd/`), non activé par défaut.
