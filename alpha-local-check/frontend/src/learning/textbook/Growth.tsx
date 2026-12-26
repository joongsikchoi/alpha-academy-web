import type {ReactNode} from 'react'
import {Award,Cpu,Factory,Lock,Network} from 'lucide-react'
import {Tool,Metric,Bars,num,eok,pct} from './FinanceTools'
import {Plot,gold} from './Plot'
import {companies} from './chart-examples.json'
import examples from './growthExamples.json'

function Donut({share,label}:{share:number;label:string}){
  return <div className="eduDonut"><svg viewBox="0 0 100 100" aria-hidden>
    <circle cx="50" cy="50" r="42" stroke="#B9A3D1"/>
    <circle cx="50" cy="50" r="42" stroke="#67408B" pathLength="100" strokeDasharray={share+' 100'} transform="rotate(-90 50 50)"/>
    <text x="50" y="55" textAnchor="middle">{pct(share,Number.isInteger(share)?0:2)}</text>
  </svg>{label}</div>
}
function marketExplanation(growth:number,share:number,sales:number){
  if(!growth && share===10)return '시장 규모와 점유율이 그대로라 매출도 같아요.'
  if(share===10)return '점유율이 같으면 매출은 시장과 같은 비율로 변해요.'
  if(!growth)return '시장 규모가 같아도 점유율이 달라지면 매출이 달라져요.'
  if(growth*(share-10)>0)return growth>0?'시장 확대와 점유율 상승이 함께 매출을 늘렸어요.':'시장 축소와 점유율 하락이 함께 매출을 줄였어요.'
  if(sales===100)return '시장 규모와 점유율 변화가 서로 상쇄되어 매출이 같아요.'
  return sales>100?'두 변화 중 매출을 늘리는 효과가 더 커서 매출이 증가했어요.':'두 변화 중 매출을 줄이는 효과가 더 커서 매출이 감소했어요.'
}

function Market(){
  return <Tool title="시장 규모와 점유율 비교" controls={[[ '시장 성장률',20,-30,100,5,'%'],['새로운 시장점유율',10,5,50,1,'%']]}>
    {([growth,share])=>{
      const market=1000+10*growth, sales=market*share/100
      const amount=(v:number)=>num(v,Number.isInteger(v)?0:1)+'억 원'
      const delta=(sales>100?'+':'')+pct(sales-100,Number.isInteger(sales)?0:1)
      return <>
        <div className="finBars">{([['기존',1000,10],['변화 이후',market,share]] as const).map(([label,size,portion])=>
          <div key={label}><div>{label} 시장 {eok(size)}<b>점유율 {portion}% · {amount(size * portion/100)}</b></div>
            <div className="finTrack" style={{width:size/20+'%',height:24,background:'#B9A3D1'}}><div style={{width:portion+'%',background:'#67408B'}}/></div>
          </div>)}</div>
        <small>가상 시장 · 전체 길이는 시장 규모(최대 2,000억 원), 진한 보라색은 기업 매출이에요.</small>
        <div className="finGrid growthMetrics"><Metric label="변화 이후 시장 규모" value={eok(market)}/><Metric label="기업 매출" value={amount(sales)}/><Metric label="매출 성장률" value={delta} negative={sales<100}/></div>
        {marketExplanation(growth,share,sales)}
      </>
    }}
  </Tool>
}

function BreakEven(){
  return <Tool title="매출이 얼마나 늘어야 흑자로 전환할까요?" controls={[['매출액',500,100,2000,50]]}
    intro={<small>가상 기업의 매출총이익률은 40%, 판매비와 관리비는 300억 원으로 일정하다고 가정해요.</small>}>
    {([sales])=>{
      const gross=sales*.4, profit=gross-300
      const x=(v:number)=>60+v*.2, y=(v:number)=>225-v*.36
      return <>
        <svg viewBox="0 0 500 396" width="100%" style={{maxWidth:630,display:'block',margin:'auto',fill:'var(--text)',fontSize:19}} role="img" aria-label={'매출 750억 원에서 영업이익 0, 현재 영업이익 '+eok(profit)}>
          <text x="60" y="27">영업이익(억 원)</text>
          <rect x="60" y={y(500)} width="400" height="180" fill="var(--brand)" opacity=".09"/>
          <rect x="60" y={y(0)} width="400" height="108" fill={gold} opacity=".2"/>
          {[-300,0,250,500].map(v=><g key={v}><text x="53" y={y(v)+6} textAnchor="end">{v}</text><path d={'M60 '+y(v)+'H460'} stroke={v?'var(--rule)':'currentColor'}/></g>)}
          {[0,750,1500,2000].map(v=><text key={v} x={x(v)} y="356" textAnchor="middle">{num(v)}</text>)}
          <text x="460" y="386" textAnchor="end">매출액(억 원)</text>
          <text x="76" y="78">흑자</text><text x="403" y="310">적자</text>
          <path d="M60 333L460 45" fill="none" stroke="var(--brand)" strokeWidth="3"/>
          <path d="M210 225V333" stroke="currentColor" strokeDasharray="4 4"/>
          <text x="225" y="253">손익분기점</text>
          <circle cx="210" cy="225" r="10" fill={gold}/>
          <circle cx={x(sales)} cy={y(profit)} r="7" fill="var(--brand)" stroke="var(--paper)" strokeWidth="2"/>
        </svg>
        <small>금색은 손익분기점(300억 원 ÷ 40% = 750억 원), 보라색 점은 현재 매출 위치예요.</small>
        <div className="finGrid growthMetrics"><Metric label="매출총이익" value={eok(gross)}/><Metric label="영업이익" value={eok(profit)} negative={profit<0}/><Metric label="현재 상태" value={profit<0?'적자':profit?'흑자':'손익분기점'} negative={profit<0}/></div>
        {profit<0?'손익분기점까지 매출이 '+eok(750-sales)+' 더 필요해요.':profit?'매출총이익이 판관비를 넘어 흑자예요.':'매출총이익과 판관비가 같아 영업이익이 0원이에요.'}
      </>
    }}
  </Tool>
}

