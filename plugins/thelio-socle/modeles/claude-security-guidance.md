# Règles de sécurité Thélio (modèle)

<!--
Modèle pour le plugin security-guidance (Anthropic). Copier dans :
- ~/.claude/claude-security-guidance.md (règles pour toutes tes missions), ou
- <projet>/.claude/claude-security-guidance.md (règles de la mission, à committer).
Le plugin ajoute ce fichier au prompt de sa revue de diff, dans une limite de 8 Ko.
Ne jamais y mettre de secret, de nom de client ni de donnée personnelle :
son contenu est envoyé au modèle à chaque revue.
-->

## Données

- Aucune donnée métier en dur dans le code, les tests ou les notebooks : utiliser des
  jeux anonymisés ou synthétiques, et des métadonnées (schémas, volumes) plutôt que des lignes.
- Les identifiants de personnes (email, téléphone, NIR, IBAN) ne sortent jamais dans
  les logs, les messages d'erreur ni les exports.

## Secrets

- Aucun secret en clair : lecture par variable d'environnement ou coffre (Key Vault,
  Secret Manager, Secrets Manager, Databricks secrets).
- Pas de chaîne de connexion avec mot de passe dans un fichier versionné, y compris
  profiles.yml (dbt), .tfvars et configurations d'orchestrateur.

## Bases de données

- Chez le client, lecture seule par défaut : pas de DDL ni de DML d'écriture hors de
  l'environnement de dev.
- Requêtes paramétrées uniquement : jamais de SQL construit par concaténation d'une
  entrée utilisateur.
- Comptes de service à moindre privilège ; pas de compte administrateur dans un pipeline.

## Infrastructure

- terraform apply et les déploiements passent par la CI après revue, jamais depuis un poste.
- Pas de ressource exposée publiquement (bucket, stockage, base) sans validation explicite.

## À compléter par mission

- Environnements et règles propres au client (à garder hors du dépôt Thélio).
