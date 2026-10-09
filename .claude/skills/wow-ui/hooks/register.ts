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
  'next-id', 'stats', 'vocab', 'setup-git',
])
const TRAPS_COMMANDS = new Set(['list', 'search', 'show', 'vocab', 'check', 'render'])

/** `/roadmap` → `list`; `/roadmap 234` → `show 234`; `/roadmap --status closed` → `list --status closed`. */
export function foldArgs(args: string, known: Set<string>, bare: string, other: string): string[] {
  const argv = args.trim() ? args.trim().split(/\s+/) : [bare]
  if (argv[0].startsWith('-')) argv.unshift(bare)
  else if (!known.has(argv[0])) argv.unshift(other)
  return argv
}

export function argvFor(command: string, args: string): string[] {
  switch (command) {
    case 'roadmap':
      return ['tools/roadmap/roadmap', ...foldArgs(args, ROADMAP_COMMANDS, 'list', 'show')]
    case 'traps':
      return ['tools/traps/traps', ...foldArgs(args, TRAPS_COMMANDS, 'list', 'show')]
    default:
      return ['tools/status/status.sh', ...(args.trim() ? args.trim().split(/\s+/) : [])]
  }
}

async function runToNotice($: EngineInterface, argv: string[]): Promise<void> {
  const shown = `$ ${argv.join(' ')}`
  let text: string
  try {
    // The repo root, so the relative CLI paths hold wherever the session was started.
    const cwd = (await $.session.repo())?.root
    const res = await $.process.run(argv, { cwd, timeoutMs: 120_000 })
    const body = [res.stdout, res.stderr].map((s: string) => s.trim()).filter(Boolean).join('\n')
    const exit = res.exitCode !== 0 ? `\n[exit ${res.exitCode}]` : ''
    text = `${shown}\n\n${body || '(no output)'}${exit}`
  } catch (err) {
    text = `${shown}\n\nfailed: ${err instanceof Error ? err.message : String(err)}`
  }
  // `system`: a notice the model never reads (a `user` row, or the command's `text`, would be).
  await $.session.append({ message: { type: 'system', content: [{ type: 'text', text }] } })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'roadmap',
      description: 'Roadmap index (not sent to the model): list | search <re> | ids | show <key> | stats | <num>',
      argumentHint: '[list|search <re>|show <key>|<num>|--status …]',
    })
    await $.command.register({
      name: 'wstatus',
      description: 'Live status/drift snapshot, tools/status/status.sh (not sent to the model)',
      argumentHint: '[status.sh flags]',
    })
    await $.command.register({
      name: 'traps',
      description: 'Trap registry (not sent to the model): list | search <re> | show <id>',
      argumentHint: '[list|search <re>|show <id>]',
    })
    return next(e)
  })

  // Literal matchers, one per command, so the engine reads each as answering its own command.
  on('command.run', { command: 'roadmap' }, async ($, e) => {
    await runToNotice($, argvFor('roadmap', e.args))
    return {}
  })
  on('command.run', { command: 'wstatus' }, async ($, e) => {
    await runToNotice($, argvFor('wstatus', e.args))
    return {}
  })
  on('command.run', { command: 'traps' }, async ($, e) => {
    await runToNotice($, argvFor('traps', e.args))
    return {}
  })
}
