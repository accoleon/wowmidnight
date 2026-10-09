import { expect, mock, test } from 'claude-code/testing'

import { argvFor } from './register'

test('argument folding mirrors the pi /roadmap command', () => {
  expect(argvFor('roadmap', '')).toEqual(['tools/roadmap/roadmap', 'list'])
  expect(argvFor('roadmap', '234')).toEqual(['tools/roadmap/roadmap', 'show', '234'])
  expect(argvFor('roadmap', '--status closed')).toEqual(['tools/roadmap/roadmap', 'list', '--status', 'closed'])
  expect(argvFor('roadmap', 'search lfg')).toEqual(['tools/roadmap/roadmap', 'search', 'lfg'])
  expect(argvFor('traps', 'evidence-raw-window-R')).toEqual(['tools/traps/traps', 'show', 'evidence-raw-window-R'])
  expect(argvFor('wstatus', '')).toEqual(['tools/status/status.sh'])
})

test('/roadmap output is a system notice, never command text the model reads', async ($, on) => {
  const session = mock.session(on)
  const ran: unknown[] = []
  on('session.repo', () => ({ value: { root: '/repo', remote: null, internal: false } }))
  on('process.run', ($, e) => {
    ran.push(e)
    return { value: { exitCode: 0, stdout: '| 234 | open |', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })

  const out = await $.command.run({ command: 'roadmap', args: '234' })

  expect(out.text).toBeUndefined()
  expect(ran.length).toBe(1)
  const rows = session.appended()
  expect(rows.length).toBe(1)
  expect(rows[0].message.type).toBe('system')
  expect(JSON.stringify(rows[0].message.content)).toContain('tools/roadmap/roadmap show 234')
  expect(JSON.stringify(rows[0].message.content)).toContain('| 234 | open |')
})
