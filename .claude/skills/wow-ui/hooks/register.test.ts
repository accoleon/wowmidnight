import { expect, test } from 'claude-code/testing'

import { argvFor, asMarkdown, cellWidth, parseIds, suggestionsFor, wantFor } from './register'

test('argument folding mirrors the pi /roadmap command', () => {
  expect(argvFor('roadmap', '')).toEqual(['tools/roadmap/roadmap', 'list', '--reverse'])
  expect(argvFor('roadmap', '234')).toEqual(['tools/roadmap/roadmap', 'show', '234'])
  expect(argvFor('roadmap', '--status closed')).toEqual(['tools/roadmap/roadmap', 'list', '--reverse', '--status', 'closed'])
  expect(argvFor('roadmap', 'list --reverse')).toEqual(['tools/roadmap/roadmap', 'list', '--reverse'])
  expect(argvFor('roadmap', 'search lfg')).toEqual(['tools/roadmap/roadmap', 'search', 'lfg'])
  expect(argvFor('traps', 'evidence-raw-window-R')).toEqual(['tools/traps/traps', 'show', 'evidence-raw-window-R'])
  expect(argvFor('dispatch', '574')).toEqual(['tools/roadmap/roadmap', 'dispatch', 'launch', '574'])
  expect(argvFor('dispatch', '574 --force')).toEqual(['tools/roadmap/roadmap', 'dispatch', 'launch', '574', '--force'])
  expect(argvFor('dispatch', '')).toEqual(['tools/roadmap/roadmap', 'dispatch', 'status'])
  expect(argvFor('dispatch', 'status 574 --json')).toEqual(['tools/roadmap/roadmap', 'dispatch', 'status', '574', '--json'])
  expect(argvFor('roadmap', 'dispatch ready 574')).toEqual(['tools/roadmap/roadmap', 'dispatch', 'ready', '574'])
  expect(argvFor('roadmap', 'brief show 574')).toEqual(['tools/roadmap/roadmap', 'brief', 'show', '574'])
  expect(argvFor('roadmap', 'verify 127')).toEqual(['tools/roadmap/roadmap', 'verify', '127'])
  expect(argvFor('roadmap', 'verify 127 483 -- seen on live')).toEqual(['tools/roadmap/roadmap', 'verify', '127', '483', '-m', 'seen on live'])
  expect(argvFor('roadmap', 'verify 127 --force --')).toEqual(['tools/roadmap/roadmap', 'verify', '127', '--force'])
  expect(argvFor('wstatus', '')).toEqual(['tools/status/status'])
})

test('roadmap tables are capped to the terminal width', () => {
  expect(cellWidth(120)).toBe(54)
  expect(cellWidth(80)).toBe(30)
  expect(cellWidth(300)).toBe(120)
  expect(argvFor('roadmap', '', 120)).toEqual(['tools/roadmap/roadmap', 'list', '--width', '54', '--reverse'])
  expect(argvFor('roadmap', 'search lfg', 120)).toEqual(['tools/roadmap/roadmap', 'search', '--width', '54', 'lfg'])
  expect(argvFor('roadmap', '--width 60', 120)).toEqual(['tools/roadmap/roadmap', 'list', '--reverse', '--width', '60'])
  expect(argvFor('roadmap', '--full', 120)).toEqual(['tools/roadmap/roadmap', 'list', '--reverse', '--full'])
  expect(argvFor('roadmap', '234', 120)).toEqual(['tools/roadmap/roadmap', 'show', '234'])
})

test('tables stay raw markdown, other output is fenced', () => {
  expect(asMarkdown(['x'], '| a | b |\n|---|---|\n| 1 | 2 |')).not.toContain('```')
  expect(asMarkdown(['x'], 'plain  text')).toContain('```\nplain  text\n```')
})

test('typeahead: subcommands, then the item numbers each word takes (item 609)', () => {
  expect(wantFor('/roadmap ver')).toEqual({ kind: 'sub', command: 'roadmap' })
  expect(suggestionsFor({ kind: 'sub', command: 'roadmap' }, 'ver').map(s => s.text)).toEqual(['verify '])
  expect(suggestionsFor({ kind: 'sub', command: 'roadmap' }, 'verify')).toEqual([])
  expect(suggestionsFor({ kind: 'sub', command: 'traps' }, 's').map(s => s.label)).toEqual(['search', 'show'])
  expect(wantFor('/roadmap verify 6')).toEqual({ kind: 'item', status: 'delivered,verifying,auto-verify-failed', taken: [] })
  expect(wantFor('/roadmap verify ')).toEqual({ kind: 'item', status: 'delivered,verifying,auto-verify-failed', taken: [] })
  expect(wantFor('/roadmap verify 606 ')).toEqual({ kind: 'item', status: 'delivered,verifying,auto-verify-failed', taken: ['606'] })
  expect(wantFor('/roadmap show ')).toEqual({ kind: 'item', status: '', taken: [] })
  expect(wantFor('/roadmap search ')).toBeUndefined()
  expect(wantFor('/roadmap verify 606 48')).toEqual({ kind: 'item', status: 'delivered,verifying,auto-verify-failed', taken: ['606'] })
  expect(wantFor('/roadmap verify 606 -- seen 4')).toBeUndefined()
  expect(wantFor('/roadmap 60')).toEqual({ kind: 'item', status: '', taken: [] })
  expect(wantFor('/roadmap show 60')).toEqual({ kind: 'item', status: '', taken: [] })
  expect(wantFor('/dispatch 6')).toEqual({ kind: 'item', status: 'ready-for-dispatch', taken: [] })
  expect(wantFor('/roadmap search 60')).toBeUndefined()
  expect(wantFor('/wstatus x')).toBeUndefined()
  expect(wantFor('/roadmap')).toBeUndefined()
  expect(wantFor('fix /roadmap ver')).toBeUndefined()
})

test('typeahead item rows: prefix, newest first, minus the typed ones', () => {
  const items = parseIds('481\tdelivered\tP3\n606\tdelivered\tP3\n608\tdelivered\tP2\nnoise\n')
  expect(items.map(i => i.num)).toEqual(['481', '606', '608'])
  const want = { kind: 'item', status: 'delivered,verifying,auto-verify-failed', taken: ['606'] } as const
  expect(suggestionsFor(want, '6', items)).toEqual([{ text: '608 ', label: '608', description: 'delivered P2' }])
})
