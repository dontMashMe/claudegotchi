import { test, expect } from 'claude-code/testing'

test('only plan windows reach the pet', async ($, on) => {
  let payload = ''
  on('fs.write', ($, {text}) => {
    payload = text
    return {value: undefined}
  })
  on('session.measure', ($, e) => ({changed: e.changed}))
  await $.session.measure({
    context: {percentUsed: 66},
    changed: ['rateLimits'],
    rateLimits: [
      {kind:'five_hour',percentUsed:23.5,resetsAt:'2030-01-01T00:00:00Z'},
      {kind:'seven_day',percentUsed:0},
      {kind:'spend_limit',percentUsed:55}
    ]
  })
  expect(payload).toBe('{"five_hour":{"percent":23.5,"reset":1893456000},"seven_day":{"percent":0,"reset":null}}')
  payload = 'unchanged'
  await $.session.measure({context: {percentUsed: 67}, changed: ['context'], rateLimits: []})
  expect(payload).toBe('unchanged')
})
