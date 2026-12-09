# Packs par stack

Éditeurs officiels uniquement, chaque entrée figée sur un SHA de commit (relevés le
2026-12-09). Activation par mission : `claude plugin install <nom>@thelio`, puis
désactivation en fin de mission. Les MCP qui écrivent sont désactivés par défaut tant que
le client ne l'a pas validé.

| Famille | Entrées | Par défaut | Point d'attention |
| --- | --- | --- | --- |
| Cloud | `azure`, `google-cloud-developer`, `data-agent-kit`, `aws-core`, `aws-data-analytics` | `azure` désactivé | Le MCP Azure écrit. `google-cloud-developer` demande une clé d'API Developer Knowledge. |
| Plateformes | `snowflake-cortex-code`, `databricks`, `fabric-skills`, `powerbi-authoring` | activés | `snowflake-cortex-code` envoie le contexte à Cortex Code. |
| Transformation et orchestration | `dbt`, `astronomer-data-agents`, `dagster`, `streaming-skills-plugin`, `terraform` | activés | `terraform` est le pack de skills HashiCorp, pas le serveur MCP. |
| BI | `looker`, `mcp-powerbi-modeling`, `mcp-tableau`, `mcp-qlik` | désactivés | Power BI Modeling est lancé avec `--readonly`. |
| Gouvernance | `datahub-skills`, `mcp-datahub`, `mcp-collibra`, `mcp-openmetadata` | MCP désactivés | Collibra peut écrire : compte en lecture seule. |
| IA | `langchain-skills`, `langsmith-skills` | activés | |
| DevOps et sources | `mcp-azure-devops`, `salesforce-development`, `sap-cds-mcp`, `ui5` | MCP désactivé | |
| Kafka (MCP) | `mcp-confluent` | désactivé | Peut créer et supprimer des topics. |

Les plugins `mcp-*` sont des plugins Thélio très fins : un `.mcp.json` qui lance le paquet
de l'éditeur à une version figée, et des `userConfig` pour l'URL, le tenant ou les jetons
(les jetons sont stockés dans le coffre du poste, jamais dans le dépôt).

## Non couverts, et pourquoi

| Élément | Raison | Suite |
| --- | --- | --- |
| SQL MCP Server (Microsoft) | Fait partie de Data API builder (1.7 ou plus, 2.0 recommandée) et demande un `dab-config.json` propre à chaque base. | À configurer par mission, rôle en lecture seule, outils d'écriture désactivés. |
| DataGalaxy MCP | Annoncé par l'éditeur, mais aucun dépôt ni paquet public trouvé. | Demander à DataGalaxy l'URL et le mode d'authentification. |
| Talend vers dbt, SSIS, SSRS, SSAS, script Qlik Sense, MicroStrategy, Cognos vers Power BI | Trous connus, skills Thélio à écrire plus tard. | Hors périmètre actuel. |
