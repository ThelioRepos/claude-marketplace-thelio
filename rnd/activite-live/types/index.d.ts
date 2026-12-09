export type Categorie =
  | 'git'
  | 'ecriture'
  | 'lecture'
  | 'agent'
  | 'mcp'
  | 'shell'
  | 'plan'
  | 'autre'

export type Statut = 'en_cours' | 'ok' | 'erreur' | 'refuse'

/** Une ligne du fil : un appel d'outil. */
export type Ligne = {
  id: string
  debut: number
  fin?: number
  categorie: Categorie
  outil: string
  libelle: string
  statut: Statut
  /** Boucle du sous-agent qui a fait l'appel ; absent pour la boucle principale. */
  agentId?: string
  /** Numéro (1-based) de l'étape en cours de la liste de tâches au lancement de l'appel. */
  etape?: number
  /** Pour un appel Agent : l'id du sous-agent lancé. */
  enfantId?: string
  /** Pour un appel Agent lancé en arrière-plan : il finit au turn.complete du sous-agent. */
  arrierePlan?: boolean
}

export type Tache = {
  content: string
  status: 'pending' | 'in_progress' | 'completed'
}

/** Ce que fait la boucle principale. */
export type Etat = {
  actif: boolean
  enCours: { id: string; nom: string }[]
  depuis: number
}

/** Ce que montre le bas du pane : le schéma en bulles ou le workflow. */
export type Vue = 'schema' | 'workflow'

declare module 'claude-code' {
  interface PluginState {
    'activite-live': {
      lignes: Shaped<Ligne[]>
      taches: Shaped<Tache[]>
      etat: Shaped<Etat>
      vue: Shaped<Vue>
      /** La bulle du schéma dont on lit le détail ('' : aucune). */
      selection: Shaped<string>
      /** Quand la liste de tâches en cours a été posée (ms). */
      debutPlan: Shaped<number>
      /** agentId d'un sous-agent → tool_use_id de l'appel Agent qui l'a lancé. */
      agents: Shaped<Record<string, string>>
    }
  }
}
