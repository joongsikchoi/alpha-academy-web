import {Bars,Metric,Tool,eok,multiple,num,pct,won} from './FinanceTools'
import examples from './financeExamples.json'
import models from './valuationExamples.json'

export function PBR(){
  const p=examples['pbr-calculator']
  return <div>
    <b>{p.title}</b>
    <Bars items={[['주당순자산(BPS)',p.bps,'lavender'],['주가',p.price]]} max={p.bps} format={won}/>
    <b>{num(p.price)} ÷ {num(p.bps)} = {p.pbr}배</b>
    <p>주가가 장부상 주당순자산보다 {p.discountPct}% 낮아요. {p.note}</p>
  </div>
}

export function Relation(){
  return <>
    <div className="finFormula"><b>PER 8배</b> × <b>ROE 15%</b> = <b>PBR 1.2배</b></div>
    <small>이익이 0이면 PER을 정의할 수 없어 이 관계를 적용하지 않아요.</small>
  </>
}

export function Intrinsic(){
  const {title,initialValue,marketPrice,initialMarginPct,revisedValue:r,barMax,note}=models['intrinsic-value']
  return <Tool title={title} intro={<small>최초 안전마진 {initialMarginPct}% · 시장가격 {won(marketPrice)} 고정</small>}
    controls={[['수정 추정 가치',r.default,r.min,r.max,r.step,'원']]}>
    {([value])=>{
      const diff=value-marketPrice
      return <>
        <Bars items={[['최초 추정 가치',initialValue,'lavender'],['시장가격',marketPrice],['수정 추정 가치',value,'gold']]} max={barMax} format={won}/>
        <div className="finGrid">
          <Metric label="수정 추정 가치 − 시장가격" value={won(diff)}/>
          <Metric label="수정된 안전마진" value={pct(diff/value*100)}/>
        </div>
        <p>{diff>0?'수정 추정 가치가 시장가격보다 높아요. 추정치가 더 낮아져도 가격과의 차이만큼은 여유가 있어요.':
          diff===0?'가치와 가격 사이의 여유가 사라졌어요. 추정치가 더 낮아지면 시장가격이 더 높아져요.':
          '시장가격이 수정된 추정 가치보다 높아졌어요. 최초 안전마진으로는 추정 오류를 감당하지 못했어요.'}</p>
        <small>{note}</small>
      </>
    }}
  </Tool>
}

export function Basis(){
  const b=examples['per-basis']
  return <>
    <p>시가총액이 {eok(b.marketCapEok)}인 같은 기업을 비교해 볼게요.</p>
    <div className="lcTable perBasis" tabIndex={0} role="region" aria-label={b.title}>
      <table><thead><tr>{b.headers.map(h=><th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{b.rows.map(([label,profit,ratio])=><tr key={label}>
          <th scope="row">{label}</th><td>{profit}억 원</td><td>{ratio}배</td>
        </tr>)}</tbody>
      </table>
    </div>
    <small>직전 연간 이익은 마지막으로 확정된 연간 순이익이고, TTM은 최근 공개된 4개 분기의 순이익을 합산한 값이에요. {b.note}</small>
  </>
}

const alpha=models['alpha-valuation']
const {price,shares,profitEok,equityEok,debtEok,dividendPerShareWon,fcfEok,dividendTotalEok}=alpha
const cap=(p:number)=>p*shares/100000000
const moving=[
  {label:'PER',formula:'시가총액 ÷ 순이익',value:(p:number)=>cap(p)/profitEok,format:multiple},
  {label:'PBR',formula:'시가총액 ÷ 자기자본',value:(p:number)=>cap(p)/equityEok,format:(v:number)=>multiple(v,2)},
  {label:'배당수익률',formula:'주당 배당금 ÷ 주가 × 100',value:(p:number)=>dividendPerShareWon/p*100,format:pct},
  {label:'FCF 수익률',formula:'FCF ÷ 시가총액 × 100',value:(p:number)=>fcfEok/cap(p)*100,format:pct}
]
const fixed=[
  ['ROE',pct(profitEok/equityEok*100)],
  ['부채비율',pct(debtEok/equityEok*100)],
  ['배당성향',pct(dividendTotalEok/profitEok*100)]
]

export function Alpha(){
  return <Tool title={alpha.title} intro={<small>알파전자 · 발행 주식 수 {num(shares/10000)}만 주와 재무정보가 일정하다고 가정해요.</small>}
    controls={[['주가',price.default,price.min,price.max,price.step,'원']]}>
    {([p])=><>
      <Metric label="시가총액" value={eok(cap(p))}/>
      <b>주가에 따라 변하는 지표</b>
      <div className="finGrid movingMetrics">
        {moving.map(({label,value,formula,format})=>{
          const current=value(p),base=value(price.default)
          return <div key={label} className="wash" data-direction={current===base?'flat':current>base?'up':'down'}>
            <Metric label={label} value={format(current)}/>
            <b>{current===base?'— 변동 없음':current>base?'↑ 상승':'↓ 하락'}</b>
            <small>기준 주가 {won(price.default)} · {format(base)}<br/>{formula}</small>
          </div>
        })}
      </div>
      <b>주가만 변한다면 그대로인 지표</b>
      <div className="finGrid fixedMetrics">{fixed.map(([label,value])=>
        <div className="finNeutral" key={label}><Metric label={label} value={value}/>변화 없음</div>)}</div>
      <p>{p===price.default?'현재 기준 주가예요. 주가를 바꿔 두 지표 그룹을 비교해 보세요.':
        p>price.default?'기준보다 주가가 올라 PER과 PBR은 높아지고 배당수익률과 FCF 수익률은 낮아졌어요.':
        '기준보다 주가가 내려 PER과 PBR은 낮아지고 배당수익률과 FCF 수익률은 높아졌어요.'}</p>
      <small>배당성향은 총배당금 {eok(dividendTotalEok)} ÷ 순이익 {num(profitEok,2)}억 원 × 100으로 계산해요. 화살표는 기준 대비 변화 방향만 나타내며 투자 가치를 판단하지 않아요.</small>
    </>}
  </Tool>
}
