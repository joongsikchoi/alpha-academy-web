import { Tool, Bars, num, pct, won } from './FinanceTools'
import { Diagram } from './Activity'
import inflation from './10-2-inflation.png'
import shield from './11-1-diversification.png'
import { cycles, regimes } from './macroData.json'
import './macro.css'

function Picture({
  src,
  width,
  height,
  label,
}: {
  src: string
  width: number
  height: number
  label: string
}) {

  return (
    <figure className="marketFigure finFigure eduMoat">
      <img className="plainFigure" src={src} alt={label} width={width} height={height} />
      <figcaption>{label}</figcaption>
    </figure>
  )
}
const captions = {
  'bank-spread': '은행의 이자 이익 구조',
  concentration: '종목, 업종, 국면 쏠림의 세 유형',
  correlation: '양의 상관, 선형 상관 없음, 음의 상관',
  'data-lag': '경제 지표 발표 시차',
  'fx-exchange': '원화와 달러 교환 관계',
  'industry-demand': '경기에 따른 수요 민감도 비교',
  'industry-types': '경기 민감 업종과 방어 업종',
  'rate-transmission': '기준금리 전달 과정',
  'review-process': '투자 판단 기록과 회고 과정',
}
const billion = (v: number) => num(v, 2) + '억 원'

