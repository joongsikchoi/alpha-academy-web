import {useState,type ReactNode} from 'react'
import {BellRing,Building2,CalendarDays,Check,Coins,ExternalLink,FileCheck,FileText,History,HelpCircle,Lightbulb,Minus,Newspaper,TrendingUp,ArrowDown} from 'lucide-react'
import {ExpandedMaterial} from '../exam/ImageViewer'
import {Check as PracticeCheck} from './Activity'
import {Ownership,OrderBook,Recovery,TradingCost} from './MarketCalculators'
import {Chapters,Dart,Classification} from './Disclosure'
import {checks,chapters} from './marketPractice.json'
import cafe from './2-1-cafe-ownership.png'
import negotiation from './2-5-price-negotiation.png'
import company from '../book-images/3-1-01.webp'
import './market.css'

function Illustration({src,caption}:{src:string;caption:string}){
  const [open,set]=useState(false)
  const wide=src===company
  return <figure className="marketFigure" style={{maxWidth:wide?760:560}}>
    {wide?<button className="bookFigure" type="button" aria-label={caption+' 확대 보기'} onClick={()=>set(true)}>
      <img src={src} width={wide?1500:1448} height={wide?630:1086} alt={caption}/>
    </button>:<img className="plainFigure" src={src} width={1448} height={1086} alt={caption}/>}
    <figcaption>{caption}</figcaption>
    {open&&<ExpandedMaterial image={src} label={caption} close={()=>set(false)}/>}
  </figure>
}

const dart='https://dart.fss.or.kr/main.do'
function Link({href,children}:{href:string;children:ReactNode}){
  return <a target="_blank" rel="noopener noreferrer" href={href}><ExternalLink size={20}/><span>{children}</span></a>
}

