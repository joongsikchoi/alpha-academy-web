import {macro} from "./Macro"
import {portfolio} from "./Portfolio"
import questions from "./macroChecks.json"
import {trends} from './Trends'
import {rules} from './Rules'
import trendChecks from './trendChecks.json'
import {Check} from './Activity'
import {FinanceFigure} from './FinanceActivity'
import {growth} from './Growth'
import {charts,CandleTable,Concept} from './Charts'
import checks from './chartPractice.json'
import sizes from '../bookImageSizes.json'
import './charts.css'

const figures:Record<string,[keyof typeof sizes,string,string]>={
  'image-trends':['8-1-01.webp','상승 추세·하락 추세·횡보','고점과 저점의 흐름'],
  'image-cross':['8-2-02.webp','골든크로스와 데드크로스','20일선과 60일선'],
  'image-breakout':['8-3-03.webp','지지와 저항, 돌파','가격과 거래량'],
  'image-chart-basics':['7-1-01.webp','차트의 기본 구성','가격과 거래량'],
  'image-timeframes':['7-1-02.webp','일봉·주봉·월봉','봉의 단위 비교'],
  'image-line-chart':['7-2-03.webp','선 차트','종가의 흐름'],
  'image-candle-structure':['7-3-04.webp','캔들 차트의 구조','시가·고가·저가·종가'],
  'image-ohlc-bar':['7-4-05.webp','바 차트','OHLC'],
  'image-volume-chart':['7-5-06.webp','거래량 차트','가격과 거래량'],
  'image-log-chart':['7-6-07.webp','일반 차트와 로그 차트','가격축 비교'],
  'image-return-comparison':['7-7-08.webp','수익률 비교','시작 가격 기준'],
  'image-moving-average':['7-8-09.webp','이동평균선','가격과 평균'],
  'image-indicators':['7-9-10.webp','보조지표','가격과 지표'],
  'image-per-band':['7-10-11.webp','알파전자 PER 밴드','배수별 가격 수준']
}
import moat from './6-3-economic-moat.png'
const activities={...macro,...portfolio,...growth,...charts,...trends,...rules,'candle-reading-example':<CandleTable/>,'ratio-vs-band':<Concept/>,
  'image-economic-moat':<figure className="marketFigure eduMoat"><img src={moat} width="1448" height="1086" alt="성을 둘러싼 해자가 경쟁사의 진입을 막는 모습"/><figcaption>경제적 해자와 경쟁 우위</figcaption></figure>}
export const chartAnchors=new Set([...Object.keys(activities),...Object.keys(figures)])
export function ChartActivity({id}:{id:string}){
  if(figures[id])return <FinanceFigure zoom={id!=='image-trends'} figure={figures[id]} prefix="교육용 가상 자료"/>
  const q=questions.find(item=>item.anchor===id)
  if(q)return <Check embedded data={{question:q.prompt,choices:q.choices,answer:q.correctIndex,reason:q.explanation}}/>
  const check=trendChecks[id.slice(6) as keyof typeof trendChecks]
  if(id.startsWith('check-')&&check)return <Check embedded data={{question:check.question,choices:check.choices,answer:check.correctIndex,reason:check.explanation}}/>
  if(id in checks)return <Check embedded data={checks[id as keyof typeof checks]}/>
  return <div data-activity={id}>{activities[id as keyof typeof activities]}</div>
}