function Exchange() {
  return (
    <Tool
      title="환율이 변하면 두 기업은 어떤 영향을 받을까요?"
      controls={[['변화 이후 원/달러 환율', 1420, 1000, 1600, 10, '원']]}
      intro={<p>기존 환율은 1달러에 1,300원이에요.</p>}
    >
      {([r]) => {
        const delta = (r - 1300) / 100
        return (
          <>
            <b>{delta > 0 ? '원화 약세' : delta < 0 ? '원화 강세' : '환율 변화 없음'}</b>
            <div className="finGrid">
              {['매출', '비용'].map((label, i) => (
                <div key={label} className="finNeutral">
                  <b>{i ? '수입 기업 · 수입 원가' : '수출 기업 · 수출대금'} 100만 달러</b>
                  <p>
                    원화 환산 {label}
                    <br />
                    13억 원 → {num(r / 100, 1)}억 원
                  </p>
                  <b className={delta > 0 ? 'gain' : delta < 0 ? 'loss' : ''}>
                    {label}{' '}
                    {delta === 0
                      ? '변화 없음'
                      : num(Math.abs(delta), 1) + '억 원 ' + (delta > 0 ? '증가' : '감소')}
                  </b>
                </div>
              ))}
            </div>
            <small>
              빨강은 증가, 파랑은 감소를 뜻해요. 실제 이익과 주가는 수입 비용, 환헤지, 수요에 따라 달라져요.
            </small>
          </>
        )
      }}
    </Tool>
  )
}
function Cycle() {
  const y = (x: number) => 110 + 80 * Math.cos((Math.PI * x) / 240)
  return (
    <>
      <svg role="img" aria-label="시간에 따른 경기 활동 개념도" viewBox="0 0 480 245" width="100%">
        {cycles.map((p, j) => (
          <g key={p.name}>
            <rect
              x={120 * j}
              y="12"
              width="120"
              height="196"
              fill="var(--brand)"
              opacity={j % 2 ? 0.05 : 0.09}
            />
            <text x={120 * j + 60} y="232" textAnchor="middle" fill="currentColor">
              {p.name}
            </text>
          </g>
        ))}
        <polyline
          fill="none"
          stroke="var(--brand)"
          strokeWidth="3"
          points={Array.from({ length: 481 }, (_, j) => j + ',' + y(j)).join(' ')}
        />
      </svg>
      <small>시간에 따른 경기 활동을 그린 개념도예요. 실제 주기나 측정값과는 달라요.</small>
      <div className="lcTable macroTable">
        <table>
          <thead>
            <tr>
              <th>단계</th>
              <th>경제 활동</th>
              <th>기업 실적</th>
              <th>해석</th>
            </tr>
          </thead>
          <tbody>
            {cycles.map((c, i) => (
              <tr key={c.name}>
                <th>{c.name}</th>
                <td>
                  {c.description} ({c.activity})
                </td>
                <td>{c.earnings}</td>
                <td>
                  {
                    [
                      '회복에 대한 기대가 먼저 커질 수 있어요.',
                      '물가 상승이 부담이 될 수 있어요.',
                      '투자와 채용이 둔화될 수 있어요.',
                      '실업이 늘고 실적이 악화될 수 있어요.',
                    ][i]
                  }
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
export const macro = {
  ...Object.fromEntries(
    Object.entries(captions).map(([key, caption]) => [
      'svg-' + key,
      <Diagram file={key + '.svg'} caption={caption} />,
    ]),
  ),
  'image-inflation': (
    <Picture
      src={inflation}
      width={1536}
      height={1024}
      label="같은 상품 묶음의 가격이 10,000원에서 11,000원으로 오른 가상 사례예요."
    />
  ),
  'image-diversification': (
    <Picture
      src={shield}
      width={1448}
      height={1086}
      label="방패는 분산을 통한 위험 완화의 비유예요. 손실 방지를 보장하지 않아요."
    />
  ),

  'interest-burden': (
    <div className="macroExample">
      <p>
        두 기업의 영업이익은 각각 100억 원이에요. 이자율이 5%에서 6%로 오르면 이자 비용이 얼마나 늘어날까요?
      </p>
      <div className="lcTable macroTable">
        <table>
          <thead>
            <tr>
              <th>기업</th>
              <th>부채</th>
              <th>5% 이자</th>
              <th>6% 이자</th>
              <th>추가 부담</th>
            </tr>
          </thead>
          <tbody>
            {[100, 500].map((d, i) => (
              <tr key={d}>
                <th>{i ? 'B' : 'A'}</th>
                <td>{d}억</td>
                <td>{d * 0.05}억</td>
                <td>{d * 0.06}억</td>
                <td>+{d / 100}억</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {[6, 30].map((cost, i) => (
        <div key={cost}>
          <div className="finLegend">
            <b>
              {i ? 'B' : 'A'} · 이자 차감 후 이익 {100 - cost}억 원
            </b>
            <span>이자 비용 {cost}억 원</span>
          </div>
          <div className="assetStrip" style={{ background: '#D6AE70' }}>
            <span style={{ background: 'var(--brand)', width: 100 - cost + '%' }} />
          </div>
        </div>
      ))}
      <small>모든 부채에 변경된 이자율을 적용하고 세금과 기타 영업외손익은 제외했어요.</small>
    </div>
  ),
  'discount-comparison': (
    <Tool title="미래 100억 원의 현재 가치" controls={[['할인율', 5, 0, 15, 1, '%']]}>
      {([r]) => (
        <>
          <Bars
            max={100}
            format={billion}
            items={[2, 10].map((t) => [t + '년 뒤', 100 / (1 + r / 100) ** t])}
          />
          막대 전체가 미래의 100억 원이에요. 할인율이 높아질수록 먼 미래에 받는 돈의 현재 가치가 더 크게
          줄어요. 할인율에는 기준금리 외에 위험 등도 반영돼요.
        </>
      )}
    </Tool>
  ),

  'real-return': (
    <div>
      <p>100만 원을 투자해 7% 수익을 냈지만 물가도 4% 올랐어요.</p>
      <Bars
        items={[
          ['최초 투자금', 100, 'gold'],
          ['투자 후 금액', 107],
          ['실제 구매력', 107 / 1.04, 'lavender'],
        ]}
        max={107}
        format={(v) => num(v, Number.isInteger(v) ? 0 : 2) + '만 원'}
      />
      <b>실질 수익률은 1.07 ÷ 1.04 − 1 ≈ 2.88%예요.</b> 단순히 빼면 7% − 4% = 3%로 근삿값이 나와요.
    </div>
  ),
  'cost-pass-through': (
    <div className="macroExample">
      <p>원가가 20% 오르면 6,000원에서 7,200원이 돼요. 판매량과 기타 비용은 일정하다고 가정해요.</p>
      {[10000, 10000, 10600, 11200].map((v, i) => {
        const cost = i ? 7200 : 6000
        return (
          <div key={i}>
            <div className="finLegend">
              <b>{['원가 상승 전', '가격 전가 없음', '50% 전가', '100% 전가'][i]}</b>판매가 {won(v)}
            </div>
            <div
              className="assetStrip"
              style={{ width: (v / 11200) * 100 + '%', background: 'var(--brand)' }}
            >
              <span style={{ background: '#D6AE70', width: (cost / v) * 100 + '%' }} />
            </div>
            <div className="finLegend">
              <span>원가 {won(cost)}</span>
              <span>
                제품당 이익 {won(v - cost)} · {pct((100 * (v - cost)) / v, i < 2 ? 0 : 1)}
              </span>
            </div>
          </div>
        )
      })}
      <p>원가 상승분을 모두 반영해도 제품당 이익은 4,000원으로 같고 이익률은 40%에서 약 35.7%로 낮아져요.</p>
    </div>
  ),
  'fx-export-import': <Exchange />,
  'fx-hedge': (
    <div>
      <p>
        환율이 1,300원에서 1,420원으로 올랐어요. 수출대금 100만 달러에서 수입 원가 30만 달러를 뺀 순달러 수입
        70만 달러의 환율 효과를 비교해 봐요.
      </p>
      <Bars
        max={8400}
        items={[
          ['헤지 없음', 8400],
          ['50% 헤지', 4200],
          ['100% 헤지', 0],
        ]}
        format={(v) => (v ? '+' + num(v) + '만 원' : '0원')}
      />
      <small>
        기존 환율로 헤지하고 헤지 비용과 기타 비용을 제외했어요. 환헤지는 유리한 환율 변화의 효과와 불리한
        변화의 영향을 모두 줄여요.
      </small>
    </div>
  ),
  'fx-investment-return': (
    <div>
      <div className="lcTable macroTable">
        <table>
          <thead>
            <tr>
              <th>시점</th>
              <th>투자금</th>
              <th>환율</th>
              <th>원화 환산액</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th>시작</th>
              <td>1,000달러</td>
              <td>1,300원</td>
              <td>130만 원</td>
            </tr>
            <tr>
              <th>종료</th>
              <td>1,100달러</td>
              <td>1,420원</td>
              <td>156만 2천 원</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p>
        달러 수익률은 1,100 ÷ 1,000 − 1 = 10%, 원화 수익률은 156.2 ÷ 130 − 1 ≈ 20.15%예요. 배당과 거래 비용은
        제외했어요.
      </p>
    </div>
  ),
  'business-cycle': (
    <div className="macroCycle">
      <Cycle />
    </div>
  ),
  'growth-inflation-regimes': (
    <div className="lcTable macroTable">
      <table>
        <thead>
          <tr>
            <th>성장과 물가</th>
            <th>물가 상승세 둔화</th>
            <th>물가 상승세 가속</th>
          </tr>
        </thead>
        <tbody>
          {[
            [0, 1],
            [3, 2],
          ].map((row, i) => (
            <tr key={i}>
              <th>{i ? '성장 둔화' : '성장 개선'}</th>
              {row.map((j) => (
                <td key={j}>{regimes[j].description.split(': ')[1]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ),
}
