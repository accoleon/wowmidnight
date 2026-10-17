import { expect, test } from 'claude-code/testing'

import { argvFor, asMarkdown, cellWidth } from './register'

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
  expect(argvFor('roadmap', 'verify 127')).toEqual(['tools/roadmap/roadmap', 'verify', '127', '--commit'])
  expect(argvFor('roadmap', 'verify 127 483 -- seen on live')).toEqual(['tools/roadmap/roadmap', 'verify', '127', '483', '-m', 'seen on live', '--commit'])
  expect(argvFor('roadmap', 'verify 127 --force --')).toEqual(['tools/roadmap/roadmap', 'verify', '127', '--force', '--commit'])
  expect(argvFor('wstatus', '')).toEqual(['tools/status/status'])
})

test('roadmap tables are capped to the terminal width', () => {
  expect(cellWidth(120)).toBe(58)
  expect(cellWidth(80)).toBe(30)
  expect(cellWidth(300)).toBe(120)
  expect(argvFor('roadmap', '', 120)).toEqual(['tools/roadmap/roadmap', 'list', '--width', '58', '--reverse'])
  expect(argvFor('roadmap', 'search lfg', 120)).toEqual(['tools/roadmap/roadmap', 'search', '--width', '58', 'lfg'])
  expect(argvFor('roadmap', '--width 60', 120)).toEqual(['tools/roadmap/roadmap', 'list', '--reverse', '--width', '60'])
  expect(argvFor('roadmap', '--full', 120)).toEqual(['tools/roadmap/roadmap', 'list', '--reverse', '--full'])
  expect(argvFor('roadmap', '234', 120)).toEqual(['tools/roadmap/roadmap', 'show', '234'])
})

test('tables stay raw markdown, other output is fenced', () => {
  expect(asMarkdown(['x'], '| a | b |\n|---|---|\n| 1 | 2 |')).not.toContain('```')
  expect(asMarkdown(['x'], 'plain  text')).toContain('```\nplain  text\n```')
})
