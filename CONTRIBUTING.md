# Contribuer à la marketplace Thélio

1. Flux de branches :
   - `main` = production (ce que les consultants installent), `dev` = intégration.
   - Une branche par changement (`feat/`, `fix/`, `docs/`, `chore/`, `ci/`...), créée depuis
     `dev`, puis une PR vers `dev`.
   - `dev` vers `main` par PR pour une release, avec un tag `vAAAA.MM.JJ`. Correctif urgent :
     `hotfix/*` vers `main`, puis report dans `dev`.
   - Aucun push direct sur `main` ou `dev`, jamais de `--force`.
   - Une branche fusionnée est supprimée (automatique sur GitHub ; en local : `git fetch --prune`
     puis `git branch -d <branche>`).
   - Titre de PR au format Conventional Commits (`feat(socle): ...`).
2. Toute MR qui touche un plugin incrémente sa version, dans son `plugin.json` et dans
   `marketplace.json` (les deux doivent être identiques).
3. Une ligne de `CHANGELOG.md` par changement de comportement.
4. Un plugin externe est référencé, jamais recopié : source `url` ou `git-subdir` avec un
   `sha` de commit figé. Changer de version = changer le SHA, dans une MR. La version de
   l'entrée reprend celle de l'éditeur ; sans version éditeur, la date (`2026.12.9`) ; si le
   SHA change sans nouvelle version éditeur, suffixe `-thelio.N`.
5. Python stdlib uniquement pour les scripts et les hooks, lancé avec `python`.
6. Chaque refus de la garde est testé avec son jumeau autorisé. Chaque incident devient
   un cas du golden set (`tests/golden/`), avec `"origine": "incident:<date> <résumé>"`.
7. Aucun secret, aucun nom de client, aucune donnée métier dans le dépôt. Les noms de
   clients pour l'anonymisation restent dans un fichier local (`~/.thelio/clients.txt`).
8. Dire ce qui n'est pas appliqué : un comportement tenu seulement par un prompt ou une
   skill n'est jamais présenté comme une garantie.
9. La CI GitHub Actions (`.github/workflows/validation-pr.yml`) tourne sur chaque PR vers
   `dev` ou `main` : les tests (Linux et Windows, Python 3.10 et 3.13),
   `outils/verifier.py --base <branche cible>` (cohérence, secrets, tirets, versions,
   CHANGELOG), `claude plugin validate --strict .`, le titre de PR et le flux de branches.
   Tout doit être vert. Un humain approuve la PR ; aucun agent ne fusionne son propre
   travail.
10. Pas de tiret cadratin ni demi-cadratin dans les fichiers (règle Thélio, vérifiée).
