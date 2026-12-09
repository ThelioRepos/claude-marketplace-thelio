import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Categorie, Etat, Ligne, Statut, Tache, Vue } from '../types'

// Observe seulement : chaque hook appelle next(e) et rend le résultat tel quel.
// Rien ne sort du poste : ni réseau, ni fichier, ni processus.

const PANE = 'activite-live'
const TITRE = 'Activité Claude'
const MAX_LIGNES = 300

// Changer le tag quand les champs d'une valeur changent : l'ancienne valeur
// stockée, qui survit à un rechargement, est alors ignorée.
const lignes = atom({ plugin: 'activite-live', key: 'lignes' } as const, [] as Ligne[], { shape: 'lignes-2' })
const taches = atom({ plugin: 'activite-live', key: 'taches' } as const, [] as Tache[], { shape: 'taches-1' })
const etat = atom(
  { plugin: 'activite-live', key: 'etat' } as const,
  { actif: false, enCours: [], depuis: 0 } as Etat,
  { shape: 'etat-1' },
)
const vue = atom({ plugin: 'activite-live', key: 'vue' } as const, 'schema' as Vue, { shape: 'vue-2' })
/** La bulle du schéma dont on lit le détail ('' : aucune). */
const selection = atom({ plugin: 'activite-live', key: 'selection' } as const, '', { shape: 'selection-1' })
/** Quand la liste de tâches en cours a été posée : les étapes ne comptent que les appels d'après. */
const debutPlan = atom({ plugin: 'activite-live', key: 'debutPlan' } as const, 0, { shape: 'debutPlan-1' })
const agents = atom(
  { plugin: 'activite-live', key: 'agents' } as const,
  {} as Record<string, string>,
  { shape: 'agents-1' },
)

// ---------------------------------------------------------------- classement

const OUTILS_PLAN = new Set(['mcp__ccd_turn__update_plan', 'mcp__ccd_turn__wrap_up', 'TodoWrite'])
const OUTILS_LECTURE = new Set(['Read', 'Grep', 'Glob', 'WebFetch', 'WebSearch'])
const OUTILS_ECRITURE = new Set(['Write', 'Edit', 'NotebookEdit'])
const OUTILS_SHELL = new Set(['Bash', 'PowerShell'])

type Args = Record<string, unknown>

const texte = (v: unknown): string => (typeof v === 'string' ? v : '')

const couper = (s: string, n: number): string => {
  const un = s.replace(/\s+/g, ' ').trim()
  return un.length > n ? `${un.slice(0, n - 1)}…` : un
}

export const cheminCourt = (p: string): string => {
  const parts = p.replace(/\\/g, '/').split('/').filter(Boolean)
  return parts.length <= 2 ? parts.join('/') : `…/${parts.slice(-2).join('/')}`
}

const serveurCourt = (s: string): string => {
  if (/^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(s)) return s.slice(0, 8)
  return s.length > 22 ? `${s.slice(0, 21)}…` : s
}

export const decouperMcp = (outil: string): { serveur: string; nom: string } | undefined => {
  if (!outil.startsWith('mcp__')) return undefined
  const reste = outil.slice(5)
  const i = reste.indexOf('__')
  if (i < 0) return { serveur: serveurCourt(reste), nom: '' }
  return { serveur: serveurCourt(reste.slice(0, i)), nom: reste.slice(i + 2) }
}

