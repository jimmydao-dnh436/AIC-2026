import test from 'node:test'
import assert from 'node:assert/strict'
import { validateResolution, reusableResolution } from './resolution.js'

test('empty entity lists are reusable and do not require another LLM call', () => {
  const plan = validateResolution({ visual_context: 'cảnh biển', historical_entities: [] })
  assert.equal(reusableResolution(true, plan, 'kis:biển', 'kis:biển'), plan)
  assert.equal(reusableResolution(true, plan, 'kis:biển', 'qa:biển'), undefined)
  assert.equal(reusableResolution(true, plan, 'kis:biển', 'kis:núi'), undefined)
  assert.equal(reusableResolution(false, plan, 'kis:biển', 'kis:biển'), undefined)
})

test('malformed imported entities cannot crash rendering or silently lose evidence', () => {
  for (const item of [null, {}, { designation: 'Hậu Giang', confidence: '0.9' },
    { designation: 'Hậu Giang', confidence: 0.2 },
    { designation: 'Hậu Giang', confidence: 0.9, source_entity: {} }]) {
    assert.throws(() => validateResolution({ visual_context: 'vườn trầu', historical_entities: [item] }))
  }
  assert.throws(() => validateResolution({ historical_entities: [] }))
  assert.throws(() => validateResolution({ visual_context: ' ', historical_entities: [] }))
})

test('valid plans survive JSON copy and import', () => {
  const plan = { visual_context: 'vườn trầu', historical_entities: [
    { designation: 'Hậu Giang', confidence: 0.9, source_entity: 'Cần Thơ', relation_type: 'merged-into' },
  ] }
  assert.deepEqual(validateResolution(JSON.parse(JSON.stringify(plan))), plan)
})
