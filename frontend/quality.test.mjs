import test from 'node:test'
import assert from 'node:assert/strict'
import { ready } from './src/components/inspection/qualityDecision.ts'

test('retake and failed results never enter the submission queue', () => {
  for (const status of ['RETAKE_REQUIRED','ERROR','']) {
    assert.equal(ready({status, side:'front', image_id:'a'}, 'front'), false)
  }
})
test('batch decisions are side specific and preserve readable photos', () => {
  const checks = ['READY','RETAKE_REQUIRED','READY'].map((status,i) => ({status,side:['front','back','side'][i],image_id:String(i)}))
  assert.deepEqual(checks.filter(c => ready(c,c.side)).map(c => c.side), ['front','side'])
  assert.equal(ready(checks[0], 'back'), false)
})
