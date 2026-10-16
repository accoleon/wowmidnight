import { expect, test } from 'claude-code/testing'

import { argvFor, asMarkdown } from './register'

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
  expect(argvFor('wstatus', '')).toEqual(['tools/status/status'])
})

test('tables stay raw markdown, other output is fenced', () => {
  expect(asMarkdown(['x'], '| a | b |\n|---|---|\n| 1 | 2 |')).not.toContain('```')
  expect(asMarkdown(['x'], 'plain  text')).toContain('```\nplain  text\n```')
})