/** La sous-commande d'un segment de commande s'il appelle git, gh ou glab. */
const segmentGit = (segment: string): string | undefined => {
  const mots = segment.split(/\s+/).filter(Boolean)
  const mot = (k: number): string => mots[k] ?? ''
  const i = mots.findIndex(m => /^[(`]*(\$\()?(git|glab|gh)$/.test(m))
  if (i < 0) return undefined
  const outil = mot(i).replace(/^[(`$]*\(?/, '')
  let j = i + 1
  if (outil === 'git') {
    // Options globales avant la sous-commande : -C <dossier>, -c <clé=valeur>…
    while (j < mots.length && mot(j).startsWith('-')) {
      j += ['-C', '-c', '--git-dir', '--work-tree'].includes(mot(j)) ? 2 : 1
    }
  }
  const suite = mots.slice(j, j + 4)
  if (suite.length === 0) return outil
  return outil === 'git' ? suite.join(' ') : `${outil} ${suite.join(' ')}`
}

/** Libellé git d'une commande shell (toutes les commandes git enchaînées), ou undefined. */
export const libelleGit = (commande: string): string | undefined => {
  const parties = commande
    .split(/&&|\|\||;|\||\n/)
    .map(segmentGit)
    .filter((x): x is string => x !== undefined)
  return parties.length === 0 ? undefined : couper(parties.join(' · '), 70)
}

export type Classement = { categorie: Categorie; libelle: string }

export const classer = (outil: string, a: Args): Classement => {
  if (OUTILS_PLAN.has(outil)) {
    const n = outil === 'TodoWrite' ? 'TodoWrite' : outil.endsWith('wrap_up') ? 'wrap_up' : 'update_plan'
    return { categorie: 'plan', libelle: n }
  }
  if (OUTILS_SHELL.has(outil)) {
    const commande = texte(a.command)
    const git = libelleGit(commande)
    if (git !== undefined) return { categorie: 'git', libelle: git }
    return { categorie: 'shell', libelle: couper(texte(a.description) || commande, 70) }
  }
  if (outil === 'EnterWorktree') {
    return { categorie: 'git', libelle: couper(`worktree add ${texte(a.name)}`, 70) }
  }
  if (outil === 'ExitWorktree') return { categorie: 'git', libelle: 'worktree remove' }
  if (OUTILS_ECRITURE.has(outil)) {
    const chemin = cheminCourt(texte(a.file_path) || texte(a.notebook_path))
    return { categorie: 'ecriture', libelle: `${outil} ${chemin}` }
  }
  if (OUTILS_LECTURE.has(outil)) {
    const quoi =
      outil === 'Read'
        ? cheminCourt(texte(a.file_path))
        : outil === 'WebFetch'
          ? texte(a.url).replace(/^https?:\/\//, '')
          : outil === 'WebSearch'
            ? texte(a.query)
            : texte(a.pattern)
    return { categorie: 'lecture', libelle: couper(`${outil} ${quoi}`, 70) }
  }
  if (outil === 'Agent') {
    const type = texte(a.subagent_type) || 'general-purpose'
    return { categorie: 'agent', libelle: couper(`${type} · ${texte(a.description)}`, 70) }
  }
  if (outil === 'SendMessage') {
    return { categorie: 'agent', libelle: couper(`message → ${texte(a.to)}`, 70) }
  }
  const mcp = decouperMcp(outil)
  if (mcp) return { categorie: 'mcp', libelle: couper(`${mcp.serveur} · ${mcp.nom}`, 70) }
  return { categorie: 'autre', libelle: outil }
}

const nomCourt = (outil: string): string => {
  const mcp = decouperMcp(outil)
  return mcp ? `${mcp.serveur} · ${mcp.nom}` : outil
}

// ---------------------------------------------------------------- tâches

const versTaches = (v: unknown): Tache[] | undefined => {
  if (!Array.isArray(v)) return undefined
  return v.map(x => {
    const o = (x ?? {}) as Args
    const s = o.status
    return {
      content: texte(o.content) || texte(o.activeForm),
      status: s === 'completed' || s === 'in_progress' ? s : 'pending',
    }
  })
}

/** La liste de tâches après un appel de plan réussi de la boucle principale. */
export const appliquerPlan = (avant: Tache[], outil: string, a: Args): Tache[] => {
  if (outil === 'TodoWrite') return versTaches(a.todos) ?? avant
  if (outil === 'mcp__ccd_turn__wrap_up') return avant.map(t => ({ ...t, status: 'completed' }))
  if (outil !== 'mcp__ccd_turn__update_plan') return avant

  let liste = versTaches(a.items) ?? avant.map(t => ({ ...t }))
  const marquer = (k: number, status: Tache['status']) => {
    const t = liste[k]
    if (t) liste[k] = { ...t, status }
  }
  if (a.advance === true) {
    const i = liste.findIndex(t => t.status === 'in_progress')
    marquer(i, 'completed')
    marquer(
      liste.findIndex((t, k) => k > i && t.status === 'pending'),
      'in_progress',
    )
  }
  if (Array.isArray(a.done)) {
    for (const n of a.done) if (typeof n === 'number') marquer(n - 1, 'completed')
  }
  if (typeof a.start === 'number' && liste[a.start - 1]) {
    liste = liste.map((t, k) =>
      k === (a.start as number) - 1
        ? { ...t, status: 'in_progress' }
        : t.status === 'in_progress'
          ? { ...t, status: 'pending' }
          : t,
    )
  }
  return liste
}

/** Numéro 1-based de l'étape en cours, ou undefined. */
const etapeDe = (liste: Tache[]): number | undefined => {
  const i = liste.findIndex(t => t.status === 'in_progress')
  return i < 0 ? undefined : i + 1
}

// ---------------------------------------------------------------- formats

// Heure d'Europe/Paris sans dépendre d'Intl : UTC+1, UTC+2 du dernier dimanche
// de mars 01:00 UTC au dernier dimanche d'octobre 01:00 UTC.
const dernierDimanche = (annee: number, mois: number): number => {
  const dernier = Date.UTC(annee, mois + 1, 0, 1)
  return dernier - new Date(dernier).getUTCDay() * 86_400_000
}

export const heureParis = (ms: number): string => {
  const an = new Date(ms).getUTCFullYear()
  const ete = ms >= dernierDimanche(an, 2) && ms < dernierDimanche(an, 9)
  const d = new Date(ms + (ete ? 2 : 1) * 3_600_000)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:${p(d.getUTCSeconds())}`
}

export const duree = (ms: number): string => {
  if (ms < 60_000) return `${(ms / 1000).toFixed(1).replace('.', ',')} s`
  const s = Math.round(ms / 1000)
  return `${Math.floor(s / 60)} min ${s % 60} s`
}

export const ilYa = (ms: number): string => {
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 60) return `il y a ${s} s`
  if (s < 3600) return `il y a ${Math.floor(s / 60)} min`
  return `il y a ${Math.floor(s / 3600)} h`
}

// ---------------------------------------------------------------- apparence (claire, sobre)

const PAGE = '#F1F3F0'
const BLANC = '#FFFFFF'
const ENCRE = '#25312A'
const GRIS = '#7A877F'
const GRIS_CLAIR = '#98A29B'
const FILET = '#DFE5DF'
const FILET_DOUX = '#E8ECE7'
const VERT = '#398252'
const VERT_DOUX = '#EAF5EC'
const VERT_FOND = '#F2F8F2'
const VERT_BORD = '#D8E9DA'
const VERT_VIF = '#69AD7D'
const VIOLET = '#8269A2'
const AMBRE = '#8B652F'
const AMBRE_FOND = '#F7F1E7'
const ROUGE = '#B42318'


// Les dessins suivent le thème : chaque couleur claire de la maquette a son pendant sombre.
// Par défaut, la palette sombre (celle de l'app) ; la claire si le thème demandé est clair.
const SOMBRE: Record<string, string> = {
  '#F1F3F0': '#2A2E2B',
  '#FFFFFF': '#1F2321',
  '#25312A': '#E6ECE8',
  '#7A877F': '#9AA59F',
  '#98A29B': '#7E8882',
  '#DFE5DF': '#3A423D',
  '#E8ECE7': '#333A35',
  '#398252': '#6FD497',
  '#EAF5EC': '#1E3427',
  '#F2F8F2': '#1C2A21',
  '#D8E9DA': '#2F4F3A',
  '#69AD7D': '#5CC285',
  '#8269A2': '#B9A0E6',
  '#8B652F': '#E2B36B',
  '#F7F1E7': '#3A3022',
  '#B42318': '#E5533F',
  '#EEF6EF': '#1E3427',
  '#D7E8D9': '#2F4F3A',
  '#D9B77E': '#A88449',
  '#E9F3F4': '#1B3134',
  '#7FB5BB': '#5E9EA6',
  '#2F7480': '#8DD0D8',
  '#F1ECF7': '#2B2540',
  '#B49AD3': '#8E74B8',
  '#55A970': '#5CC285',
  '#B8C2BB': '#6B756F',
  '#4D5A52': '#C2CBC5',
  '#CFE5D3': '#2F4F3A',
  '#47885B': '#6FD497',
  '#FDE7E4': '#3F2220',
  '#F1B8AF': '#7A3A30',
  '#EDF7EF': '#1E3427',
  '#37824C': '#6FD497',
  '#D6DED7': '#4A534D',
  '#2E3B32': '#E6ECE8',
  '#647068': '#AEB8B2',
  '#DFE7DF': '#3A423D',
  '#59745F': '#A9D9B8',
  '#344139': '#D5DDD8',
  '#7D8981': '#8E9993',
  '#44885A': '#6FD497',
  '#D6E7D9': '#2A3A2F',
  '#EEF7EF': '#1E3427',
  '#9A753D': '#E2B36B',
}

/**
 * Rend un SVG fidèle au thème : chaque couleur connue devient une variable CSS,
 * sombre par défaut, claire sous prefers-color-scheme: light. Fond transparent.
 */
export const finir = (svg: string): string => {
  const vues = new Set<string>()
  const corps = svg.replace(/<[a-zA-Z][^>]*>/g, balise => {
    const styles: string[] = []
    const sans = balise.replace(/\s(fill|stroke|color)="(#[0-9A-Fa-f]{6})"/g, (tout, attr: string, hex: string) => {
      const h = hex.toUpperCase()
      if (!(h in SOMBRE)) return tout
      vues.add(h)
      styles.push(`${attr}:var(--c${h.slice(1)})`)
      return ''
    })
    if (styles.length === 0) return balise
    return sans.replace(/\s*(\/?)>$/, ` style="${styles.join(';')}"$1>`)
  })
  if (vues.size === 0) return corps
  const liste = [...vues]
  const style =
    `<style>svg{${liste.map(h => `--c${h.slice(1)}:${SOMBRE[h]}`).join(';')}}` +
    `@media (prefers-color-scheme: light){svg{${liste.map(h => `--c${h.slice(1)}:${h}`).join(';')}}}</style>`
  return corps.replace(/^(<svg[^>]*>)/, `$1${style}`)
}

const SANS = 'DM Sans, Segoe UI, system-ui, sans-serif'
const TITRE_F = 'Manrope, Segoe UI, system-ui, sans-serif'
const MONO = 'DM Mono, Cascadia Mono, Consolas, monospace'

const xml = (s: string): string =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

const court = (s: string, n: number): string => (s.length > n ? `${s.slice(0, Math.max(1, n - 1))}…` : s)

/** Ce qui tient dans `largeur` pixels à la taille `taille` (estimation). */
const tenir = (s: string, largeur: number, taille: number, mono = false): string =>
  court(s, Math.floor(largeur / (taille * (mono ? 0.62 : 0.56))))

const f1 = (v: number) => v.toFixed(1)

// Logos dessinés à la main, en 24 × 24 (traits arrondis).
type Icone = 'claude' | 'git' | 'connecteur' | 'web' | 'agent' | 'ecrire' | 'lire' | 'chercher' | 'terminal' | 'autre'

const TRACES: Record<Icone, string> = {
  claude:
    '<path d="M12 2.5C12.7 8.2 15.8 11.3 21.5 12C15.8 12.7 12.7 15.8 12 21.5C11.3 15.8 8.2 12.7 2.5 12C8.2 11.3 11.3 8.2 12 2.5Z" fill="currentColor" stroke="none"/>',
  git: '<circle cx="6" cy="5" r="2.2"/><circle cx="6" cy="19" r="2.2"/><circle cx="18" cy="7" r="2.2"/><path d="M6 7.2V16.8"/><path d="M18 9.2C18 13.5 10 12.5 6.6 16.9"/>',
  connecteur: '<path d="M9 2.5V7M15 2.5V7"/><path d="M6 7H18V11A6 6 0 0 1 6 11Z"/><path d="M12 17V21.5"/>',
  web: '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12H21"/>',
  agent:
    '<rect x="4.5" y="8" width="15" height="11.5" rx="3.5"/><path d="M12 4.5V8"/><circle cx="12" cy="3.6" r="1.1" fill="currentColor"/><circle cx="9.3" cy="13.5" r="1.3" fill="currentColor" stroke="none"/><circle cx="14.7" cy="13.5" r="1.3" fill="currentColor" stroke="none"/>',
  ecrire: '<path d="M4 20L8.5 19L19.5 8L16 4.5L5 15.5Z"/><path d="M14 6.5L17.5 10"/>',
  lire: '<path d="M7 3H14L19 8V21H7Z"/><path d="M14 3V8H19"/><path d="M10 13H16M10 17H14"/>',
  chercher: '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15L20.5 20.5"/>',
  terminal: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M7 10L10 12.5L7 15M12.5 15.5H17"/>',
  autre: '<circle cx="12" cy="12" r="3" fill="currentColor"/>',
}

const icone = (quoi: Icone, cx: number, cy: number, taille: number, couleur: string): string => {
  const k = taille / 24
  return (
    `<g transform="translate(${f1(cx - taille / 2)} ${f1(cy - taille / 2)}) scale(${k.toFixed(3)})" color="${couleur}" ` +
    `fill="none" stroke="${couleur}" stroke-width="${f1(2 / Math.max(k, 0.6))}" stroke-linecap="round" stroke-linejoin="round">` +
    TRACES[quoi] +
    `</g>`
  )
}

/** Le logo d'un outil (ligne du fil). */
const iconeOutil = (l: Ligne): Icone => {
  if (l.categorie === 'git') return 'git'
  if (l.categorie === 'agent') return 'agent'
  if (l.categorie === 'ecriture') return 'ecrire'
  if (l.outil === 'Read') return 'lire'
  if (l.outil === 'WebFetch' || l.outil === 'WebSearch') return 'web'
  if (l.categorie === 'lecture') return 'chercher'
  if (l.categorie === 'shell') return 'terminal'
  if (l.categorie === 'mcp') return /browser|chrome/i.test(l.outil) ? 'web' : 'connecteur'
  return 'autre'
}

/** Glyphe texte d'un outil, pour les puces et le détail. */
const GLYPHE: Record<Icone, string> = {
  claude: '✦',
  git: '⑂',
  connecteur: '⇄',
  web: '◍',
  agent: '◈',
  ecrire: '✎',
  lire: '◉',
  chercher: '⌕',
  terminal: '❯',
  autre: '•',
}

/** L'anneau de progression, en SVG ; une coche quand tout est fait. */
const anneauSvg = (faites: number, total: number, taille: number): string => {
  const c = taille / 2
  const corps = anneauCorps(faites, total, c, c, taille)
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${taille}" height="${taille}" viewBox="0 0 ${taille} ${taille}">${corps}</svg>`
}

const anneauCorps = (faites: number, total: number, cx: number, cy: number, taille: number): string => {
  const r = taille / 2 - taille / 9
  const ep = taille / 10
  const tour = 2 * Math.PI * r
  const fini = total > 0 && faites === total
  const part = total > 0 ? (faites / total) * tour : 0
  if (fini) {
    const k = taille / 46
    return (
      `<circle cx="${f1(cx)}" cy="${f1(cy)}" r="${f1(r)}" fill="none" stroke="${VERT_VIF}" stroke-width="${f1(ep)}"/>` +
      `<path d="M${f1(cx - 7 * k)} ${f1(cy + 0.5 * k)}L${f1(cx - 2 * k)} ${f1(cy + 5.5 * k)}L${f1(cx + 7.5 * k)} ${f1(cy - 4.5 * k)}" fill="none" stroke="${VERT}" stroke-width="${f1(3 * k)}" stroke-linecap="round" stroke-linejoin="round"/>`
    )
  }
  return (
    `<circle cx="${f1(cx)}" cy="${f1(cy)}" r="${f1(r)}" fill="none" stroke="${VERT_DOUX}" stroke-width="${f1(ep)}"/>` +
    (part > 0
      ? `<circle cx="${f1(cx)}" cy="${f1(cy)}" r="${f1(r)}" fill="none" stroke="${VERT_VIF}" stroke-width="${f1(ep)}" stroke-linecap="round" stroke-dasharray="${f1(part)} ${f1(tour)}" transform="rotate(-90 ${f1(cx)} ${f1(cy)})"/>`
      : '') +
    `<text x="${f1(cx)}" y="${f1(cy + taille / 11)}" text-anchor="middle" font-family="${TITRE_F}" font-weight="800" font-size="${f1(taille / 4.2)}" fill="${ENCRE}">${total > 0 ? `${faites}/${total}` : '-'}</text>`
  )
}

/** Largeur estimée d'un texte, en pixels. */
const largeur = (s: string, taille: number, mono = false): number => s.length * taille * (mono ? 0.62 : 0.56)

/**
 * Largeur des dessins, en pixels : celle du pane, estimée à chaque rendu depuis
 * ses colonnes. Le texte garde sa taille ; c'est la mise en page qui s'adapte.
 */
let W = 588
const PX_PAR_COLONNE = 8
export const largeurDessin = (colonnes: number | undefined): number =>
  Math.round(Math.min(760, Math.max(250, (colonnes && colonnes > 0 ? colonnes : 74) * PX_PAR_COLONNE - 28)))
/** Pane étroit : infos sous les titres au lieu d'à droite, schéma plus haut. */
const etroit = (): boolean => W < 430

// ---------------------------------------------------------------- en-tête

type Entete = {
  actif: boolean
  heure: string
  titre: string
  meta: string
  echecs: number
  branche: string | undefined
  etat: { point: string; texte: string } | undefined
  faites: number
  total: number
}

/** L'en-tête : état, étape, infos, branche, état courant et anneau ; dessiné pour en tenir les proportions. */
const enteteSvg = (h: Entete): string => {
  const p: string[] = []
  // marque et état
  p.push(
    `<rect x="0.5" y="0.5" width="22" height="22" rx="6" fill="#EEF6EF" stroke="#D7E8D9"/>` +
      icone('claude', 11.5, 11.5, 13, VERT) +
      `<text x="31" y="16" font-family="${SANS}" font-size="12.5" font-weight="700" fill="${ENCRE}">${h.actif ? 'Agent en cours' : 'Claude au repos'}</text>`,
  )
  const live = h.actif ? `LIVE · ${h.heure}` : 'AU REPOS'
  const lw = largeur(live, 10, true) + 26
  p.push(
    `<rect x="${f1(W - lw)}" y="0" width="${f1(lw)}" height="23" rx="11.5" fill="${h.actif ? '#EEF7EF' : PAGE}"/>` +
      `<circle cx="${f1(W - lw + 11)}" cy="11.5" r="3" fill="${h.actif ? '#55A970' : '#B8C2BB'}"/>` +
      `<text x="${f1(W - lw + 18)}" y="15.5" font-family="${MONO}" font-size="10" fill="${h.actif ? VERT : GRIS}">${live}</text>`,
  )
  // titre et infos
  const dispo = W - (h.total > 0 ? 70 : 0)
  p.push(
    `<text x="0" y="48" font-family="${SANS}" font-size="14.5" font-weight="700" fill="${ENCRE}">${xml(tenir(h.titre, dispo, 14.5))}</text>` +
      `<text x="0" y="66" font-family="${SANS}" font-size="11.5" fill="${GRIS}">${xml(tenir(h.meta, dispo - (h.echecs > 0 ? 55 : 0), 10.5))}` +
      (h.echecs > 0 ? `<tspan fill="${ROUGE}">  ·  ${h.echecs} échec${h.echecs > 1 ? 's' : ''}</tspan>` : '') +
      `</text>`,
  )
  // puces
  let x = 0
  const puce = (texte: string, fond: string, c: string, point?: string) => {
    const t = tenir(texte, Math.min(260, W - 80 - x), 10, true)
    const lp = largeur(t, 10, true) + (point ? 24 : 14)
    p.push(
      `<rect x="${f1(x)}" y="78" width="${f1(lp)}" height="20" rx="5" fill="${fond}"/>` +
        (point ? `<circle cx="${f1(x + 9)}" cy="88" r="3" fill="${point}"/>` : '') +
        `<text x="${f1(x + (point ? 17 : 7))}" y="91.5" font-family="${MONO}" font-size="10" fill="${c}">${xml(t)}</text>`,
    )
    x += lp + 6
  }
  if (h.branche) puce(`⑂ ${h.branche}`, AMBRE_FOND, AMBRE)
  if (h.etat) puce(h.etat.texte, PAGE, '#4D5A52', h.etat.point)
  const H = h.branche || h.etat ? 100 : h.total > 0 ? 86 : 74
  if (h.total > 0) p.push(anneauCorps(h.faites, h.total, W - 24, 58, 46))
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${p.join('')}</svg>`
}

// ---------------------------------------------------------------- schéma (bulles)

export type TypeBulle = 'outils' | 'git' | 'mcp' | 'agent'

/** Une ligne du détail d'une bulle : un outil (ou une commande git) et ses appels. */
export type Detail = { nom: string; n: number; echecs: number; glyphe: string }

/** Une bulle du schéma : les outils de Claude, git, un connecteur ou un type de sous-agent. */
export type Bulle = {
  cle: string
  label: string
  type: TypeBulle
  icone: Icone
  n: number
  echecs: number
  enCours: boolean
  /** Pour un type de sous-agent : combien ont été lancés. */
  lances: number
  detail: Detail[]
}

const COULEURS: Record<TypeBulle, { fond: string; bord: string; trait: string }> = {
  outils: { fond: '#EEF6EF', bord: VERT_VIF, trait: VERT },
  git: { fond: AMBRE_FOND, bord: '#D9B77E', trait: AMBRE },
  mcp: { fond: '#E9F3F4', bord: '#7FB5BB', trait: '#2F7480' },
  agent: { fond: '#F1ECF7', bord: '#B49AD3', trait: VIOLET },
}

const estUuid = (s: string): boolean => /^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(s)

/** Nom lisible d'un connecteur, d'après le nom de ses outils quand le serveur n'a qu'un identifiant. */
export const nomConnecteur = (outil: string): string => {
  const reste = outil.slice(5)
  const i = reste.indexOf('__')
  const serveur = i < 0 ? reste : reste.slice(0, i)
  const nom = i < 0 ? '' : reste.slice(i + 2)
  if (estUuid(serveur)) {
    const prefixe = /^([a-z]+)_/.exec(nom)?.[1]
    if (prefixe) return prefixe.charAt(0).toUpperCase() + prefixe.slice(1)
    return serveur.slice(0, 8)
  }
  return serveur.replace(/_/g, ' ')
}

/** Les outils internes de l'app (mcp__ccd_…) sont des outils de Claude, pas des connecteurs. */
const estConnecteur = (l: Ligne): boolean => l.categorie === 'mcp' && !l.outil.startsWith('mcp__ccd_')

const ajouterDetail = (d: Map<string, Detail>, nom: string, glyphe: string, l: Ligne) => {
  const x = d.get(nom) ?? { nom, n: 0, echecs: 0, glyphe }
  x.n += 1
  if (l.statut === 'erreur' || l.statut === 'refuse') x.echecs += 1
  d.set(nom, x)
}

const trier = (d: Map<string, Detail>): Detail[] => [...d.values()].sort((a, b) => b.n - a.n)

/** Les bulles du schéma : outils de Claude, git, chaque connecteur utilisé, chaque type de sous-agent. */
export const bullesSchema = (liste: Ligne[], parents: Record<string, string>): Bulle[] => {
  type Acc = Bulle & { d: Map<string, Detail> }
  const acc = new Map<string, Acc>()
  const prendre = (cle: string, label: string, type: TypeBulle, ic: Icone): Acc => {
    const b = acc.get(cle) ?? { cle, label, type, icone: ic, n: 0, echecs: 0, enCours: false, lances: 0, detail: [], d: new Map() }
    acc.set(cle, b)
    return b
  }
  const compter = (b: Acc, l: Ligne) => {
    b.n += 1
    if (l.statut === 'erreur' || l.statut === 'refuse') b.echecs += 1
    if (l.statut === 'en_cours') b.enCours = true
  }
  // Les sous-agents d'abord, regroupés par type, pour que leurs appels s'y rangent.
  const typeDeLancement = new Map<string, string>()
  for (const l of liste) {
    if (l.outil === 'Agent' && l.agentId === undefined) {
      const type = l.libelle.split(' · ')[0] || 'agent'
      typeDeLancement.set(l.id, type)
      const b = prendre(`agent:${type}`, type, 'agent', 'agent')
      b.lances += 1
      if (l.statut === 'en_cours') b.enCours = true
      if (l.statut === 'erreur' || l.statut === 'refuse') b.echecs += 1
    }
  }
  for (const l of liste) {
    if (l.categorie === 'plan') continue
    if (l.agentId !== undefined) {
      const parent = parents[l.agentId]
      const type = (parent !== undefined ? typeDeLancement.get(parent) : undefined) ?? 'sous-agent'
      const b = prendre(`agent:${type}`, type, 'agent', 'agent')
      compter(b, l)
      ajouterDetail(b.d, l.categorie === 'git' ? 'git' : l.categorie === 'mcp' ? nomConnecteur(l.outil) : l.outil, GLYPHE[iconeOutil(l)], l)
      continue
    }
    if (l.outil === 'Agent') continue
    if (l.categorie === 'git') {
      const b = prendre('git', 'git', 'git', 'git')
      compter(b, l)
      ajouterDetail(b.d, gitEnClair(l.libelle), GLYPHE.git, l)
      continue
    }
    if (estConnecteur(l)) {
      const nom = nomConnecteur(l.outil)
      const b = prendre(`mcp:${nom}`, nom, 'mcp', /browser|chrome/i.test(nom) ? 'web' : 'connecteur')
      compter(b, l)
      ajouterDetail(b.d, decouperMcp(l.outil)?.nom || nom, GLYPHE.connecteur, l)
      continue
    }
    const b = prendre('outils', 'Outils Claude', 'outils', 'claude')
    compter(b, l)
    ajouterDetail(b.d, l.outil.startsWith('mcp__') ? (decouperMcp(l.outil)?.nom ?? l.outil) : l.outil, GLYPHE[iconeOutil(l)], l)
  }
  const rang: Record<TypeBulle, number> = { outils: 0, git: 1, mcp: 2, agent: 3 }
  const toutes = [...acc.values()]
    .map(({ d, ...b }) => ({ ...b, label: b.lances > 1 ? `${b.label} ×${b.lances}` : b.label, detail: trier(d) }))
    .sort((a, b) => rang[a.type] - rang[b.type] || b.n - a.n)
  // Au plus 3 types de sous-agents et 4 connecteurs : le schéma reste lisible.
  const gardes = new Set([
    ...toutes.filter(b => b.type === 'agent').slice(0, 3),
    ...toutes.filter(b => b.type === 'mcp').slice(0, 4),
  ].map(b => b.cle))
  return toutes.filter(b => (b.type !== 'agent' && b.type !== 'mcp') || gardes.has(b.cle))
}

const compteBulle = (b: Bulle): string =>
  [
    String(b.n),
    b.echecs > 0 ? `${b.echecs} ✗` : '',
    b.enCours ? 'en cours' : b.type === 'agent' && b.lances > 0 ? 'fini' : '',
  ]
    .filter(Boolean)
    .join(' · ')

/** Le schéma en SVG, en paysage : Claude au centre, les bulles sur une ellipse large, chacune avec son logo. */
const schemaSvg = (bulles: Bulle[], couleurEtat: string, actif: boolean, depuis: string): string => {
  const cx = W / 2
  const n = bulles.length
  const rx = Math.max(80, Math.min(n <= 2 ? 170 : 215, W / 2 - 64))
  const ry = etroit() ? 122 : 92
  const maxN = Math.max(1, ...bulles.map(b => b.n))
  const traits: string[] = []
  const devant: string[] = []
  let haut = -46
  let bas = 46
  const pulse = (de: number, a: number, dur: string) =>
    `<animate attributeName="r" values="${f1(de)};${f1(a)};${f1(de)}" dur="${dur}" repeatCount="indefinite"/>`

  bulles.forEach((b, i) => {
    const deg = n === 1 ? -90 : -150 + (360 * i) / n
    const a = (deg * Math.PI) / 180
    const x = cx + rx * Math.cos(a)
    const y = ry * Math.sin(a)
    const col = COULEURS[b.type]
    const r = 18 + 14 * Math.sqrt(b.n / maxN)
    const ep = 1.5 + 2.5 * (b.n / maxN)
    const dessus = Math.sin(a) < -0.3
    const compte = compteBulle(b)
    const label = tenir(b.label, Math.min(170, W / 2.4), 12)
    const demi = Math.max(largeur(label, 12), largeur(compte, 10, true)) / 2 + 2
    const lx = Math.min(W - demi, Math.max(demi, x))
    const yl = dessus ? y - r - 22 : y + r + 16
    const yc = dessus ? y - r - 8 : y + r + 30
    haut = Math.min(haut, dessus ? yl - 13 : y - r - 6)
    bas = Math.max(bas, dessus ? y + r + 6 : yc + 5)
    const d = Math.hypot(x - cx, y)
    const ux = (x - cx) / d
    const uy = y / d
    traits.push(
      `<line x1="${f1(cx + 37 * ux)}" y1="${f1(37 * uy)}" x2="${f1(x - (r + 3) * ux)}" y2="${f1(y - (r + 3) * uy)}" stroke="${col.bord}" stroke-width="${f1(ep)}" stroke-linecap="round" opacity="${b.enCours ? 1 : 0.6}"` +
        (b.enCours
          ? ` stroke-dasharray="6 5"><animate attributeName="stroke-dashoffset" from="22" to="0" dur="0.8s" repeatCount="indefinite"/></line>`
          : '/>'),
    )
    // Plusieurs sous-agents du même type : une bulle en ombre derrière.
    const ombre =
      b.type === 'agent' && b.lances > 1
        ? `<circle cx="${f1(x + 6)}" cy="${f1(y + 4)}" r="${f1(r)}" fill="${col.fond}" stroke="${col.bord}" stroke-width="2"/>`
        : ''
    devant.push(
      (b.enCours
        ? `<circle cx="${f1(x)}" cy="${f1(y)}" r="${f1(r + 4)}" fill="none" stroke="${col.bord}" stroke-width="2" opacity="0.45">${pulse(r + 2, r + 8, '1.2s')}</circle>`
        : '') +
        ombre +
        `<circle cx="${f1(x)}" cy="${f1(y)}" r="${f1(r)}" fill="${col.fond}" stroke="${col.bord}" stroke-width="2"/>` +
        icone(b.icone, x, y, r * 0.95, col.trait) +
        (b.echecs > 0
          ? `<circle cx="${f1(x + r * 0.72)}" cy="${f1(y - r * 0.72)}" r="8" fill="${ROUGE}"/><text x="${f1(x + r * 0.72)}" y="${f1(y - r * 0.72 + 3.3)}" text-anchor="middle" font-family="${SANS}" font-size="9" font-weight="700" fill="#FFFFFE">${b.echecs}</text>`
          : '') +
        `<text x="${f1(lx)}" y="${f1(yl)}" text-anchor="middle" font-family="${SANS}" font-size="12" font-weight="700" fill="${ENCRE}">${xml(label)}</text>` +
        `<text x="${f1(lx)}" y="${f1(yc)}" text-anchor="middle" font-family="${MONO}" font-size="10" fill="${b.enCours ? col.trait : GRIS}">${xml(compte)}</text>`,
    )
  })

  const halo = actif
    ? `<circle cx="${cx}" cy="0" r="38" fill="none" stroke="${couleurEtat}" stroke-width="3" opacity="0.3">${pulse(36, 44, '1.6s')}</circle>`
    : ''
  const vide =
    n === 0
      ? `<text x="${cx}" y="64" text-anchor="middle" font-family="${SANS}" font-size="12" fill="${GRIS}">Aucun outil utilisé pour l’instant</text>`
      : ''
  if (n === 0) bas = 72
  const top = haut - 26
  const H = bas - top
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${f1(H)}" viewBox="0 ${f1(top)} ${W} ${f1(H)}">` +
    `<text x="0" y="${f1(top + 10)}" font-family="${MONO}" font-size="9.5" letter-spacing="1" fill="${GRIS_CLAIR}">OUTILS UTILISÉS</text>` +
    (depuis ? `<text x="${W}" y="${f1(top + 10)}" text-anchor="end" font-family="${MONO}" font-size="9.5" fill="${GRIS_CLAIR}">depuis ${depuis}</text>` : '') +
    traits.join('') +
    halo +
    `<circle cx="${cx}" cy="0" r="34" fill="#25312B" stroke="${couleurEtat}" stroke-width="3"/>` +
    icone('claude', cx, -7, 19, '#B4F5CE') +
    `<text x="${cx}" y="17" text-anchor="middle" font-family="${SANS}" font-size="10" font-weight="800" fill="#FFFFFE">Claude</text>` +
    devant.join('') +
    vide +
    `</svg>`
  )
}

/** Le détail d'une bulle : un outil par ligne, avec une barre ; les petits regroupés. */
const detailSvg = (b: Bulle): string => {
  const lignesD = b.detail.length > 7 ? [...b.detail.slice(0, 6)] : [...b.detail]
  const reste = b.detail.slice(lignesD.length)
  if (reste.length > 0) {
    lignesD.push({
      nom: `${reste.length} autre${reste.length > 1 ? 's' : ''} outil${reste.length > 1 ? 's' : ''}`,
      n: reste.reduce((s, x) => s + x.n, 0),
      echecs: reste.reduce((s, x) => s + x.echecs, 0),
      glyphe: '•',
    })
  }
  const maxN = Math.max(1, ...lignesD.map(x => x.n))
  const H = 40 + Math.max(1, lignesD.length) * 22
  const p: string[] = [
    `<rect x="0.5" y="0.5" width="${W - 1}" height="${H - 1}" rx="9" fill="${VERT_FOND}" stroke="${VERT_BORD}"/>`,
    `<text x="14" y="24" font-family="${SANS}" font-size="12" font-weight="700" fill="${ENCRE}">${xml(tenir(b.label, W / 2 - 20, 12))}</text>`,
    `<text x="${W - 14}" y="24" text-anchor="end" font-family="${MONO}" font-size="9.5" fill="${GRIS_CLAIR}">${b.n} appel${b.n > 1 ? 's' : ''}${b.echecs > 0 ? ` · ${b.echecs} échec${b.echecs > 1 ? 's' : ''}` : ''}</text>`,
  ]
  if (lignesD.length === 0) {
    p.push(`<text x="14" y="52" font-family="${SANS}" font-size="12" fill="${GRIS}">Aucun appel pour l’instant.</text>`)
  }
  const bw = etroit() ? 48 : 96
  lignesD.forEach((d, i) => {
    const y = 52 + i * 22
    const autres = d.glyphe === '•' && i === lignesD.length - 1 && reste.length > 0
    p.push(
      `<text x="16" y="${y}" font-family="${SANS}" font-size="12" fill="#4D5A52">${xml(d.glyphe)}</text>` +
        `<text x="36" y="${y}" font-family="${SANS}" font-size="12" fill="${autres ? GRIS : '#4D5A52'}">${xml(tenir(d.nom, W - bw - 120, 12))}</text>` +
        `<text x="${W - bw - 28}" y="${y}" text-anchor="end" font-family="${MONO}" font-size="10.5" fill="${d.echecs > 0 ? ROUGE : GRIS}">${d.n}${d.echecs > 0 ? ` · ${d.echecs} ✗` : ''}</text>` +
        `<rect x="${W - bw - 14}" y="${y - 7}" width="${bw}" height="5" rx="2.5" fill="#D6E7D9"/>` +
        `<rect x="${W - bw - 14}" y="${y - 7}" width="${f1(Math.max(3, (bw * d.n) / maxN))}" height="5" rx="2.5" fill="${VERT_VIF}"/>`,
    )
  })
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${p.join('')}</svg>`
}

/** Les connecteurs branchés pas encore utilisés : les noms lisibles, et combien d'autres. */
export const connecteursLibres = (
  serveurs: readonly { name: string; state: string }[] | undefined,
  utilises: string[],
): { noms: string[]; autres: number } => {
  const u = utilises.map(x => x.toLowerCase())
  const noms: string[] = []
  let autres = 0
  for (const s of serveurs ?? []) {
    if (s.state !== 'connected') continue
    if (/^(ccd_|plugin-authoring|mcp-registry|scheduled-tasks|Claude_Browser|claude-in-chrome|terminal|visualize)/i.test(s.name)) continue
    const nom = s.name.replace(/^claude\.ai /, '').replace(/^plugin:[^:]+:/, '')
    if (u.some(x => nom.toLowerCase().includes(x) || x.includes(nom.toLowerCase()))) continue
    if (estUuid(nom)) autres += 1
    else noms.push(nom)
  }
  return { noms, autres }
}

// ---------------------------------------------------------------- workflow

/** Le verbe et l'objet d'une action, pour la phrase « Édite …/notes.md ». */
export const phrase = (l: Ligne): { verbe: string; objet: string } => {
  const sans = (p: string) => l.libelle.replace(new RegExp(`^${p}\\s*`), '')
  if (l.categorie === 'ecriture') return { verbe: l.outil === 'Write' ? 'Écrit' : 'Édite', objet: sans(l.outil) }
  if (l.outil === 'Read') return { verbe: 'Lit', objet: sans('Read') }
  if (l.categorie === 'lecture') return { verbe: 'Cherche', objet: sans(l.outil) }
  if (l.categorie === 'git') return { verbe: 'Git', objet: l.libelle }
  if (l.categorie === 'shell') return { verbe: 'Lance', objet: l.libelle }
  if (l.outil === 'Agent') return { verbe: 'Délègue à', objet: l.libelle }
  if (l.categorie === 'agent') return { verbe: 'Écrit à', objet: l.libelle.replace(/^message → /, '') }
  if (l.categorie === 'mcp') return { verbe: 'Appelle', objet: l.libelle }
  return { verbe: 'Utilise', objet: l.outil }
}

/** Ce que veut dire une commande git, en clair. */
export const gitEnClair = (libelle: string): string => {
  const der = libelle.split(' · ').pop() ?? libelle
  const [cmd = '', a = ''] = der.split(' ')
  if (/^(pr|mr)$/.test(cmd)) return a === 'create' ? 'Demande de fusion ouverte' : 'Demandes de fusion'
  if (cmd === 'checkout' || cmd === 'switch') return /^-[bcB]$/.test(a) ? 'Branche créée' : 'Changement de branche'
  const sens: Record<string, string> = {
    commit: 'Commit',
    push: 'Envoi (push)',
    pull: 'Récupération (pull)',
    fetch: 'Récupération (fetch)',
    add: 'Ajout à l’index',
    init: 'Dépôt créé',
    log: 'Historique lu',
    status: 'État lu',
    diff: 'Différences lues',
    branch: 'Branches',
    merge: 'Fusion',
    rebase: 'Rebase',
    worktree: 'Worktree',
    clone: 'Clonage',
    stash: 'Remise de côté',
    tag: 'Étiquette',
    reset: 'Retour arrière',
    restore: 'Restauration',
    show: 'Commit lu',
  }
  return sens[cmd] ?? (/^[a-z][a-z-]*$/.test(cmd) ? `git ${cmd}` : 'Autre commande git')
}

const NOM_BRANCHE = /^[A-Za-z0-9][A-Za-z0-9._/-]*$/

/** La branche courante d'après les commandes git réussies (checkout, switch, worktree), nom valide seulement. */
export const brancheDe = (liste: Ligne[]): string | undefined => {
  for (const l of [...liste].reverse()) {
    if (l.categorie !== 'git' || l.statut !== 'ok') continue
    for (const seg of l.libelle.split(' · ').reverse()) {
      const m = /^(?:checkout|switch)(?:\s+-[bcB])?\s+(\S+)$/.exec(seg) ?? /^(?:checkout|switch)\s+-[bcB]\s+(\S+)/.exec(seg)
      const nom = m?.[1]
      if (nom && nom !== '.' && NOM_BRANCHE.test(nom) && !nom.endsWith('.md')) return nom
      const w = /^worktree add \S+\s+(\S+)$/.exec(seg)
      if (w?.[1] && NOM_BRANCHE.test(w[1])) return w[1]
    }
  }
  return undefined
}

type Pas = {
  nom: string
  etat: 'fait' | 'encours' | 'avenir' | 'echec'
  info: string
  num?: number
  maintenant?: { verbe: string; objet: string; puces: string[]; qui: string }
}

/** Le workflow en SVG, pleine largeur : la progression qui défile, puis git et le commit en pied. */
const workflowSvg = (o: {
  titre: string
  compteur: string
  compteurC: string
  avant: number
  pas: Pas[]
  apres: number
  git: { label: string; quand: string; echec: boolean } | undefined
  commit: { texte: string; c: string }
}): string => {
  const X = 14
  const p: string[] = []
  const fond: string[] = []
  p.push(
    `<text x="0" y="10" font-family="${MONO}" font-size="9.5" letter-spacing="1" fill="${GRIS_CLAIR}">${xml(o.titre)}</text>` +
      `<text x="${W}" y="10" text-anchor="end" font-family="${MONO}" font-size="9.5" fill="${o.compteurC}">${xml(o.compteur)}</text>`,
  )
  let y = 26
  const centres: { y: number; etat: Pas['etat'] }[] = []
  if (o.avant > 0) {
    const c = y + 8
    centres.push({ y: c, etat: 'fait' })
    p.push(
      `<circle cx="${X}" cy="${c}" r="5" fill="${VERT_DOUX}" stroke="#CFE5D3"/>` +
        `<text x="36" y="${c + 3.5}" font-family="${MONO}" font-size="9.5" fill="${GRIS_CLAIR}">${o.avant} ÉTAPE${o.avant > 1 ? 'S' : ''} TERMINÉE${o.avant > 1 ? 'S' : ''}</text>`,
    )
    y += 26
  }
  for (const s of o.pas) {
    const c = y + 10
    centres.push({ y: c, etat: s.etat })
    const fait = s.etat === 'fait' || s.etat === 'echec'
    const nomC = fait ? '#7D8981' : s.etat === 'encours' ? ENCRE : '#344139'
    const infoC = s.etat === 'encours' ? '#44885A' : s.etat === 'echec' ? ROUGE : '#98A29B'
    let noeud: string
    if (s.etat === 'fait') {
      noeud =
        `<circle cx="${X}" cy="${c}" r="9" fill="${VERT_DOUX}" stroke="#CFE5D3"/>` +
        `<path d="M${X - 3.8} ${c + 0.2}L${X - 1} ${c + 3}L${X + 4} ${c - 2.8}" fill="none" stroke="#47885B" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>`
    } else if (s.etat === 'echec') {
      noeud =
        `<circle cx="${X}" cy="${c}" r="9" fill="#FDE7E4" stroke="#F1B8AF"/>` +
        `<path d="M${X - 3} ${c - 3}L${X + 3} ${c + 3}M${X + 3} ${c - 3}L${X - 3} ${c + 3}" stroke="${ROUGE}" stroke-width="1.7" stroke-linecap="round"/>`
    } else if (s.etat === 'encours') {
      noeud =
        `<circle cx="${X}" cy="${c}" r="12" fill="none" stroke="${VERT_VIF}" stroke-width="1.5" opacity="0.5"><animate attributeName="r" values="10;14;10" dur="1.6s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.6;0;0.6" dur="1.6s" repeatCount="indefinite"/></circle>` +
        `<circle cx="${X}" cy="${c}" r="9" fill="#EDF7EF" stroke="${VERT_VIF}"/>` +
        `<circle cx="${X}" cy="${c}" r="3.5" fill="#37824C"/>`
    } else {
      noeud =
        `<circle cx="${X}" cy="${c}" r="9" fill="${BLANC}" stroke="#D6DED7"/>` +
        `<text x="${X}" y="${c + 3.3}" text-anchor="middle" font-family="${MONO}" font-size="9" fill="${GRIS_CLAIR}">${s.num ?? ''}</text>`
    }
    const dessous = etroit() && s.info !== ''
    const infoL = dessous ? 0 : largeur(s.info, 9.5, true)
    p.push(
      noeud +
        `<text x="36" y="${c + 4.5}" font-family="${SANS}" font-size="${s.etat === 'encours' ? 13 : 12.5}" font-weight="${s.etat === 'encours' ? 700 : 600}" fill="${nomC}">${xml(tenir(s.nom, W - 50 - infoL, 12.5))}</text>` +
        (s.info === ''
          ? ''
          : dessous
            ? `<text x="36" y="${c + 19}" font-family="${MONO}" font-size="9.5" fill="${infoC}">${xml(tenir(s.info, W - 40, 9.5, true))}</text>`
            : `<text x="${W}" y="${c + 4}" text-anchor="end" font-family="${MONO}" font-size="9.5" fill="${infoC}">${xml(s.info)}</text>`),
    )
    y += dessous ? 44 : 34
    const m = s.maintenant
    if (m) {
      const bx = 36
      const bw = W - bx
      fond.push(`<rect x="${bx}" y="${y - 4}" width="${bw}" height="68" rx="8" fill="${VERT_FOND}" stroke="${VERT_BORD}"/>`)
      const qui = etroit() ? '' : m.qui
      const quiL = qui === '' ? 0 : largeur(qui, 9, true)
      const vL = largeur(m.verbe, 11.5) + 8
      p.push(
        `<text x="${bx + 12}" y="${y + 17}" font-family="${SANS}" font-size="11.5" font-weight="700" fill="#2E3B32">${xml(m.verbe)}</text>` +
          `<text x="${f1(bx + 12 + vL)}" y="${y + 17}" font-family="${SANS}" font-size="11.5" fill="#647068">${xml(tenir(m.objet, bw - 40 - vL - quiL, 11.5))}</text>` +
          `<text x="${bx + bw - 12}" y="${y + 17}" text-anchor="end" font-family="${MONO}" font-size="9" fill="${VIOLET}">${xml(qui)}</text>`,
      )
      let px = bx + 12
      m.puces.forEach((pu, k) => {
        const pl = largeur(pu, 9.5, true) + 16
        if (px + pl > bx + bw - 8) return
        p.push(
          `<rect x="${f1(px)}" y="${y + 30}" width="${f1(pl)}" height="22" rx="5" fill="${BLANC}" stroke="${k === 0 ? VERT_VIF : '#DFE7DF'}"/>` +
            `<text x="${f1(px + 8)}" y="${y + 45}" font-family="${MONO}" font-size="9.5" fill="#59745F">${xml(pu)}</text>`,
        )
        px += pl + 6
      })
      y += 74
    }
  }
  if (o.apres > 0) {
    const c = y + 6
    centres.push({ y: c, etat: 'avenir' })
    p.push(
      `<circle cx="${X}" cy="${c}" r="4" fill="${BLANC}" stroke="#D6DED7"/>` +
        `<text x="36" y="${c + 3.5}" font-family="${MONO}" font-size="9.5" fill="${GRIS_CLAIR}">+${o.apres} ÉTAPE${o.apres > 1 ? 'S' : ''} À VENIR</text>`,
    )
    y += 22
  }
  const premier = centres[0]
  const dernier = centres[centres.length - 1]
  const toutFait = centres.every(c => c.etat === 'fait' || c.etat === 'echec')
  const filet =
    premier && dernier && premier !== dernier
      ? `<line x1="${X}" y1="${premier.y}" x2="${X}" y2="${dernier.y}" stroke="${toutFait ? '#CFE5D3' : FILET}" stroke-width="1.2"/>`
      : ''
  const iCours = centres.findIndex(c => c.etat === 'encours')
  const ici = iCours >= 0 ? centres[iCours] : undefined
  const suivant = iCours >= 0 ? centres[iCours + 1] : undefined
  const flux =
    ici && suivant
      ? `<line x1="${X}" y1="${ici.y + 10}" x2="${X}" y2="${suivant.y - 10}" stroke="${VERT_VIF}" stroke-width="1.6" stroke-dasharray="3 4"><animate attributeName="stroke-dashoffset" from="14" to="0" dur="0.9s" repeatCount="indefinite"/></line>`
      : ''

  // Pied : dernière action git, commit.
  y += 4
  p.push(`<line x1="0" y1="${y}" x2="${W}" y2="${y}" stroke="${FILET_DOUX}"/>`)
  y += 22
  const gauche = o.git
    ? `<tspan fill="${GRIS}">⑂ </tspan><tspan fill="${ENCRE}">${xml(o.git.label)}</tspan>` +
      (o.git.echec ? `<tspan fill="${GRIS}"> · </tspan><tspan fill="${ROUGE}">échec</tspan>` : '') +
      (etroit() ? '' : `<tspan fill="${GRIS}"> · ${xml(o.git.quand)}</tspan>`)
    : `<tspan fill="${GRIS_CLAIR}">⑂ Aucune action git</tspan>`
  const commitSvg = `<tspan fill="${GRIS}">Commit </tspan><tspan fill="${o.commit.c}">${xml(o.commit.texte)}</tspan>`
  if (etroit()) {
    p.push(
      `<text x="0" y="${y}" font-family="${MONO}" font-size="10">${gauche}</text>` +
        `<text x="0" y="${y + 18}" font-family="${MONO}" font-size="10">${o.git ? `<tspan fill="${GRIS}">${xml(o.git.quand)} · </tspan>` : ''}${commitSvg}</text>`,
    )
    y += 18
  } else {
    p.push(
      `<text x="0" y="${y}" font-family="${MONO}" font-size="10">${gauche}</text>` +
        `<text x="${W}" y="${y}" text-anchor="end" font-family="${MONO}" font-size="10">${commitSvg}</text>`,
    )
  }
  y += 8
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${y}" viewBox="0 0 ${W} ${y}">${fond.join('')}${filet}${flux}${p.join('')}</svg>`
}

const pastille = (l: Ligne): string => {
  if (l.statut === 'en_cours') return l.arrierePlan ? 'en fond' : 'en cours'
  if (l.statut === 'ok') return `✓ ${l.fin !== undefined ? duree(l.fin - l.debut) : ''}`.trim()
  return l.statut === 'erreur' ? '✗ échec' : '✗ refusé'
}

/** Durée courte : « 12 s », « 1 min 50 », « 1 h 05 ». */
export const dureeCourte = (ms: number): string => {
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 60) return `${s} s`
  if (s < 3600) return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')}`
  return `${Math.floor(s / 3600)} h ${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}`
}

// ---------------------------------------------------------------- hooks

let actif = false
let ouvert = false
// Sous-agents dont le tour est fini (au cas où agent.spawn rend la main après).
const agentsFinis = new Set<string>()

/** N'ouvre le pane que si une surface peut le dessiner : sinon, rien (pas de message dans le chat). */
async function ouvrir($: EngineInterface): Promise<void> {
  if (ouvert) return
  const surfaces = await $.session.surfaces().catch(() => [])
  if (surfaces.length === 0) return
  const r = await $.ui.open({ id: PANE, title: TITRE }).catch(() => undefined)
  ouvert = r?.isPlaced === true
}

export const register: Register = on => {

  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'activite',
      description: "Rouvrir le pane Activité Claude (ce que fait la session, en direct)",
    })
    void ouvrir($)
    // L'horloge de l'état se redessine chaque seconde pendant un tour.
    $.clock.every(1000, () => {
      if (actif) $.ui.invalidate('ui.render')
    })

    return next(e)
  })

  on('command.run', { command: 'activite' }, async $ => {
    await $.ui.open({ id: PANE, title: TITRE })
    ouvert = true

    return { text: 'Pane Activité Claude ouvert.' }
  })

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      actif = true
      void ouvrir($)
      const maintenant = await $.clock.now()
      await update($, etat, () => ({ actif: true, enCours: [], depuis: maintenant }))
    }

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const maintenant = await $.clock.now()
    if (e.agentId === undefined) {
      actif = false
      await update($, etat, () => ({ actif: false, enCours: [], depuis: maintenant }))
    } else {
      // Un sous-agent a fini son tour : son appel Agent lancé en fond est fini.
      const id = e.agentId
      agentsFinis.add(id)
      await update($, lignes, l =>
        l.map(x => (x.enfantId === id && x.statut === 'en_cours' ? { ...x, statut: 'ok', fin: maintenant } : x)),
      )
    }

    return next(e)
  })

  on('agent.spawn', async ($, e, next) => {
    // Un agent lancé en fond finit au turn.complete de son tour, pas au retour de l'appel Agent :
    // la ligne est marquée avant que l'appel Agent rende la main.
    if (e.background === true) {
      await update($, lignes, l => l.map(x => (x.id === e.tool_use_id ? { ...x, arrierePlan: true } : x)))
    }
    const lance = await next(e)
    const id = lance.deny === undefined ? lance.agentId : undefined
    if (id !== undefined) {
      await update($, agents, m => ({ ...m, [id]: e.tool_use_id }))
      const fini = agentsFinis.has(id)
      const maintenant = await $.clock.now()
      await update($, lignes, l =>
        l.map(x =>
          x.id === e.tool_use_id
            ? { ...x, enfantId: id, ...(fini && x.statut === 'en_cours' ? { statut: 'ok' as const, fin: maintenant } : {}) }
            : x,
        ),
      )
    }

    return lance
  })

  on('tool.call', async ($, e, next) => {
    const args = e as unknown as Args
    const principal = e.agentId === undefined
    const debut = await $.clock.now()
    const { categorie, libelle } = classer(e.tool, args)
    let etape: number | undefined
    await update($, taches, t => {
      etape = etapeDe(t)
      return t
    })
    const arrierePlan = e.tool === 'Agent' && args.run_in_background === true
    const ligne: Ligne = {
      id: e.tool_use_id,
      debut,
      categorie,
      outil: e.tool,
      libelle,
      statut: 'en_cours',
      ...(principal ? {} : { agentId: e.agentId }),
      ...(etape !== undefined ? { etape } : {}),
      ...(arrierePlan ? { arrierePlan } : {}),
    }
    await update($, lignes, l => [...l, ligne].slice(-MAX_LIGNES))
    if (principal) {
      await update($, etat, s => ({
        ...s,
        actif: true,
        enCours: [...s.enCours, { id: e.tool_use_id, nom: nomCourt(e.tool) }],
      }))
    }

    let statut: Statut = 'erreur'
    try {
      const fait = await next(e)
      statut = fait.deny !== undefined ? 'refuse' : fait.isError ? 'erreur' : 'ok'
      if (principal && statut === 'ok' && categorie === 'plan') {
        await update($, taches, t => appliquerPlan(t, e.tool, args))
        // Une nouvelle liste (items ou todos) : ses étapes repartent de cet appel.
        if (Array.isArray(args.items) || e.tool === 'TodoWrite') await update($, debutPlan, () => debut)
      }

      return fait
    } finally {
      const fin = await $.clock.now()
      // Un agent lancé en fond reste « en fond » jusqu'à la fin de son tour.
      await update($, lignes, l =>
        l.map(x => (x.id === ligne.id && !(x.arrierePlan && statut === 'ok') ? { ...x, fin, statut } : x)),
      )
      if (principal) {
        await update($, etat, s => ({
          ...s,
          enCours: s.enCours.filter(c => c.id !== e.tool_use_id),
          depuis: fin,
        }))
      }
    }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const elements = $.ui.resolve(e)
    const { Box, Text, Button } = elements
    W = largeurDessin(e.props.bodyColumns)
    // Le terminal n'a pas de Svg (il en dessinerait une case vide) : il reçoit du texte.
    const Svg = e.surface !== 'terminal' && 'Svg' in elements ? elements.Svg : undefined
    const [liste, plan, s, parents, maintenant, v, choisie, serveurs, dp] = await Promise.all([
      read($, lignes),
      read($, taches),
      read($, etat),
      read($, agents),
      $.clock.now(),
      read($, vue),
      read($, selection),
      $.state
        .get({ plugin: 'engine', key: 'servers' })
        .then(r => r.value)
        .catch(() => undefined),
      read($, debutPlan),
    ])

    // ---- tâches et état
    const faites = plan.filter(t => t.status === 'completed').length
    const iCourante = plan.findIndex(t => t.status === 'in_progress')
    const courante = plan[iCourante]
    const toutFini = plan.length > 0 && faites === plan.length
    const titre =
      plan.length === 0
        ? 'Pas de liste de tâches'
        : courante
          ? courante.content
          : toutFini
            ? 'Toutes les étapes terminées'
            : 'En attente de l’étape suivante'
    const outil = s.enCours[s.enCours.length - 1]
    const ecoule = s.depuis > 0 ? `${Math.max(0, Math.round((maintenant - s.depuis) / 1000))} s` : ''
    const etatVu = !s.actif
      ? { point: '#B8C2BB', label: 'Au repos', chrono: '' }
      : outil
        ? { point: '#57C784', label: `${outil.nom}${s.enCours.length > 1 ? ` (+${s.enCours.length - 1})` : ''}`, chrono: ecoule }
        : { point: '#E0A84A', label: 'Réflexion…', chrono: ecoule }
    const etatTexte = `${etatVu.label}${etatVu.chrono !== '' ? ` · ${etatVu.chrono}` : ''}`

    // ---- widget : anneau, étape, état
    if (e.props.placement === 'widget') {
      return (
        <Box flexDirection="row" alignItems="center" gap={2} padding={1}>
          {Svg ? (
            <Svg source={finir(anneauSvg(faites, plan.length, 40))} alt={`Tâches : ${faites} sur ${plan.length}`} width={40} height={40} />
          ) : (
            <Text color="success" bold>{plan.length > 0 ? `${faites}/${plan.length}` : '-'}</Text>
          )}
          <Box flexDirection="column" gap={0} flexShrink={1}>
            <Text color="text" bold wrap="truncate-end">{titre}</Text>
            <Text color="inactive" wrap="truncate-end">
              <Text color={etatVu.point}>● </Text>
              {etatTexte}
            </Text>
          </Box>
        </Box>
      )
    }

    const principal = liste.filter(l => l.agentId === undefined && l.categorie !== 'plan')
    const outilsVus = liste.filter(l => l.categorie !== 'plan').length
    const echecs = liste.filter(l => l.statut === 'erreur' || l.statut === 'refuse').length
    const branche = brancheDe(liste)
    const premier = liste[0]
    // La durée affichée : celle de la liste de tâches en cours, sinon celle de la session.
    const dureeSession = plan.length > 0 && dp > 0 ? dureeCourte(maintenant - dp) : premier ? dureeCourte(maintenant - premier.debut) : ''
    const meta = [
      plan.length === 0 ? '' : toutFini ? `${plan.length} étapes` : `Étape ${Math.min(plan.length, iCourante >= 0 ? iCourante + 1 : faites + 1)} sur ${plan.length}`,
      `${outilsVus} outil${outilsVus > 1 ? 's' : ''}`,
      !s.actif && dureeSession ? dureeSession : '',
    ]
      .filter(Boolean)
      .join('  ·  ')
    const altEntete = [
      s.actif ? 'Agent en cours' : 'Claude au repos',
      titre,
      meta.replace(/ {2}/g, ' '),
      echecs > 0 ? `${echecs} échec${echecs > 1 ? 's' : ''}` : '',
      plan.length > 0 ? `tâches ${faites}/${plan.length}` : '',
      branche ? `branche ${branche}` : '',
      s.actif ? etatTexte : '',
    ]
      .filter(Boolean)
      .join(' · ')

    const carte = (enfants: unknown, cle: string) => (
      <Box key={cle} flexDirection="column" gap={1} paddingX={1}>
        {enfants as never}
      </Box>
    )

    const entete = carte(
      Svg ? (
        <Svg
          source={finir(enteteSvg({
            actif: s.actif,
            heure: heureParis(maintenant).slice(0, 5),
            titre,
            meta,
            echecs,
            branche,
            etat: s.actif ? { point: etatVu.point, texte: etatTexte } : undefined,
            faites,
            total: plan.length,
          }))}
          alt={altEntete}
        />
      ) : (
        <Box flexDirection="column">
          <Text color="text" bold wrap="truncate-end">{`${plan.length > 0 ? `${faites}/${plan.length}  ` : ''}${titre}`}</Text>
          <Text color="inactive" wrap="truncate-end">{altEntete}</Text>
        </Box>
      ),
      'entete',
    )

    // Onglets : les boutons de l'app sur fond transparent ; l'onglet actif est le bouton principal.
    const onglet = (id: Vue, label: string) => (
      <Button key={`vue-${id}`} label={label} variant={v === id ? 'primary' : 'secondary'} onPress={() => update($, vue, () => id)} />
    )
    const onglets = (
      <Box flexDirection="row" gap={1} paddingX={1}>
        {onglet('schema', 'Schéma')}
        {onglet('workflow', 'Workflow')}
      </Box>
    )

    // ---- vue schéma
    if (v === 'schema') {
      const bulles = bullesSchema(liste, parents)
      const alt = `Outils utilisés : ${bulles.map(b => `${b.label} ${b.n}`).join(', ') || 'aucun'}`
      const ouverte = bulles.find(b => b.cle === choisie)
      const libres = connecteursLibres(
        serveurs,
        bulles.filter(b => b.type === 'mcp').map(b => b.label),
      )
      const dernier = [...principal].reverse()[0]

      return (
        <Box flexDirection="column" gap={1} padding={1} minHeight="100%">
          {entete}
          {onglets}
          {carte(
            [
              Svg ? (
                <Svg key="schema" source={finir(schemaSvg(bulles, etatVu.point, s.actif, premier ? heureParis(premier.debut).slice(0, 5) : ''))} alt={alt} />
              ) : (
                <Text key="schema" color="inactive">{alt}</Text>
              ),
              <Box key="bulles" flexDirection="row" flexWrap="wrap" gap={1}>
                {bulles.map(b => (
                  // Boutons de l'app : la bulle ouverte est le bouton principal, marquée ▾.
                  <Button
                    key={`bulle-${b.cle}`}
                    label={`${b.cle === choisie ? '▾' : '▸'} ${GLYPHE[b.icone]} ${b.label} · ${b.n}`}
                    variant={b.cle === choisie ? 'primary' : 'secondary'}
                    onPress={() => update($, selection, x => (x === b.cle ? '' : b.cle))}
                  />
                ))}
              </Box>,
              ouverte !== undefined &&
                (Svg ? (
                  <Svg key="detail" source={finir(detailSvg(ouverte))} alt={`${ouverte.label} · détail : ${ouverte.detail.map(d => `${d.nom} ${d.n}`).join(', ')}`} />
                ) : (
                  <Box key="detail" flexDirection="column">
                    <Text color="text" bold>{`${ouverte.label} · détail`}</Text>
                    {ouverte.detail.slice(0, 10).map(d => (
                      <Text key={`d-${d.nom}`} color="text">{`${d.glyphe} ${d.nom}  ${d.n}${d.echecs > 0 ? ` · ${d.echecs} ✗` : ''}`}</Text>
                    ))}
                  </Box>
                )),
              (libres.noms.length > 0 || libres.autres > 0) && (
                <Text key="libres" color="inactive" wrap="truncate-end">
                  {`Branchés, pas utilisés : ${[...libres.noms.slice(0, 6), ...(libres.noms.length > 6 || libres.autres > 0 ? [`+${Math.max(0, libres.noms.length - 6) + libres.autres}`] : [])].join(' · ')}`}
                </Text>
              ),
              dernier !== undefined && (
                <Text key="dernier" color="inactive" wrap="truncate-end">
                  {'Dernier : '}
                  <Text color="text" bold>{dernier.libelle}</Text>
                  {` · ${pastille(dernier)}`}
                </Text>
              ),
            ],
            'carte-schema',
          )}
          {/* Temporaire : sert à caler la largeur des dessins sur celle du pane. */}
          <Text color="inactive">{`largeur : ${e.props.bodyColumns} colonnes → ${W} px`}</Text>
        </Box>
      )
    }

    // ---- vue workflow
    const agentFond = [...principal].reverse().find(l => l.outil === 'Agent' && l.statut === 'en_cours')
    const qui = agentFond ? `SOUS-AGENT · ${agentFond.libelle.split(' · ')[0] ?? ''}`.toUpperCase() : 'AGENT PRINCIPAL'
    const puce = (l: Ligne) =>
      `${GLYPHE[iconeOutil(l)]} ${l.categorie === 'git' ? 'git' : l.categorie === 'mcp' ? nomConnecteur(l.outil) : l.outil}`
    const puces = (ls: Ligne[]) => [...new Set([...ls].reverse().map(puce))].slice(0, 4)
    const actionDe = (ls: Ligne[]): Pas['maintenant'] => {
      const l = ls[ls.length - 1]
      if (!l) return { verbe: 'Réfléchit', objet: '', puces: [], qui }
      return { ...phrase(l), puces: puces(ls), qui }
    }
    const nbOutils = (n: number) => `${n} outil${n > 1 ? 's' : ''}`

    let pas: Pas[] = []
    let avant = 0
    let apres = 0
    let titreW = 'PROGRESSION'
    let compteur: string
    let compteurC = GRIS
    if (plan.length > 0) {
      compteur = toutFini ? `${faites} / ${plan.length} · TERMINÉ` : `${faites} / ${plan.length}${dureeSession ? ` · ${dureeSession}` : ''}`
      if (toutFini) compteurC = VERT
      const ici = iCourante >= 0 ? iCourante : toutFini ? plan.length - 1 : Math.max(0, plan.findIndex(t => t.status === 'pending'))
      const debut = toutFini ? Math.max(0, plan.length - 3) : Math.max(0, ici - 2)
      const fin = toutFini ? plan.length : Math.min(plan.length, ici + 3)
      avant = debut
      apres = plan.length - fin
      let premierAvenir = true
      pas = plan.slice(debut, fin).map((t, k) => {
        const num = debut + k + 1
        const ls = principal.filter(l => l.etape === num && l.debut >= dp)
        const n = ls.length
        const ko = ls.filter(l => l.statut === 'erreur' || l.statut === 'refuse').length
        const d0 = ls[0]?.debut
        const d1 = Math.max(0, ...ls.map(l => l.fin ?? l.debut))
        if (t.status === 'completed') {
          if (ko > 0) return { nom: t.content, etat: 'echec', info: `✓ ${nbOutils(n)} · ${ko} échec${ko > 1 ? 's' : ''}` }
          const dur = d0 !== undefined && d1 - d0 >= 1000 ? ` · ${dureeCourte(d1 - d0)}` : ''
          return { nom: t.content, etat: 'fait', info: n > 0 ? `✓ ${nbOutils(n)}${dur}` : '✓' }
        }
        if (t.status === 'in_progress') {
          const depuisEtape = d0 !== undefined ? ` · ${dureeCourte(maintenant - d0)}` : ''
          return { nom: t.content, etat: 'encours', info: `EN COURS${depuisEtape}`, maintenant: actionDe(ls) }
        }
        const info = premierAvenir ? 'ENSUITE' : ''
        premierAvenir = false
        return { nom: t.content, etat: 'avenir', info, num }
      })
    } else {
      // Sans liste de tâches : les dernières actions défilent.
      titreW = 'ACTIVITÉ RÉCENTE'
      const recents = principal.slice(-5)
      compteur = `${principal.length} action${principal.length > 1 ? 's' : ''}`
      avant = Math.max(0, principal.length - recents.length)
      pas = recents.map(l => {
        const ph = phrase(l)
        const nom = `${ph.verbe} ${ph.objet}`.trim()
        if (l.statut === 'en_cours') return { nom, etat: 'encours', info: pastille(l).toUpperCase(), maintenant: { ...ph, puces: [puce(l)], qui } }
        if (l.statut === 'ok') return { nom, etat: 'fait', info: pastille(l) }
        return { nom, etat: 'echec', info: pastille(l) }
      })
    }

    const derGit = [...liste].reverse().find(l => l.categorie === 'git')
    const git = derGit
      ? {
          label: gitEnClair(derGit.libelle),
          quand: ilYa(maintenant - (derGit.fin ?? derGit.debut)),
          echec: derGit.statut === 'erreur' || derGit.statut === 'refuse',
        }
      : undefined
    const iCommit = liste.map(l => l.categorie === 'git' && l.statut === 'ok' && /(^| · )commit\b/.test(l.libelle)).lastIndexOf(true)
    const iEcrit = liste.map(l => l.categorie === 'ecriture' && l.statut === 'ok').lastIndexOf(true)
    const commitL = liste[iCommit]
    const commit =
      iEcrit > iCommit
        ? { texte: 'en attente', c: '#9A753D' }
        : commitL
          ? { texte: `fait · ${ilYa(maintenant - (commitL.fin ?? commitL.debut))}`, c: VERT }
          : { texte: 'aucune modification', c: GRIS_CLAIR }

    const etatMot = (p: Pas) => (p.etat === 'fait' ? 'fait' : p.etat === 'encours' ? 'en cours' : p.etat === 'echec' ? 'échec' : 'à venir')
    const altW = `${titreW === 'PROGRESSION' ? 'Progression' : 'Activité récente'} : ${pas.map(p => `${p.nom} (${etatMot(p)})`).join(', ') || 'rien'}`

    return (
      <Box flexDirection="column" gap={1} padding={1} minHeight="100%">
        {entete}
        {onglets}
        {carte(
          Svg ? (
            <Svg source={finir(workflowSvg({ titre: titreW, compteur, compteurC, avant, pas, apres, git, commit }))} alt={altW} />
          ) : (
            <Box flexDirection="column">
              {pas.map(p => (
                <Text key={`pas-${p.nom}`} color={p.etat === 'fait' ? 'inactive' : 'text'}>
                  {`${p.etat === 'fait' ? '✓' : p.etat === 'encours' ? '●' : p.etat === 'echec' ? '✗' : '○'} ${p.nom}  ${p.info}`}
                </Text>
              ))}
              <Text color="inactive">{`Git : ${git ? `${git.label} · ${git.quand}` : 'aucune action'} · Commit : ${commit.texte}`}</Text>
            </Box>
          ),
          'carte-workflow',
        )}
        {/* Temporaire : sert à caler la largeur des dessins sur celle du pane. */}
        <Text color="inactive">{`largeur : ${e.props.bodyColumns} colonnes → ${W} px`}</Text>
      </Box>
    )
  })
}
