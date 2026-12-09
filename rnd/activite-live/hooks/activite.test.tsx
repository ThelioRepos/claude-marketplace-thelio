import { expect, test } from 'claude-code/testing'

import { appliquerPlan, brancheDe, classer, connecteursLibres, finir, gitEnClair, largeurDessin, libelleGit, nomConnecteur } from './register'

const PANE = {
  plugin: 'activite-live',
  component: 'Pane',
  requestId: 'activite-live',
  props: {
    title: 'Activité Claude',
    isFocused: false,
    bodyColumns: 100,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 80 },
    view: {},
  },
} as const

type Trouve = { props: Record<string, unknown>; text: string }
type Montage = {
  find: (q: { type?: string; text?: string | RegExp }) => Promise<Trouve | undefined>
  findAll: (q: { type?: string; text?: string | RegExp }) => Promise<Trouve[]>
}

/** Le texte visible : les Text, et le texte alternatif des dessins. */
const contient = async (ui: Montage, motif: RegExp): Promise<boolean> => {
  const textes = (await ui.findAll({ type: 'Text' })).map(x => x.text)
  const alts = (await ui.findAll({ type: 'Svg' })).map(x => String(x.props.alt))
  return [...textes, ...alts].some(t => motif.test(t))
}

const svgDont = async (ui: Montage, debutAlt: string) =>
  (await ui.findAll({ type: 'Svg' })).find(x => String(x.props.alt).startsWith(debutAlt))

// L'anneau : un Svg là où la surface le dessine, sinon un Progress, sinon du texte.
const anneau = async (ui: Montage, faites: number, total: number) => {
  // Dans le pane, l'anneau est dans l'en-tête.
  if (await contient(ui, new RegExp(`tâches ${faites}/${total}`))) return
  const svg = await svgDont(ui, 'Tâches')
  if (svg) {
    expect(svg.props.alt).toBe(`Tâches : ${faites} sur ${total}`)
    expect(String(svg.props.source)).toContain(`${faites}/${total}`)
    return
  }
  const p = await ui.find({ type: 'Progress' })
  if (p) {
    expect(p.props).toMatchObject({ value: faites, max: total })
    return
  }
  expect(await ui.find({ type: 'Text', text: `${faites}/${total}` })).toBeDefined()
}

test('classement : git, écriture, sous-agent, shell', async () => {
  expect(classer('Bash', { command: 'git -C repo fetch origin' })).toEqual({
    categorie: 'git',
    libelle: 'fetch origin',
  })
  // Toutes les commandes git enchaînées, pas seulement la première.
  expect(classer('Bash', { command: 'git add notes.md && git commit -m "demo"' }).libelle).toBe(
    'add notes.md · commit -m "demo"',
  )
  expect(classer('Bash', { command: 'cd x && git worktree add ../y feat' }).libelle).toBe('worktree add ../y feat')
  expect(classer('Bash', { command: 'gh pr create --fill' }).categorie).toBe('git')
  expect(libelleGit('glab mr list')).toBe('glab mr list')
  expect(classer('Bash', { command: 'ls -la', description: 'Lister' })).toEqual({ categorie: 'shell', libelle: 'Lister' })
  // PowerShell est un shell comme Bash, git compris.
  expect(classer('PowerShell', { command: 'echo fin', description: 'Fin' })).toEqual({ categorie: 'shell', libelle: 'Fin' })
  expect(classer('PowerShell', { command: 'git status' }).categorie).toBe('git')
  expect(classer('EnterWorktree', { name: 'x' }).categorie).toBe('git')
  expect(classer('Write', { file_path: 'C:\\a\\b\\livrables\\rapport.md' })).toEqual({
    categorie: 'ecriture',
    libelle: 'Write …/livrables/rapport.md',
  })
  expect(classer('Edit', { file_path: '/x.ts' }).categorie).toBe('ecriture')
  expect(classer('Read', { file_path: '/a/b.md' }).categorie).toBe('lecture')
  expect(classer('Agent', { subagent_type: 'Explore', description: 'cartographier dbt' })).toEqual({
    categorie: 'agent',
    libelle: 'Explore · cartographier dbt',
  })
  expect(classer('mcp__cerveau-hoortrade__lire', {})).toEqual({ categorie: 'mcp', libelle: 'cerveau-hoortrade · lire' })
  expect(classer('mcp__ccd_turn__update_plan', {}).categorie).toBe('plan')
  expect(classer('ToolSearch', {}).categorie).toBe('autre')
  // Noms lisibles des connecteurs et des actions git.
  expect(nomConnecteur('mcp__Claude_Browser__navigate')).toBe('Claude Browser')
  expect(nomConnecteur('mcp__69dccf15-291f-4274-aff6-1c9a343c7485__clickup_get_task')).toBe('Clickup')
  expect(gitEnClair('add notes.md · commit -m "x"')).toBe('Commit')
  expect(gitEnClair('checkout -b fix/x')).toBe('Branche créée')
})