const blocks:Record<string,ReactNode>={
  'image-2-1':<Illustration src={cafe} caption="네 명이 가상 카페의 지분을 25%씩 보유하는 예시"/>,
  'image-2-5':<Illustration src={negotiation} caption="가상의 중고 물건 거래: 9,000원 매수 희망과 10,000원 매도 희망이 9,500원에 합의하는 예"/>,
  'image-3-1':<Illustration src={company} caption="가상 기업 알파전자 회사 소개"/>,
  ownership:<Ownership/>,
  'order-book':<OrderBook/>,
  'loss-recovery':<Recovery/>,
  'trading-cost':<TradingCost/>,
  'report-chapters':<Chapters/>,
  'dart-practice':<Dart/>,
  'news-classification':<Classification/>,
  'stock-benefits':<div className="pairs firstWash">
    <section><strong><TrendingUp/>시세 차익</strong>5만 원에 산 주식을 6만 원에 팔면 비용 전 1만 원의 이익이 발생해요.</section>
    <section className="ivory"><strong><Coins/>배당</strong>회사가 배당을 결정하면 보유 주식에 따라 배당을 받을 수 있어요.</section>
  </div>,
  'market-cap-comparison':<div className="pairs">
    {['A','B'].map((name,i)=><section key={name}>
      <strong><Building2 size={i?44:28}/>{name}기업</strong>
      <div className="balance">주가<b>{i?5:50}만 원</b></div>
      <div className="balance">발행 주식 수<b>{i?'1억':'100만'} 주</b></div>
      <div className="balance">시가총액<b>{i?'5조':'5,000억'} 원</b></div>
    </section>)}
  </div>,
  'return-bars':<section className="exercise">
    {['최초','50% 하락','이후 50% 상승'].map((label,i)=>{
      const size=[100,50,75][i]
      return <div key={label}>{label} · {size}만 원<div className="returnBar" style={{width:size+'%'}}/></div>
    })}
    <div className="balance">최종 손실<b>−25만 원</b></div>
  </section>,
  'disclosure-types':<div className="pairs firstWash">
    <section><strong><CalendarDays/>정기 공시</strong>정해진 기간마다 기업의 상황을 공개하는 공시예요.<small>사업보고서(1년)·반기보고서·분기보고서</small></section>
    <section><strong><BellRing/>수시 공시</strong>투자 판단에 중요한 사건이 발생했을 때 공개하는 공시예요.<small>합병·유상증자·대규모 계약</small></section>
  </div>,
  'disclosure-links':<div className="official">
    <Link href={dart}>DART 전자공시시스템<small>금융감독원 · 공시 원문 및 재무정보</small></Link>
    <Link href="https://kind.krx.co.kr/">KIND 기업공시채널<small>한국거래소 · 거래소 공시와 상장 정보</small></Link>
  </div>,
  'dart-external':<div className="official"><Link href={dart}>실제 DART에서 공시 찾아보기</Link></div>,
  'sec-external':<div className="official"><Link href="https://www.sec.gov/edgar/search/">미국 SEC 공시 검색 사이트</Link></div>,
  'report-reading-order':<div className="readingOrder">{['어떤 회사인가?','무엇을 팔아서 돈을 버는가?','재산과 이익은 얼마나 되는가?'].map((q,i)=>
    <div key={q}><b>{i+1}</b><div><strong>{chapters[i].title}</strong><br/>{q}</div>{i<2&&<ArrowDown size={18}/>}</div>)}</div>,
  'form13f-summary':<section className="wash"><strong><FileText/>Form 13F</strong>미국 증권거래위원회(SEC) 보유 현황 보고서
    <div className="results"><div>주요 보고 기준<b>1억 달러</b>보고 대상 증권 운용액 기준</div><div>일반적인 제출 기한<b>45일</b>분기 종료 이후</div></div>
  </section>,
  'form13f-limits':<div className="pairs firstWash">
    <section><strong><Check/>확인 가능한 정보</strong><ul><li>보고 대상 보유 종목</li><li>분기 말 보유 수량</li><li>분기 말 평가 금액</li><li>일부 보고 대상 옵션</li></ul></section>
    <section><strong><Minus/>확인하기 어려운 정보</strong><ul><li>현재 실시간 보유 종목</li><li>정확한 매수·매도 가격</li><li>공매도 포지션</li><li>전체 자산 중 현금 비중</li></ul></section>
  </div>,
  'disclosure-date-comparison':<div className="pairs">
    <section><strong><CalendarDays/>기준일 · 12월 31일</strong>보고서가 설명하는 시점 또는 기간의 마지막 날</section>
    <section><strong><FileCheck/>공시일 · 3월 20일</strong>해당 보고서가 실제로 공개된 날</section>
  </div>,
  'fictional-news':<section className="exercise"><strong><Newspaper/>가상 경제 뉴스</strong>
    <p><b>알파전자, 지난해 영업이익 1,000억 원… 신제품 성장 기대</b></p>
    알파전자는 지난해 영업이익 1,000억 원을 기록했다고 공시했다. 업계에서는 신제품 판매 확대에 힘입어 내년에도 실적이 성장할 것으로 전망하고 있다.
    <small>학습용으로 작성한 가상 기사입니다.</small></section>,
  'fact-inference-comparison':<div className="concepts">
    <section><strong><FileCheck/>사실</strong>자료를 통해 확인할 수 있는 내용이에요.<small>지난해 영업이익이 1,000억 원이었다.</small></section>
    <section className="ivory"><strong><Lightbulb/>추론</strong>확인된 사실을 바탕으로 해석하거나 예상한 내용이에요.<small>내년에도 영업이익이 증가할 것이다.</small></section>
  </div>,
  'hindsight-comparison':<div className="pairs">
    <section><strong><HelpCircle/>결과를 알기 전</strong>신제품이 잘 팔릴 수도 있지만 실패할 수도 있어.</section>
    <section><strong><History/>결과를 알고 난 후</strong>역시 신제품 때문에 주가가 오를 줄 알았어.</section>
  </div>
}

export function MarketActivity({id}:{id:string}){
  const check=checks[id as keyof typeof checks]
  return check?<PracticeCheck data={check} embedded/>:blocks[id]
}