const advantage=examples['advantage-explorer']
const icons={award:Award,cpu:Cpu,factory:Factory,lock:Lock,network:Network}
const meanings=['쌓아 온 신뢰가 구매로 이어져요.','독자적인 생산 기술로 불량률을 낮춰요.','생산량이 늘수록 고정비가 분산돼요.','교체에 시간과 비용이 들어요.','사용자가 늘수록 거래가 쉬워져요.']
function Advantage(){
  return <><div className="lcTable statementList" role="region" tabIndex={0} aria-label="경쟁 우위 비교">
    <table><colgroup>{[25,40,35].map(w=><col key={w} style={{width:w+'%'}}/>)}</colgroup>
      <thead><tr>{advantage.headers.map(h=><th key={h}>{h}</th>)}</tr></thead>
      <tbody>{advantage.rows.map(([name,example,clue,icon],i)=>{
        const Icon=icons[icon as keyof typeof icons]
        return <tr key={name}><th scope="row"><Icon size={20} color="var(--brand)" aria-hidden/>{name}</th><td>{example}<br/>{meanings[i]}</td><td>{clue}{i===3?' · 계약 갱신 추세':''}</td></tr>
      })}</tbody></table>
  </div><p>{advantage.note}</p></>
}

const cash=examples['cash-runway'], shares=examples['share-dilution'], valuation=examples['valuation-expectations']
function Companies(){
  const years=companies.map(c=>c.year)
  return <>
    <div className="lcTable" tabIndex={0} role="region" aria-label="매출과 영업이익률">
      <table><thead><tr><th>기업 · 매출 / 영업이익률</th>{years.map(year=><th key={year}>{year}</th>)}</tr></thead>
        <tbody>{(['kappa','lambda'] as const).map(key=><tr key={key}><th>{key==='kappa'?'카파플랫폼':'람다커머스'}</th>
          {companies.map(c=><td key={c.year}>{eok(c[`${key}Sales`])} / {c[`${key}Margin`]}%</td>)}</tr>)}</tbody></table>
    </div>
    <Bars items={[['카파플랫폼 매출 CAGR',20],['람다커머스 매출 CAGR',30,'gold']]} max={30} format={v=>pct(v,0)}/>
    <Plot labels={years} unit="영업이익률(%)" ticks={[-5,0,5,10,15,20]} lines={[['카파플랫폼',companies.map(c=>c.kappaMargin)],['람다커머스',companies.map(c=>c.lambdaMargin),gold]]}/>
  </>
}

export const growth:Record<string,ReactNode>={
  'market-share':<Market/>,
  'advantage-explorer':<Advantage/>,
  'break-even':<BreakEven/>,
  'cash-runway':<>
    <Bars items={cash.balances.map((v,i)=>[i?i+'년 후':'현재',v])} max={cash.cashEok} format={v=>v?eok(v):'0원'}/>
    <p>예상 현금 소진 기간은 {eok(cash.cashEok)} ÷ 연 {eok(cash.annualNetBurnEok)} = <b>{cash.years}년</b>이에요. {cash.note}</p>
  </>,
  'share-dilution':<>
    <div className="finGrid"><Donut share={shares.beforePct} label="발행 전 · 10주 / 100주"/><Donut share={shares.afterPct} label="50주 발행 후 · 10주 / 150주"/></div>
    <p>기존 주주가 신주 발행에 참여하지 않아 보유 수량은 10주로 같아요. 지분율 감소가 동일 비율의 투자 손실을 뜻하지 않아요.</p>
  </>,
  'company-growth-comparison':<Companies/>,
  'valuation-expectations':<>
    <div className="lcTable"><table><thead><tr><th>항목</th><th>발표 전 예상</th><th>실적 발표 후</th></tr></thead>
      <tbody><tr><th>이익</th><td>{eok(valuation.expectedProfitEok)}</td><td>{eok(valuation.actualProfitEok)}</td></tr>
      <tr><th>PER</th><td>{valuation.expectedPER}배</td><td>{valuation.newPER}배</td></tr>
      <tr><th>시가총액</th><td>{eok(valuation.expectedCapEok)}</td><td>{eok(valuation.newCapEok)}</td></tr></tbody></table></div>
    <Bars items={[['발표 전 시가총액',valuation.expectedCapEok,'lavender'],['발표 후 시가총액',valuation.newCapEok]]} max={valuation.expectedCapEok}/>
    <p>전년 이익 {eok(valuation.priorYearProfitEok)}보다 {valuation.profitGrowthPct}% 성장했지만 예상 이익에 미치지 못했고 PER도 낮아져 시가총액 변화율은 {pct(valuation.capChangePct)}예요. {valuation.note}</p>
  </>
}
