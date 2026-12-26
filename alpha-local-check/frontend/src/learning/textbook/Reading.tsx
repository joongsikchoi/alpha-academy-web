import './reading.css'
// These headings begin a new topic after the previous visual and its explanation.
export const topicStarts = new Set([
  '손실 회피와 처분 효과',
  '주가는 하루에 얼마나 움직일 수 있을까요?',
  '시장 지수란 무엇인가요?',
  '호가와 체결',
  '호가 단위란 무엇인가요?',
  '거래할 때 어떤 비용이 발생할까요?',
  '공시의 두 가지 주요 유형',
  '재무제표의 종류와 역할',
  '어디에서 확인할 수 있을까요?',
  '영업이익률 계산 예시',
  '잉여현금흐름(FCF)이란 무엇인가요?',
  '알파전자의 3개년 실적 비교',
  'PBR은 어떻게 계산할까요?',
  '배당수익률과 배당성향',
  '두 기업의 지표 비교하기',
  '전년 대비 성장률(YoY)',
  '알파전자의 성장률',
  '기업이 성장하는 두 가지 경로',
  '경쟁 우위의 다섯 가지 유형',
  '높은 PER과 PSR의 의미',
  '봉의 단위',
  '돌파란 무엇인가요?',
  '표준편차로 변동성 비교하기',
  'ATR은 어떤 지표일까요?',
  '사람마다 차트를 다르게 해석하는 이유',
  '투자 규칙의 세 가지 구성 요소',
  '포지션 크기에 따라 손실도 달라져요',
  '백테스트에서 확인해야 할 지표',
  '두 백테스트 결과 비교하기',
  '금리가 주식시장에 영향을 주는 세 가지 경로',
  '물가는 어떻게 측정할까요?',
  '물가가 오르면 모든 기업이 불리할까요?',
  '물가와 금리의 관계',
  '해외 주식 투자에도 환율이 영향을 줄까요?',
  '성장과 물가로 경제 상황을 구분하는 방법',
  '현재 경기 국면을 정확하게 알 수 있을까요?',
  '금리가 오를 때 이익이 늘어날 수 있는 기업',
  '경제 뉴스를 종합적으로 해석해 볼까요?',
  '개별 위험과 시장 위험',
  '비중을 정하는 방법',
])

// Mark only stand-alone definitions. Inline examples, tables and tool copy stay untouched.
export function prepareEquations(text: string) {
  return text
    .replace(
      /^(\*\*[^*\n]+ = [^*\n]+\*\*)(?: (\([^\n]*\))|\.)?/gm,
      (_, formula, note) => '**∷' + formula.slice(2, -2) + (note ? '∷' + note : '') + '**',
    )
    .replace(/\*\*(PBR = 주가 .*?)\*\* \(동일 기준\)\./, '**∷$1∷(동일 기준)**')
    .replace(/^(실질 수익률 = .*?)\. /m, '**∷$1** ')
}
function ratio(value: string) {
  const [numerator, denominator] = value.split(' ÷ ')
  if (!denominator) return value
  const [base, exponent] = denominator.split('^')
  return (
    <span className="ratio">
      <span>{numerator}</span>
      <span>
        {base}
        {exponent && <sup>{exponent}</sup>}
      </span>
    </span>
  )
}
function Expression({ value }: { value: string }) {
  if (value.includes(')^(')) {
    const [base, power] = value.split(')^')
    const [exponent, offset] = power.split(' − ')
    return (
      <span>
        ({ratio(base.slice(1))})<sup>{exponent}</sup> − {offset}
      </span>
    )
  }
  const [term, rest] = value.split(/ (?=× 100$|− 1$)/)
  return (
    <>
      {ratio(term)}
      {rest && <span>{rest}</span>}
    </>
  )
}
export function Equation({ source }: { source: string }) {
  const [formula, note] = source.split('∷')
  const [label, ...terms] = formula.split(' = ')
  return (
    <span className="equation" role="math" aria-label={[formula, note].filter(Boolean).join(' ')}>
      <span aria-hidden="true" className="mathLine">
        <b>{label}</b>
        {terms.map((term) => (
          <span className="term" key={term}>
            = <Expression value={term} />
          </span>
        ))}
      </span>
      {note && <small>{note}</small>}
    </span>
  )
}
