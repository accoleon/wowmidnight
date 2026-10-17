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
import type { EngineInterface, Register } from 'claude-code'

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
 * borders take ~62 cells, and `what`/`delivered` share the rest at about two wrapped lines each. Too
 * wide and Claude Code draws the table as stacked cards instead (item 584). */
export function cellWidth(columns: number): number {
  return Math.max(30, Math.min(120, columns - 62))
}

export function argvFor(command: string, args: string, columns?: number): string[] {
  switch (command) {
    case 'roadmap': {
      // the human reads `list` in a terminal: reversed, the top-ranked rows land next to the prompt (item 584)
      const argv = foldArgs(args, ROADMAP_COMMANDS, 'list', 'show')
      if (argv[0] === 'list' && !argv.includes('--reverse')) argv.splice(1, 0, '--reverse')
      // `/roadmap verify 127 483 -- seen on live` -> `verify 127 483 -m "seen on live" --commit` (item 606)
      if (argv[0] === 'verify') {
        const sep = argv.indexOf('--')
        if (sep >= 0) argv.splice(sep, argv.length - sep, ...(sep + 1 < argv.length ? ['-m', argv.slice(sep + 1).join(' ')] : []))
        if (!argv.includes('--commit')) argv.push('--commit')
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

  // Literal matchers, one per command, so the engine reads each as answering its own command.
  for (const command of ['roadmap', 'dispatch', 'wstatus', 'traps']) {
    on('command.run', { command }, async ($, e) => ({
      text: await run($, command, argvFor(command, e.args, e.presentation?.columns)),
    }))
    on('ui.render', { component: 'CommandOutput', props: { command } }, async ($, e, next) => {
      const text = shown.get(command)
      if (!text) return next(e)
      const { Markdown } = $.ui.resolve(e)
      return <Markdown text={text} />
    })
  }
}
