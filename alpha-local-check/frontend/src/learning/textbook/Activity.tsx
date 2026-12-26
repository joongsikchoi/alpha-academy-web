import surplus from './04-surplus-funds.png'
import bills from './03-living-expenses.png'
import research from './02-research.png'
import recommendation from './01-recommendation.png'
import {useId, useState} from 'react'
import {BookOpen, Zap, Timer, Layers, TrendingDown, MessagesSquare, Wallet, RefreshCw, Search, ShieldAlert} from 'lucide-react'
import {checks} from './practice.json'
import {lossExample as loss, traps} from './static-data.json'
import './textbook.css'

const diagrams = import.meta.glob<string>('./*.svg', {eager:true, query:'?raw', import:'default'})

export function Diagram({file, caption, zoomable}:{file:string; caption:string; zoomable?:boolean}) {
  const [large,setLarge]=useState(false)
  // Only the bundled, reviewed diagrams are inlined so their text inherits Wanted Sans.
  // Timetables, financial breakdowns and multi-period data require close reading.
  if(zoomable && ['trading-hours.svg','cash-flow-movement.svg','depreciation.svg','cyclical-per.svg','margin-trends.svg','market-paths.svg','validation-timeline.svg'].includes(file)){
    const id=file.replace('.svg','')+'-title'
    const svg=diagrams['./'+file].replace('aria-labelledby="title"','aria-labelledby="'+id+'"').replace('id="title"','id="'+id+'"')
    return <span className="diagram">
      <span className="diagramScroll" tabIndex={large?0:undefined} data-large={large} dangerouslySetInnerHTML={{__html:svg}}/>
      {caption} <button type="button" aria-expanded={large} onClick={()=>setLarge(!large)}>{large?'원래 크기':'확대 보기'}</button>
    </span>
  }
  return <span className="diagram">
    <span dangerouslySetInnerHTML={{__html:diagrams['./'+file]}}/>
    {caption}
  </span>
}

const comparisons = {
  investors: [
    [recommendation,'스마트폰 종목 추천에 기대하는 투자자','투자자 A','“친구가 오른다고 해서 샀어요.”','다른 사람의 판단에 의존'],
    [research,'펜과 기업 자료를 살펴보는 투자자','투자자 B','“이 기업의 사업과 성장 가능성을 살펴보고 샀어요.”','자신의 판단 근거를 가지고 있음']
  ],
  funds: [
    [bills,'고지서와 달력을 보며 걱정하는 투자자','곧 필요한 돈','등록금·생활비','주가가 하락해도 필요한 시점에 돈을 꺼내야 해요.'],
    [surplus,'여유 자금을 저금통에 넣는 투자자','여유 자금','당장 사용할 계획이 없는 돈','가격이 하락해도 서둘러 매도하지 않을 여유가 있을 수 있어요.']
  ]
}
function Comparison({kind}:{kind:keyof typeof comparisons}) {
  return <div className="pairs illustrations">{comparisons[kind].map(([src,alt,title,quote,note])=>{
    return <figure key={src}>
      <img src={src} alt={alt} width="1448" height="1086"/>
      <figcaption><strong>{title}</strong>{kind==='funds' && <b>100만 원</b>}
        <div>{quote}</div><small>{note}</small>
      </figcaption>
    </figure>
  })}</div>
}

function Concepts(){
  return <div className="concepts">
    <section><strong><BookOpen/>투자</strong>기업의 가치나 정해 둔 규칙처럼 확인할 수 있는 근거를 바탕으로 일정 기간 결과를 기다리는 행동이에요.
      <small>예: 기업의 재무 상태와 장기적인 사업 전망을 분석한 뒤 투자하는 경우.</small></section>
    <section><strong><Zap/>투기</strong>충분한 판단 근거보다 단기 가격 변동 자체에 대한 기대에 의존하는 행동을 의미해요.
      <small>예: 사업 내용은 모르지만 곧 주가가 급등한다는 소문만 듣고 투자하는 경우.</small></section>
  </div>
}

function Outcomes(){
  return <div className="pairs outcomes">
    {['좋은 판단과 좋은 결과일 수 있음','판단과 가정을 다시 검토','우연한 성공일 수 있음','판단 근거부터 점검'].map((text,i)=>
      <div key={text}><b>근거 {i<2?'있는':'없는'} 판단 + {i%2?<span className="loss">손실 발생</span>:<span className="gain">이익 발생</span>}</b><br/>{text}</div>)}
  </div>
}

export function Check({data,embedded=false,children}:{children?:React.ReactNode;embedded?:boolean;data:typeof checks['check-1-1']}){
  const [choice,select]=useState<number>()
  const [checked,confirm]=useState(false)
  const name=useId()
  return <section className="exercise">
    {!embedded && <strong>직접 생각해 보기</strong>}
    {children}
    <fieldset><legend>{data.question}</legend>
      {data.choices.map((text,i)=><label key={text}>
        <input type="radio" name={name} checked={choice===i} onChange={()=>{select(i);confirm(false)}}/>{text}
      </label>)}
    </fieldset>
    <button className="secondary" type="button" disabled={choice===undefined} onClick={()=>confirm(true)}>답변 확인</button>
    <div aria-live="polite">{checked && <div className="feedback"><b>{embedded?(choice===data.answer?'맞았어요!':'다시 생각해 볼까요?'):choice===data.answer?'정답입니다.':'오답입니다.'} 정답은 {data.answer+1}번이에요.</b><br/>{data.reason}</div>}</div>
  </section>
}

const trapIcons=[Timer,Layers,TrendingDown,MessagesSquare,Wallet,RefreshCw,Search,ShieldAlert]
function TrapList(){
 return <div className="lcTable trapTable">
  <table aria-label="초보 투자자가 빠지기 쉬운 함정">
   <colgroup><col style={{width:'18%'}}/><col style={{width:'47%'}}/><col style={{width:'35%'}}/></colgroup>
   <thead><tr><th>유형</th><th>개념 및 주의사항</th><th>대표 사례</th></tr></thead>
   <tbody>{traps.map(({title,description,example},i)=>{
    const Icon=trapIcons[i]
    return <tr key={title}><th scope="row"><Icon size={19} aria-hidden/>{title}</th><td>{description}</td><td>{example}</td></tr>
   })}</tbody>
  </table>
 </div>
}

function LossExample(){
  return <div className="lossExample">
    {loss.initialManwon}만 원을 투자한 뒤 주가가 {loss.lossPercent}% 하락했어요.
    <div className="stack"><div style={{width:100-loss.lossPercent+'%'}}/></div>
    <div className="key"><span>남은 투자금 {loss.remainingManwon}만 원</span><span>손실 {loss.lostManwon}만 원</span></div>
    <div className="pairs">
      <div><b>다음 달 등록금이라면</b><br/>{loss.nearTerm}</div>
      <div><b>당장 쓸 계획이 없는 여유 자금이라면</b><br/>{loss.surplus}</div>
    </div>
  </div>
}

export function Activity({id}:{id:string}){
  switch(id){
    case 'investor-comparison':return <Comparison kind="investors"/>
    case 'funds-comparison':return <Comparison kind="funds"/>
    case 'investment-speculation':return <Concepts/>
    case 'decision-outcome':return <Outcomes/>
    case 'check-1-1':case 'check-1-2':case 'check-1-4':return <Check data={checks[id]}/>
    case 'trap-list':return <TrapList/>
    case 'loss-example':return <LossExample/>
    default:return null
  }
}