test('le schéma groupe les outils de Claude, git, connecteurs et sous-agents ; le détail au clic', async ($, on) => {
  // Rien sous le mod : chaque hook ici tient lieu du moteur.
  on('clock.now', () => ({ value: 1_765_195_331_000 }))
  on('tool.call', () => ({ result: {} }))
  on('agent.spawn', () => ({ model: 'm', agentId: 'a1' }))

  await $.tool.call({ tool: 'Bash', command: 'git checkout -b demo' })
  await $.tool.call({ tool: 'Write', file_path: '/p/livrables/rapport.md', content: 'x' })
  await $.tool.call({ tool: 'Read', file_path: '/p/a.md' })
  await $.tool.call({ tool: 'mcp__cerveau-hoortrade__index' } as never)
  await $.tool.call({ tool: 'Agent', subagent_type: 'Explore', description: 'dbt', prompt: 'p', tool_use_id: 'agent-call' } as never)
  await $.agent.spawn({
    tool_use_id: 'agent-call',
    prompt: 'p',
    description: 'dbt',
    subagentType: 'Explore',
    parentModel: 'm',
    background: false,
    fork: false,
  } as never)
  await $.tool.call({ tool: 'Grep', pattern: 'selector', agentId: 'a1' })

  for (const surface of ['desktop', 'terminal'] as const) {
    const ui = await $.ui.mount({ ...PANE, surface })
    const alt = 'Outils utilisés : Outils Claude 2, git 1, cerveau-hoortrade 1, Explore 1'
    const schema = await svgDont(ui, 'Outils')
    if (schema) {
      expect(String(schema.props.alt)).toBe(alt)
      // Les logos sont dessinés dans le SVG.
      expect(String(schema.props.source)).toContain('<g transform=')
    } else {
      expect(await ui.find({ type: 'Text', text: alt })).toBeDefined()
    }
    // La branche lue dans les commandes git.
    expect(await contient(ui, /branche demo/)).toBe(true)
    // Pas de détail tant qu'on n'a pas cliqué ; au clic, le détail de la bulle.
    expect(await contient(ui, /détail/)).toBe(false)
    await ui.press({ key: 'bulle-outils' })
    expect(await contient(ui, /Outils Claude · détail/)).toBe(true)
    expect(await contient(ui, /Write/)).toBe(true)
    expect(await contient(ui, /Read 1|◉ Read/)).toBe(true)
    // Le sous-agent garde ses propres outils ; un second clic referme.
    await ui.press({ key: 'bulle-agent:Explore' })
    expect(await contient(ui, /Explore · détail.*Grep|⌕ Grep/)).toBe(true)
    await ui.press({ key: 'bulle-agent:Explore' })
    expect(await contient(ui, /détail/)).toBe(false)
    await ui.unmount()
  }
})

test('le workflow sans liste de tâches fait défiler les dernières actions, git et commit', async ($, on) => {
  on('clock.now', () => ({ value: 10_000 }))
  on('tool.call', () => ({ result: {} }))
  await $.tool.call({ tool: 'Write', file_path: '/p/notes.md', content: 'x' })
  await $.tool.call({ tool: 'Bash', command: 'git add notes.md && git commit -m "x"' })
  await $.tool.call({ tool: 'Edit', file_path: '/p/notes.md', old_string: 'a', new_string: 'b' } as never)

  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await ui.press({ key: 'vue-workflow' })
  const w = await svgDont(ui, 'Activité')
  expect(String(w?.props.alt)).toBe(
    'Activité récente : Écrit p/notes.md (fait), Git add notes.md · commit -m "x" (fait), Édite p/notes.md (fait)',
  )
  const source = String(w?.props.source)
  expect(source).toContain('>Commit</tspan>')
  expect(source).toContain('Commit')
  // Une modification après le commit : il est « en attente ».
  expect(source).toContain('en attente')
  await ui.press({ key: 'vue-schema' })
  await ui.unmount()
})

