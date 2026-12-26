import {useLayoutEffect,useRef,useState,type ReactNode} from 'react'
import {ArrowDown,Building2,Factory,Landmark,Laptop,ReceiptText,Store} from 'lucide-react'
import {ImageViewer} from '../exam/ImageViewer'
import sizes from '../bookImageSizes.json'
import {Check} from './Activity'
import {checks} from './financePractice.json'
import {Bars,Metric} from './FinanceTools'
import {Statements,Balance,Credit,Annual} from './Statements'
import {PBR,Relation,Intrinsic,Basis,Alpha} from './Valuation'
import './finance.css'

const files=import.meta.glob<string>('../book-images/*.webp',{eager:true,query:'?url',import:'default'})
const figures:Record<string,[keyof typeof sizes,string,string]>={
  'image-balance-sheet':['4-2-01.webp','연결재무상태표 · 제5~3기','백만 원'],
  'image-income':['4-3-02.webp','연결포괄손익계산서','백만 원'],
  'image-profit-waterfall':['4-3-03.webp','20X5년 이익 계단','억 원'],
  'image-cash-flow':['4-4-04.webp','연결현금흐름표','백만 원'],
  'image-capex':['4-5-05.webp','5개년 CAPEX와 FCF','억 원 · 그래프는 반올림한 금액이에요.'],
  'image-value-trap':['5-6-01.webp','순이익과 PER·PBR 추이','순이익은 억 원, PER·PBR은 배'],
  'image-valuation':['5-7-02.webp','20X5년 가치 지표','억 원·원·배·% · 그림은 억 원 단위로 반올림해 상세 수치로 계산한 값과 차이가 날 수 있어요.']
}

export function FinanceFigure({figure,zoom=true,prefix='가상 기업 알파전자'}:{figure:typeof figures[string];zoom?:boolean;prefix?:string}){
  const [file,title,unit]=figure
  const [width,height]=sizes[file]
  const src=files['../book-images/'+file]
  const dialog=useRef<HTMLDialogElement>(null)
  const trigger=useRef<HTMLButtonElement>(null)
  const [open,set]=useState(false)
  useLayoutEffect(()=>{
    if(!open)return
    const el=dialog.current!
    el.showModal()
    return ()=>{el.close();trigger.current?.focus({preventScroll:true})}
  },[open])
  return <figure className="marketFigure finFigure">
    {zoom?<button type="button" className="bookFigure" ref={trigger} aria-label={title+' 확대 보기'} onClick={()=>set(true)}>
      <img src={src} width={width} height={height} alt={title}/>
    </button>:<img className="plainFigure" src={src} width={width} height={height} alt={title}/>}
    <figcaption>{prefix} · {title} · {unit}</figcaption>
    {open&&<dialog ref={dialog} className="expandedMaterial" aria-label={title+' 확대 보기'}
      onCancel={e=>{e.preventDefault();set(false)}} onClick={e=>{if(e.target===e.currentTarget)set(false)}}>
      <ImageViewer image={src} label={title} close={()=>set(false)}/>
    </dialog>}
  </figure>
}

const activities:Record<string,ReactNode>={
  'statement-explorer':<Statements/>,
  'balance-sheet-calculator':<Balance/>,
  'credit-sale':<Credit/>,
  'annual-financials':<Annual/>,
  'pbr-calculator':<PBR/>,
  'ratio-relation':<Relation/>,
  'intrinsic-value':<Intrinsic/>,
  'per-basis':<Basis/>,
  'alpha-valuation':<Alpha/>,
  'profit-steps':<div className="finSteps">{[
    ['매출액','제품·서비스 판매로 인식한 수익'],['매출총이익','매출액 − 매출원가'],
    ['영업이익','매출총이익 − 판매비와 관리비'],['당기순이익','영업외 손익 반영 후 법인세 차감']
  ].map(([title,note],i)=><div key={title}><b>{i+1}</b><div><strong>{title}</strong><br/>{note}</div>{i<3&&<ArrowDown size={18}/>}</div>)}</div>,
  'cash-flow-types':<div className="concepts">
    <section><strong><Store/>영업활동</strong>판매대금 수령·재료비 지급</section>
    <section className="ivory"><strong><Factory/>투자활동</strong>공장·설비 취득·자산 매각</section>
    <section><strong><Landmark/>재무활동</strong>차입·상환·배당</section>
  </div>,
  'capex-opex':<div className="pairs firstWash">
    <section><strong><Factory/>CAPEX · 자본적 지출</strong>공장·설비 등 장기 자산을 취득하는 지출이에요. 자산으로 기록한 후 사용 기간에 걸쳐 비용을 인식해요.</section>
    <section><strong><ReceiptText/>OPEX · 운영비</strong>인건비·재료비 등 일상적인 운영에 드는 비용이에요. 일반적으로 해당 기간의 비용으로 인식해요.</section>
  </div>,
  'per-comparison':<div className="pairs firstWash">{[3000,1000].map((eps,i)=><section key={eps}>
    <strong><Building2/>{i?'B':'A'}기업</strong>주가 30,000원<br/>EPS {i?'1,000':'3,000'}원
    <div className="balance">PER<b>{30000/eps}배</b></div>
  </section>)}</div>,
  'pbr-industries':<div className="pairs firstWash">
    <section><strong><Factory/>제조업·금융업</strong>설비나 금융자산 등 장부상 자산이 기업 가치 판단에 중요해요.</section>
    <section><strong><Laptop/>소프트웨어·브랜드 중심 기업</strong>기술이나 브랜드 가치가 장부에 충분히 반영되지 않아 PBR만으로 비교하기 어려워요.</section>
  </div>,
  'roe-comparison':<div className="pairs">{[150,50].map((profit,i)=><section key={profit}>
    <strong>{i?'B':'A'}기업</strong><Bars items={[['자기자본',1000],['순이익',profit,'lavender']]} max={1000}/>
    <Metric label="ROE" value={profit/10+'%'}/>
  </section>)}</div>,
  'dividend-price-comparison':<div className="pairs">{['주가 하락 전','주가 하락 후'].map((title,i)=><section key={title}>
    <strong>{title}</strong>주가 {i?'25,000':'50,000'}원<br/>주당 배당금 1,500원
    <div className="balance">배당수익률<b>{i?6:3}%</b></div>
  </section>)}</div>
}
export function FinanceActivity({id}:{id:string}){
  const check=checks[id as keyof typeof checks]
  if(check)return <Check data={check} embedded/>
  if(figures[id])return <FinanceFigure figure={figures[id]}/>
  return activities[id]
}

export const financeAnchors=new Set([...Object.keys(checks),...Object.keys(figures),...Object.keys(activities)])
