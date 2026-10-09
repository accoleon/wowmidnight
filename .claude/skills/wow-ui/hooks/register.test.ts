import { expect, test } from 'claude-code/testing'

import { argvFor, asMarkdown } from './register'

test('argument folding mirrors the pi /roadmap command', () => {
  expect(argvFor('roadmap', '')).toEqual(['tools/roadmap/roadmap', 'list'])
  expect(argvFor('roadmap', '234')).toEqual(['tools/roadmap/roadmap', 'show', '234'])
  expect(argvFor('roadmap', '--status closed')).toEqual(['tools/roadmap/roadmap', 'list', '--status', 'closed'])
  expect(argvFor('roadmap', 'search lfg')).toEqual(['tools/roadmap/roadmap', 'search', 'lfg'])
  expect(argvFor('traps', 'evidence-raw-window-R')).toEqual(['tools/traps/traps', 'show', 'evidence-raw-window-R'])
  expect(argvFor('wstatus', '')).toEqual(['tools/status/status.sh'])
})

test('tables stay raw markdown, other output is fenced', () => {
  expect(asMarkdown(['x'], '| a | b |\n|---|---|\n| 1 | 2 |')).not.toContain('```')
  expect(asMarkdown(['x'], 'plain  text')).toContain('```\nplain  text\n```')
})
