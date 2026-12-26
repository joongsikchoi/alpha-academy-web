// 실행: node --experimental-strip-types --test tests/indicators.test.ts
import {test} from 'node:test'
import assert from 'node:assert/strict'
import {sma, bollinger, rsi} from '../src/sim/indicators.ts'

const near = (a: number | null, b: number, eps = 1e-2) => assert.ok(a !== null && Math.abs(a - b) < eps, `${a} != ${b}`)

test('이동평균', () => {
  assert.deepEqual(sma([1, 2, 3, 4, 5], 3), [null, null, 2, 3, 4])
})

test('볼린저 밴드 (모집단 표준편차)', () => {
  // [2,4,4,4,5,5,7,9] 평균 5, 표준편차 2
  const b = bollinger([2, 4, 4, 4, 5, 5, 7, 9], 8, 2)
  near(b.mid[7], 5); near(b.upper[7], 9); near(b.lower[7], 1)
  assert.equal(b.mid[6], null)
})

test('RSI 와일더 (손 계산 값)', () => {
  // 변화 +1,-1,+1,-1 → 50, (0.75/0.25)=75, (0.375/0.625)=37.5
  const r = rsi([1, 2, 1, 2, 1], 2)
  assert.deepEqual(r.slice(0, 2), [null, null]); near(r[2], 50, 1e-9); near(r[3], 75, 1e-9); near(r[4], 37.5, 1e-9)
})

test('RSI 와일더 (교재 예제, 교재는 중간값 반올림이라 근사 비교)', () => {
  const c = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64]
  const r = rsi(c, 14)
  assert.equal(r[13], null)
  near(r[14], 70.53, .2); near(r[15], 66.32, .2); near(r[16], 66.55, .2); near(r[19], 57.92, .2)
})

test('RSI 한쪽 방향만 있을 때', () => {
  assert.equal(rsi([1, 2, 3, 4], 3)[3], 100)
  assert.equal(rsi([4, 4, 4, 4], 3)[3], 50)
})
