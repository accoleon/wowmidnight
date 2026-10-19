/**
 * wow-ui - the human's zero-token views over this repo's CLIs, the Claude Code port of
 * `.omp/extensions/roadmap.ts`.
 *
 * A slash command's `text` is a transcript row the model also reads, so each command here answers
 * with no `text` and posts the CLI's output as a `system` notice instead: the person sees it, the
 * model never does. The model reads the same data on demand through Bash (`tools/roadmap/roadmap
 * show <id>`), item by item, rather than carrying the whole index.
 *
 * Pure shell-outs: every rule lives in the CLI (the ONE implementation), this module owns only the
 * invocation and the argument folding.
 */
import type { EngineInterface, PromptAutocompleteSuggestion, Register } from 'claude-code'

// The roadmap CLI's subcommands; any other first word that is not a flag reads as `show <key>`.
const ROADMAP_COMMANDS = new Set([
  'list', 'search', 'ids', 'show', 'add', 'done', 'record', 'import', 'dump', 'check',
  'next-id', 'stats', 'vocab', 'setup-git', 'dispatch', 'brief', 'verify',
])
const TRAPS_COMMANDS = new Set(['list', 'search', 'show', 'vocab', 'check', 'render'])

/** `/roadmap` → `list`; `/roadmap 234` → `show 234`; `/roadmap --status closed` → `list --status closed`
 * (`argvFor` then adds `--reverse` to a roadmap `list`). */
export function foldArgs(args: string, known: Set<string>, bare: string, other: string): string[] {
  const argv = args.trim() ? args.trim().split(/\s+/) : [bare]
  if (argv[0].startsWith('-')) argv.unshift(bare)
  else if (!known.has(argv[0])) argv.unshift(other)
  return argv
}

/** The cell cap a roadmap table gets in a terminal `columns` wide: the five short columns and the
 * borders take ~66 cells (`ready-for-dispatch`, a `#555–558, #600` waits cell), and `what`/`delivered` share the rest at about two wrapped lines each. Too
 * wide and Claude Code draws the table as stacked cards instead (item 584). */
export function cellWidth(columns: number): number {
  return Math.max(30, Math.min(120, columns - 66))
}

export function argvFor(command: string, args: string, columns?: number): string[] {
  switch (command) {
    case 'roadmap': {
      // the human reads `list` in a terminal: reversed, the top-ranked rows land next to the prompt (item 584)
      const argv = foldArgs(args, ROADMAP_COMMANDS, 'list', 'show')
      if (argv[0] === 'list' && !argv.includes('--reverse')) argv.splice(1, 0, '--reverse')
      // `/roadmap verify 127 483 -- seen on live` -> `verify 127 483 -m "seen on live"` (item 606; no commit since item 721)
      if (argv[0] === 'verify') {
        const sep = argv.indexOf('--')
        if (sep >= 0) argv.splice(sep, argv.length - sep, ...(sep + 1 < argv.length ? ['-m', argv.slice(sep + 1).join(' ')] : []))
      }
      // a table fitted to the terminal, unless the person sized it themselves
      if ((argv[0] === 'list' || argv[0] === 'search') && columns
          && !argv.some(a => a === '--full' || a.startsWith('--width'))) {
        argv.splice(1, 0, '--width', String(cellWidth(columns)))
      }
      return ['tools/roadmap/roadmap', ...argv]
    }
    case 'dispatch': {
      // `/dispatch` → status; `/dispatch status …` passes through; `/dispatch N [--force]` → launch N
      const argv = args.trim() ? args.trim().split(/\s+/) : ['status']
      return ['tools/roadmap/roadmap', 'dispatch', ...(argv[0] === 'status' ? argv : ['launch', ...argv])]
    }
    case 'traps':
      return ['tools/traps/traps', ...foldArgs(args, TRAPS_COMMANDS, 'list', 'show')]
    default:
      return ['tools/status/status', ...(args.trim() ? args.trim().split(/\s+/) : [])]
  }
}


/** The last output per command, drawn by the CommandOutput hook; the model only reads the stub. */
const shown = new Map<string, string>()

