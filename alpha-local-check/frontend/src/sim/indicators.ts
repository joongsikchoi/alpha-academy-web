// 보조 지표 계산 (일봉 종가 기준). 값이 없는 앞부분은 null.
export type Num = number | null

/** 단순 이동평균: 최근 n일 종가 평균 */
export function sma(closes: readonly number[], n: number): Num[] {
  let sum = 0
  return closes.map((c, i) => {
    sum += c
    if (i >= n) sum -= closes[i - n]
    return i >= n - 1 ? sum / n : null
  })
}

/** 볼린저 밴드: n일 이동평균 ± k × 표준편차(모집단) */
export function bollinger(closes: readonly number[], n = 20, k = 2) {
  const mid = sma(closes, n)
  const upper: Num[] = [], lower: Num[] = []
  mid.forEach((m, i) => {
    if (m === null) { upper.push(null); lower.push(null); return }
    let v = 0
    for (let j = i - n + 1; j <= i; j++) v += (closes[j] - m) ** 2
    const sd = Math.sqrt(v / n)
    upper.push(m + k * sd); lower.push(m - k * sd)
  })
  return {mid, upper, lower}
}

/** RSI (와일더 평활): 일정 기간 상승폭과 하락폭의 상대 크기를 0~100으로 나타낸 값 */
export function rsi(closes: readonly number[], n = 14): Num[] {
  const out: Num[] = closes.map(() => null)
  if (closes.length <= n) return out
  let gain = 0, loss = 0
  for (let i = 1; i <= n; i++) {
    const d = closes[i] - closes[i - 1]
    if (d > 0) gain += d; else loss -= d
  }
  gain /= n; loss /= n
  const value = () => (loss === 0 ? (gain === 0 ? 50 : 100) : 100 - 100 / (1 + gain / loss))
  out[n] = value()
  for (let i = n + 1; i < closes.length; i++) {
    const d = closes[i] - closes[i - 1]
    gain = (gain * (n - 1) + Math.max(d, 0)) / n
    loss = (loss * (n - 1) + Math.max(-d, 0)) / n
    out[i] = value()
  }
  return out
}