test("l'anneau avance après items puis advance, et le widget le garde", async ($, on) => {
  on('clock.now', () => ({ value: 1_000 }))
  on('tool.call', () => ({ result: {} }))

  await $.tool.call({
    tool: 'mcp__ccd_turn__update_plan',
    items: [
      { content: 'Lire', status: 'in_progress' },
      { content: 'Écrire', status: 'pending' },
      { content: 'Tester', status: 'pending' },
    ],
  })

  let ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await anneau(ui, 0, 3)
  expect(await contient(ui, /Étape 1 sur 3/)).toBe(true)
  expect(await contient(ui, /Lire/)).toBe(true)
  await ui.unmount()

  await $.tool.call({ tool: 'Read', file_path: '/x.md' })
  await $.tool.call({ tool: 'mcp__ccd_turn__update_plan', advance: true })

  ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await anneau(ui, 1, 3)
  expect(await contient(ui, /Étape 2 sur 3/)).toBe(true)
  expect(await contient(ui, /Écrire/)).toBe(true)
  // Dans le workflow : l'étape 1 faite avec son outil, la 2 en cours, la 3 ensuite.
  await ui.press({ key: 'vue-workflow' })
  const w = await svgDont(ui, 'Progression')
  expect(String(w?.props.alt)).toBe('Progression : Lire (fait), Écrire (en cours), Tester (à venir)')
  expect(String(w?.props.source)).toContain('✓ 1 outil')
  expect(String(w?.props.source)).toContain('ENSUITE')
  await ui.press({ key: 'vue-schema' })
  await ui.unmount()

  // Le widget ne garde que l'anneau, l'étape et l'état.
  ui = await $.ui.mount({ ...PANE, surface: 'desktop', props: { ...PANE.props, placement: 'widget' } })
  await anneau(ui, 1, 3)
  expect(await ui.find({ type: 'Text', text: 'Écrire' })).toBeDefined()
  expect(await ui.find({ type: 'Button' })).toBeUndefined()
  await ui.unmount()
})

test('done, start et wrap_up', () => {
  const trois = appliquerPlan([], 'mcp__ccd_turn__update_plan', {
    items: [
      { content: 'a', status: 'in_progress' },
      { content: 'b', status: 'pending' },
      { content: 'c', status: 'pending' },
    ],
  })
  const apres = appliquerPlan(trois, 'mcp__ccd_turn__update_plan', { done: [1], start: 3 })
  expect(apres.map(t => t.status)).toEqual(['completed', 'pending', 'in_progress'])
  const fin = appliquerPlan(apres, 'mcp__ccd_turn__wrap_up', { recap: 'x' })
  expect(fin.every(t => t.status === 'completed')).toBe(true)
  const todo = appliquerPlan([], 'TodoWrite', { todos: [{ content: 'x', status: 'completed', activeForm: 'X' }] })
  expect(todo).toEqual([{ content: 'x', status: 'completed' }])
})

test('un appel refusé ou en erreur est marqué, et rendu tel quel', async ($, on) => {
  on('clock.now', () => ({ value: 1_000 }))
  on('tool.call', (_, e) => (e.tool === 'Bash' ? { deny: 'non' } : { result: {}, text: 'x', isError: true, ref: 1 }))

  const refuse = await $.tool.call({ tool: 'Bash', command: 'git push' })
  expect(refuse).toEqual({ deny: 'non' })
  await $.tool.call({ tool: 'Read', file_path: '/x' })

  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  // Dans le schéma, l'échec est une pastille rouge sur la bulle.
  const schema = await svgDont(ui, 'Outils')
  expect(String(schema?.props.source)).toContain('#B42318')
  expect(await contient(ui, /2 échecs/)).toBe(true)
  await ui.press({ key: 'bulle-outils' })
  const detail = await svgDont(ui, 'Outils Claude · détail')
  expect(String(detail?.props.source)).toContain('1 ✗')
  await ui.press({ key: 'vue-workflow' })
  const w = await svgDont(ui, 'Activité')
  expect(String(w?.props.alt)).toContain('(échec)')
  expect(String(w?.props.source)).toContain('>échec</tspan>')
  await ui.press({ key: 'vue-schema' })
  await ui.unmount()
})

test("un agent lancé en fond reste « en fond » jusqu'à la fin de son tour", async ($, on) => {
  on('clock.now', () => ({ value: 1_000 }))
  on('tool.call', () => ({ result: {} }))
  on('agent.spawn', () => ({ model: 'm', agentId: 'b1' }))

  await $.tool.call({ tool: 'Agent', subagent_type: 'Explore', description: 'fond', prompt: 'p', run_in_background: true } as never)
  await $.agent.spawn({
    tool_use_id: 'x',
    prompt: 'p',
    description: 'fond',
    subagentType: 'Explore',
    parentModel: 'm',
    background: true,
    fork: false,
  } as never)

  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  expect(await ui.find({ type: 'Text', text: /en fond/ })).toBeDefined()
  // Le workflow nomme le sous-agent qui travaille.
  await ui.press({ key: 'vue-workflow' })
  const w = await svgDont(ui, 'Activité')
  expect(String(w?.props.source)).toContain('SOUS-AGENT · EXPLORE')
  await ui.unmount()
})