/** The CLI's markdown tables draw natively; anything else goes in a fence to keep its columns. */
export function asMarkdown(argv: string[], body: string): string {
  const hasTable = /^\s*\|.*\|\s*$/m.test(body)
  return `\`$ ${argv.join(' ')}\`\n\n${hasTable ? body : '```\n' + body + '\n```'}`
}

async function run($: EngineInterface, command: string, argv: string[]): Promise<string> {
  let body: string
  try {
    // The project root, so the relative CLI paths hold wherever the shell has wandered: repo()
    // follows the cwd, and a `cd trinitycore` (its own git repo) once made it answer the clone.
    const cwd = await $.session.root()
    const res = await $.process.run(argv, { cwd, timeoutMs: 120_000 })
    const out = [res.stdout, res.stderr].map((s: string) => s.trim()).filter(Boolean).join('\n')
    body = `${out || '(no output)'}${res.exitCode !== 0 ? `\n[exit ${res.exitCode}]` : ''}`
  } catch (err) {
    body = `failed: ${err instanceof Error ? err.message : String(err)}`
  }
  shown.set(command, asMarkdown(argv, body))
  // What the model reads: one line. The row the person sees is drawn from `shown` below.
  return `/${command}: output shown to the user only`
}

/** What `/<command> <sub>` completes to, with the dim line beside each row (item 609). */
const SUBCOMMANDS: Record<string, Record<string, string>> = {
  roadmap: {
    list: 'ranked open items', search: '<re> across all regions', ids: 'num, lifecycle, priority',
    show: '<key>', stats: 'counts per region/lifecycle', verify: '<num>… [-- note]  delivered|verifying -> verified',
    dispatch: 'ready|status|launch|end|clear', brief: 'show|set|edit|log|check <num>',
    'next-id': 'the next free item number', check: 'validate the master', vocab: 'the field vocabulary',
  },
  traps: { list: 'every trap', search: '<re>', show: '<id>', vocab: 'the subsystem vocabulary' },
  dispatch: { status: '[num]  the dispatch queue' },
}

/** The item numbers a word offers, as `roadmap ids --status`; '' is the CLI's default (the open items). */
const ITEM_STATUS = { open: '', delivered: 'delivered,verifying', dispatchable: 'ready-for-dispatch' } as const

export type Want =
  | { kind: 'sub'; command: string }
  | { kind: 'item'; status: string; taken: string[] }

/** What the word at the cursor completes to, from the draft up to the cursor: a subcommand, an item
 * number of a lifecycle (`/roadmap verify 12` -> delivered, `/roadmap 6` or `show 6` -> open,
 * `/dispatch 6` -> ready-for-dispatch), or nothing. */
export function wantFor(before: string): Want | undefined {
  const m = /^\/(roadmap|traps|dispatch)\s+([\s\S]*)$/.exec(before)
  if (!m) return undefined
  const command = m[1] ?? ''
  const words = (m[2] ?? '').split(/\s+/)
  const prior = words.slice(0, -1)
  const word = words[words.length - 1] ?? ''
  const numeric = /^\d+$/.test(word)
  if (prior.length === 0) {
    if (!numeric) return { kind: 'sub', command }
    if (command === 'roadmap') return { kind: 'item', status: ITEM_STATUS.open, taken: [] }
    if (command === 'dispatch') return { kind: 'item', status: ITEM_STATUS.dispatchable, taken: [] }
    return undefined
  }
  // an empty word is a number not yet typed: taking `verify ` from the rows lists the items at once
  if (!/^\d*$/.test(word) || command !== 'roadmap') return undefined
  // after `--` the words are the verify note, not numbers
  if (prior[0] === 'verify' && !prior.includes('--')) {
    return { kind: 'item', status: ITEM_STATUS.delivered, taken: prior.slice(1) }
  }
  if (prior[0] === 'show' && prior.length === 1) return { kind: 'item', status: ITEM_STATUS.open, taken: [] }
  return undefined
}

export type Item = { num: string; lifecycle: string; priority: string }

/** `roadmap ids` lines: `<num>\t<lifecycle>\tP<n>`. */
export function parseIds(stdout: string): Item[] {
  return stdout.split('\n').map(l => l.split('\t')).filter(f => /^\d+$/.test(f[0] ?? ''))
    .map(([num, lifecycle, priority]) => ({ num: num ?? '', lifecycle: lifecycle ?? '', priority: priority ?? '' }))
}

