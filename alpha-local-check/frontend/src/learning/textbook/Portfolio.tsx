import { useState } from 'react'
import { Building2 } from 'lucide-react'
import { Tool, Metric, Bars, Options, num, pct, won } from './FinanceTools'
import { Plot, gold, purple } from './Plot'
import { drawdown, deviation } from './strategy'
import { basket, assetScenarios, riskPaths, reviewCases } from './macroData.json'

const money = (v: number) => num(v, Number.isInteger(v) ? 0 : 2) + '만 원'
const percent = (v: number) => pct(v, 2)
const colors = [purple, gold, '#709382', '#426DA8', '#B9A3D1']
function Split({ weights }: { weights: number[] }) {
  return (
    <div className="assetStrip">
      {weights.map((w, j) => (
        <span key={j} style={{ width: w + '%', background: colors[j] }} />
      ))}
    </div>
  )
}
function Allocation() {
  const [i, set] = useState(0),
    [values, update] = useState([60, 30])
  const scenario = assetScenarios[i]
  return (
    <Tool
      title="가상 자산 배분 시뮬레이션"
      controls={[
        ['주식', 60, 0, 100, 5, '%'],
        ['채권', 30, 0, 100 - values[0], 5, '%'],
      ]}
      linked={{ values, update: ([s, b]) => update([s, Math.min(b, 100 - s)]) }}
      intro={<Options labels={assetScenarios.map((s) => s.name)} index={i} onChange={set} />}
      onReset={() => set(0)}
    >
      {([s, b]) => {
        const weights = [s, b, 100 - s - b],
          parts = weights.map((w, j) => (w * scenario.returns[j]) / 100),
          r = parts.reduce((a, b) => a + b, 0)
        return (
          <>
            <div className="finGrid">
              <Metric label="전체 수익률" value={percent(r)} negative={r < 0} />
              <Metric label="최종 자산" value={num(1000 + r * 10, 1) + '만 원'} />
            </div>
            <Split weights={weights} />
            <table>
              <thead>
                <tr>
                  <th>자산</th>
                  <th>비중</th>
                  <th>수익률</th>
                  <th>기여도</th>
                </tr>
              </thead>
              <tbody>
                {['주식', '채권', '현금'].map((name, j) => (
                  <tr key={j}>
                    <td>
                      <i className="assetDot" style={{ background: colors[j] }} />
                      {name}
                    </td>
                    <td>{weights[j]}%</td>
                    <td>{scenario.returns[j]}%</td>
                    <td>{percent(parts[j])}p</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {scenario.description}
            <small>원금 1,000만 원의 가상 사례예요. 미래 성과나 투자 비중을 추천하지 않아요.</small>
          </>
        )
      }}
    </Tool>
  )
}

function Paths() {
  const path = riskPaths[1]
  let peak = 0,
    high = 0,
    low = 0
  path.forEach((v, j) => {
    if (v > path[peak]) peak = j
    if (v / path[peak] < path[low] / path[high]) {
      high = peak
      low = j
    }
  })
  return (
    <>
      <Plot
        labels={path.map((_, j) => j + '기')}
        unit="만 원"
        lines={riskPaths.map((a, j) => ['경로 ' + 'AB'[j], a, j === 0 ? purple : gold])}
        overlay={({ x, y }) => (
          <g stroke="#426DA8" fill="#426DA8" strokeWidth="2">
            <path
              d={'M' + x(high) + ' ' + y(path[high]) + 'H' + x(low) + 'V' + y(path[low])}
              strokeDasharray="4 3"
              fill="none"
            />
            {[high, low].map((k) => (
              <circle key={k} cx={x(k)} cy={y(path[k])} r="5" />
            ))}
          </g>
        )}
      />
      <b className="loss">B 최대 낙폭 {percent(drawdown(path))}</b> · {high}기 {money(path[high])} → {low}기{' '}
      {money(path[low])}
      <div className="lcTable macroTable">
        <table>
          <thead>
            <tr>
              <th>항목</th>
              <th>포트폴리오 A</th>
              <th>포트폴리오 B</th>
            </tr>
          </thead>
          <tbody>
            {['최초 자산', '최종 자산', '누적 수익률', '기간 수익률 표준편차', '최대 낙폭'].map(
              (label, i) => (
                <tr key={label}>
                  <th>{label}</th>
                  {riskPaths.map((a, j) => (
                    <td key={j}>
                      {
                        [
                          money(a[0]),
                          money(a.at(-1)!),
                          '+' + pct((a.at(-1)! / a[0] - 1) * 100, 0),
                          percent(deviation(a.slice(1).map((v, k) => v / a[k] - 1)) * 100),
                          percent(drawdown(a)),
                        ][i]
                      }
                    </td>
                  ))}
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
      <small>
        변동성은 기간 수익률의 모집단 표준편차로 연율화하지 않았어요. 과거 최대 낙폭이 미래 손실의 한도는
        아니에요.
      </small>
    </>
  )
}
function Rebalance() {
  const [values, update] = useState([50, 0.2]),
    [done, set] = useState(false)
  return (
    <Tool
      title="리밸런싱 전후 비교"
      controls={[
        ['주식 수익률', 50, -50, 100, 5, '%'],
        ['한쪽 매매 비용률', 0.2, 0, 1, 0.1, '%'],
      ]}
      linked={{
        values,
        update: (v) => {
          update(v)
          set(false)
        },
      }}
      intro={<p>주식 600만 원, 채권 400만 원에서 시작해요. 채권 수익률은 0%예요.</p>}
    >
      {([r, c]) => {
        const s = 600 + 6 * r,
          t = s + 400,
          move = s - 0.6 * t
        return (
          <>
            <Metric label="현재 총자산" value={money(t)} />
            <Split weights={[(100 * s) / t, 40000 / t]} />
            주식 {money(s)} ({percent((100 * s) / t)}) · 채권 400만 원 ({percent(40000 / t)})
            <button className="primary" onClick={() => set(true)}>
              리밸런싱 실행
            </button>
            {done && (
              <div className="finNeutral">
                <b>비용 차감 전 목표</b>
                <Split weights={[60, 40]} />
                주식 {money(0.6 * t)} (60%) · 채권 {money(0.4 * t)} (40%)
                <p>
                  {move === 0
                    ? '이동 없음'
                    : (move > 0 ? '주식 → 채권' : '채권 → 주식') + ' ' + money(Math.abs(move))}{' '}
                  · 예상 왕복 비용 {won(Math.abs(move) * 2 * c * 100)}
                </p>
              </div>
            )}
            <small>실제 거래는 발생하지 않아요. 비용을 차감하면 최종 금액과 비중이 달라질 수 있어요.</small>
          </>
        )
      }}
    </Tool>
  )
}

function Shock() {
  return (
    <Tool
      title="종목을 늘리면 모든 위험이 줄어들까요?"
      controls={[['보유 종목 수', 5, 1, 10, 1, '개']]}
      intro={<p>1,000만 원을 모든 종목에 같은 비중으로 투자해요.</p>}
    >
      {([n]) => (
        <>
          종목당 투자금은 약 {money(1000 / n)}이에요.
          <div className="finGrid">
            {['한 기업에 악재 발생', '시장 전체 하락'].map((label, i) => {
              const rate = i ? -40 : -40 / n
              return (
                <div className="finNeutral" key={label}>
                  <b>{label}</b>
                  <div className="shockGrid">
                    {Array.from({ length: n }, (_, j) => (
                      <span key={j} aria-label={'기업 ' + (j + 1)} className={i || !j ? 'loss' : ''}>
                        <Building2 aria-hidden size={24} />
                        {i || !j ? '−40%' : '0%'}
                      </span>
                    ))}
                  </div>
                  <Split weights={[100 + rate, -rate]} />
                  <div className="finLegend">
                    <span>손실 {money(-10 * rate)}</span>
                    <span>남은 투자금 {money(1000 + rate * 10)}</span>
                  </div>
                  <Metric
                    label="전체 자산 손실률"
                    value={pct(rate, Number.isInteger(rate) ? 0 : 2)}
                    negative
                  />
                </div>
              )
            })}
          </div>
          <small>
            한 기업만 40% 하락하면 나머지 종목은 그대로예요. 시장 전체가 40% 하락하면 종목을 늘려도 손실률은
            같아요. 가상의 단순화된 충격 모형으로 실제 분산 효과를 보장하지 않아요.
          </small>
        </>
      )}
    </Tool>
  )
}
function Basket() {
  const total = basket.reduce((sum, item) => sum + item.amount, 0)
  const share = (items: typeof basket) => (100 * items.reduce((sum, item) => sum + item.amount, 0)) / total
  return (
    <>
      <div className="lcTable macroTable">
        <table>
          <thead>
            <tr>
              <th>종목</th>
              <th>투자금</th>
              <th>비중</th>
            </tr>
          </thead>
          <tbody>
            {basket.map((item) => (
              <tr key={item.name}>
                <td>{item.name}</td>
                <td>{money(item.amount)}</td>
                <td>{share([item])}%</td>
              </tr>
            ))}
            <tr>
              <th>합계</th>
              <td>{money(total)}</td>
              <td>100%</td>
            </tr>
          </tbody>
        </table>
      </div>
      <Bars
        max={100}
        format={(v) => pct(v, 0)}
        items={[
          ['상위 두 종목', share(basket.slice(0, 2))],
          ['반도체 업종', share(basket.filter((b) => b.sector === '반도체')), 'gold'],
          ['경기 민감 업종', share(basket.filter((b) => b.cyclical)), 'lavender'],
        ]}
      />
    </>
  )
}
export const portfolio = {
  'diversification-shock': <Shock />,
  'correlation-risk': (
    <Tool
      title="상관계수와 포트폴리오 변동성"
      controls={[
        ['상관계수', 0, -1, 1, 0.1, ''],
        ['A 비중', 50, 0, 100, 5, '%'],
      ]}
    >
      {([rho, a]) => {
        const w = a / 100,
          risk = Math.sqrt(Math.max(0, 400 * (w * w + (1 - w) ** 2 + 2 * w * (1 - w) * rho)))
        const phases = Array.from({ length: 60 }, (_, j) => (j * Math.PI) / 30)
        return (
          <>
            <Metric label={'연간 변동성 · B 비중 ' + (100 - a) + '%'} value={pct(risk, 4)} />
            <Plot
              unit="상대 움직임 · 개념도"
              ticks={[-1, 0, 1]}
              labels={phases.map((_, j) => j + '기')}
              lines={[
                ['자산 A', phases.map(Math.sin)],
                [
                  '자산 B',
                  phases.map((t) => rho * Math.sin(t) + Math.sqrt(1 - rho * rho) * Math.cos(t)),
                  gold,
                ],
              ]}
            />
            {rho === 0
              ? '두 자산 사이에 선형 관계가 없어요.'
              : rho > 0
                ? '같은 방향으로 움직이는 경향이 있어요.'
                : '반대 방향으로 움직이는 경향이 있어요.'}
            <small>
              두 자산의 연간 변동성을 각각 20%로 둔 이론값이에요. 완전한 음의 상관이 지속되기는 어려워요.
              계산값이 0이어도 실제 무위험 투자를 뜻하지 않아요.
            </small>
          </>
        )
      }}
    </Tool>
  ),

  'basket-analysis': <Basket />,
  'asset-allocation': <Allocation />,
  'portfolio-risk-paths': (
    <div>
      <strong>같은 20% 수익, 서로 다른 투자 과정</strong>
      <Paths />
    </div>
  ),
  rebalance: <Rebalance />,
  'decision-review': (
    <div>
      <strong>좋은 결과가 반드시 좋은 판단을 뜻할까요?</strong>
      <div className="finGrid">
        {reviewCases.map((item, i) => (
          <div className="finNeutral" key={i}>
            <b>
              {'AB'[i]}투자자 · 투자 결과{' '}
              <span className={i ? 'loss' : 'gain'}>
                {i ? '' : '+'}
                {item.return}%
              </span>
            </b>
            <p>
              <b>당시 판단</b>
              <br />
              {item.decision}
            </p>
            <p>
              <b>새롭게 발생한 정보</b>
              <br />
              {item.event}
            </p>
            <p>
              <b>회고</b>
              <br />
              {item.review}
            </p>
          </div>
        ))}
      </div>
    </div>
  ),
  'practice-journal': (
    <div>
      <strong>투자 판단 기록 예시 · 가상 기업 알파전자</strong>
      <p>
        <b>01. 판단 이유</b>
        <br />
        매출과 영업이익이 함께 성장하고 있는 기업이기 때문에 관심을 갖게 됐어요.
      </p>
      <p>
        <b>02. 확인한 근거</b>
        <br />
        최근 사업보고서에서 매출 성장률, 영업이익률, 영업활동 현금흐름을 비교했어요.
      </p>
      <p>
        <b>03. 다시 확인할 조건</b>
        <br />
        다음 실적 발표에서 매출 성장세가 둔화되거나 수익성이 악화된다면 기존 판단을 다시 검토해요.
      </p>
    </div>
  ),
}