test("la branche n'est lue que dans un nom valide ; les connecteurs libres ont un nom lisible", () => {
  const l = (libelle: string, statut: 'ok' | 'erreur' = 'ok') =>
    ({ id: libelle, debut: 0, categorie: 'git', outil: 'Bash', libelle, statut }) as const
  expect(brancheDe([l('checkout -b demo'), l("checkout nope'")])).toBe('demo')
  expect(brancheDe([l('checkout -b demo'), l('checkout autre', 'erreur')])).toBe('demo')
  expect(brancheDe([l('checkout -- notes.md')])).toBeUndefined()
  const libres = connecteursLibres(
    [
      { name: 'claude.ai Gmail', state: 'connected' },
      { name: 'cerveau-hoortrade', state: 'connected' },
      { name: '1a022457-f4ce-473e-a262-037c0eb63f78', state: 'connected' },
      { name: 'ccd_session', state: 'connected' },
      { name: 'Slack', state: 'needs-auth' },
    ],
    ['cerveau-hoortrade'],
  )
  expect(libres).toEqual({ noms: ['Gmail'], autres: 1 })
})

test("une nouvelle liste de tâches ne compte pas les appels de l'ancienne", async ($, on) => {
  let t = 1_000
  on('clock.now', () => ({ value: (t += 1_000) }))
  on('tool.call', () => ({ result: {} }))
  const plan = (noms: string[]) =>
    $.tool.call({
      tool: 'mcp__ccd_turn__update_plan',
      items: noms.map((content, k) => ({ content, status: k === 0 ? 'in_progress' : 'pending' })),
    })
  await plan(['Ancienne', 'Suite'])
  for (let k = 0; k < 5; k++) await $.tool.call({ tool: 'Read', file_path: '/a' })
  await plan(['Nouvelle', 'Fin'])
  await $.tool.call({ tool: 'Write', file_path: '/b', content: 'x' })
  await $.tool.call({ tool: 'mcp__ccd_turn__update_plan', advance: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await ui.press({ key: 'vue-workflow' })
  const w = await svgDont(ui, 'Progression')
  expect(String(w?.props.source)).toContain('✓ 1 outil')
  expect(String(w?.props.source)).not.toContain('6 outils')
  await ui.press({ key: 'vue-schema' })
  await ui.unmount()
})

test('les dessins suivent le thème : sombres par défaut, clairs sous un thème clair', () => {
  const s = finir('<svg xmlns="http://www.w3.org/2000/svg"><rect fill="#FFFFFF" stroke="#DFE5DF"/><text fill="#FFFFFE">x</text></svg>')
  expect(s).toContain('<rect style="fill:var(--cFFFFFF);stroke:var(--cDFE5DF)"/>')
  expect(s).toContain('--cFFFFFF:#1F2321')
  expect(s).toContain('@media (prefers-color-scheme: light){svg{--cFFFFFF:#FFFFFF')
  // Hors palette : inchangé.
  expect(s).toContain('<text fill="#FFFFFE">x</text>')
})

test('les dessins prennent la largeur du pane ; en étroit, les infos passent sous les titres', async ($, on) => {
  expect(largeurDessin(36)).toBe(260)
  expect(largeurDessin(200)).toBe(760)
  on('clock.now', () => ({ value: 1_000 }))
  on('tool.call', () => ({ result: {} }))
  await $.tool.call({
    tool: 'mcp__ccd_turn__update_plan',
    items: [
      { content: 'Lire', status: 'in_progress' },
      { content: 'Écrire', status: 'pending' },
    ],
  })
  await $.tool.call({ tool: 'Read', file_path: '/x.md' })
  await $.tool.call({ tool: 'mcp__ccd_turn__update_plan', advance: true })
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop', props: { ...PANE.props, bodyColumns: 36 } })
  expect(String((await svgDont(ui, 'Outils'))?.props.source)).toContain('width="260"')
  await ui.press({ key: 'vue-workflow' })
  const w = String((await svgDont(ui, 'Progression'))?.props.source)
  expect(w).toContain('width="260"')
  // L'info de l'étape faite est sous son nom (x = 36), pas alignée à droite.
  expect(w).toMatch(/<text x="36"[^>]*>✓ 1 outil/)
  await ui.press({ key: 'vue-schema' })
  await ui.unmount()
})