const MAX_ROWS = 12

/** The rows for `token`: the subcommands it prefixes, or the item numbers it prefixes, newest first,
 * less the ones already typed. Taking a row writes it with a space, so the next word is asked at once. */
export function suggestionsFor(want: Want, token: string, items: Item[] = []): PromptAutocompleteSuggestion[] {
  if (want.kind === 'sub') {
    return Object.entries(SUBCOMMANDS[want.command] ?? {})
      .filter(([sub]) => sub.startsWith(token) && sub !== token)
      .map(([sub, description]) => ({ text: sub + ' ', label: sub, description }))
  }
  return items.filter(i => i.num.startsWith(token) && !want.taken.includes(i.num))
    .sort((a, b) => Number(b.num) - Number(a.num))
    .slice(0, MAX_ROWS)
    .map(i => ({ text: i.num + ' ', label: i.num, description: `${i.lifecycle} ${i.priority}` }))
}

/** The `ids` answer per lifecycle, shared by every keystroke inside the TTL: the hook fires per
 * keystroke, so one ~65 ms CLI call serves a whole burst of typing (the debounce), and a burst that
 * lands while it runs awaits the same promise. A roadmap or dispatch command run drops it, so a
 * `/roadmap verify` is not offered again. */
const ITEMS_TTL_MS = 15_000
const itemCache = new Map<string, { at: number; items: Promise<Item[]> }>()

function itemsFor($: EngineInterface, status: string): Promise<Item[]> {
  const hit = itemCache.get(status)
  if (hit && Date.now() - hit.at < ITEMS_TTL_MS) return hit.items
  const items = (async () => {
    try {
      const cwd = await $.session.root()
      const res = await $.process.run(
        ['tools/roadmap/roadmap', 'ids', ...(status ? ['--status', status] : [])], { cwd, timeoutMs: 5_000 })
      return res.exitCode === 0 ? parseIds(res.stdout) : []
    } catch {
      return []
    }
  })()
  itemCache.set(status, { at: Date.now(), items })
  return items
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'roadmap',
      description: 'Roadmap index (not sent to the model): list | search <re> | ids | show <key> | stats | verify <num>… [-- note] | <num>',
      argumentHint: '[list|search <re>|show <key>|verify <num>…|<num>|--status …]',
    })
    await $.command.register({
      name: 'dispatch',
      description: 'Launch a readied roadmap item detached (not sent to the model): <N> [--force] | status',
      argumentHint: '[<num> [--force]|status [N]]',
    })
    await $.command.register({
      name: 'wstatus',
      description: 'Live status/drift snapshot, tools/status/status (not sent to the model)',
      argumentHint: '[status flags]',
    })
    await $.command.register({
      name: 'traps',
      description: 'Trap registry (not sent to the model): list | search <re> | show <id>',
      argumentHint: '[list|search <re>|show <id>]',
    })
    return next(e)
  })

  // `/roadmap ver` -> verify, `/roadmap verify 6` -> the delivered items 6…, under the engine's own rows
  on('prompt.autocomplete', async ($, e, next) => {
    const want = wantFor(e.text.slice(0, e.cursor))
    if (!want) return next(e)
    const items = want.kind === 'item' ? await itemsFor($, want.status) : []
    const mine = suggestionsFor(want, e.token, items)
    const { suggestions } = await next(e)
    return { suggestions: [...suggestions, ...mine] }
  })

  // Literal matchers, one per command, so the engine reads each as answering its own command.
  for (const command of ['roadmap', 'dispatch', 'wstatus', 'traps']) {
    on('command.run', { command }, async ($, e) => {
      itemCache.clear()
      return { text: await run($, command, argvFor(command, e.args, e.presentation?.columns)) }
    })
    on('ui.render', { component: 'CommandOutput', props: { command } }, async ($, e, next) => {
      const text = shown.get(command)
      if (!text) return next(e)
      const { Markdown } = $.ui.resolve(e)
      return <Markdown text={text} />
    })
  }
}
