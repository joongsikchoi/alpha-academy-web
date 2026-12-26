import {useState,type ReactNode} from 'react'
import {SlidersHorizontal,Filter,CalendarClock,Users,Receipt} from 'lucide-react'
import {factors} from './trendData.json'
import {Options,Tool,Metric,pct,won,num} from './FinanceTools'
import {Plot,purple,gold} from './Plot'
import {mean} from './strategy'
import {Backtest} from './Backtest'
import examples from './strategyExamples.json'
import './rules.css'

const man=(v:number)=>num(v,Number.isInteger(v)?0:1)+'만 원'
const principal=1000
function Allocation({amount,loss=0}:{amount:number;loss?:number}){
  const rest=principal-amount
  const parts=[
    {label:loss?'매도 후 회수 현금':'매수 금액',value:amount-loss,color:purple},
    {label:'나머지 자금',value:rest,color:'var(--rule)'},
    {label:'손실',value:loss,color:'#426DA8'}
  ].slice(0,loss?3:2)
  return <div className="positionAllocation">
    <b>{loss?'손절 이후':'최초 자금 구성'}</b>
    <div aria-hidden="true">{parts.map(p=><span key={p.label} style={{width:p.value/principal*100+'%',background:p.color}}/>)}</div>
    <div>{parts.map(p=><span key={p.label}><i style={{background:p.color}}/>{p.label} {man(p.value)}</span>)}</div>
  </div>
}

function Position(){
  return <Tool title="한 종목의 손실은 내 계좌에 얼마나 영향을 줄까요?" intro="전체 투자 자금 1,000만 원"
    controls={[['투자 비중',20,5,100,5,'%'],['손절률',10,2,20,1,'%']]}>
    {([weight,stop])=>{
      const amount=principal*weight/100, loss=amount*stop/100, rate=weight*stop/100
      const account=pct(-rate,Number.isInteger(rate)?0:2)
      return <>
        <Allocation amount={amount}/><Allocation amount={amount} loss={loss}/>
        <div className="finGrid">
          <Metric label="종목 손실률" value={pct(-stop,0)} negative/>
          <Metric label="전체 계좌 손실률" value={account} negative/>
          <Metric label="손실 금액" value={man(loss)} negative/>
          <Metric label="남은 전체 자금" value={man(principal-loss)}/>
        </div>
        전체 자금의 {weight}%를 투자한 종목이 {stop}% 하락하면 전체 계좌 수익률은 {account}예요.
        <small>설정한 손절 가격에 정확히 체결되고 다른 자산의 가격은 일정하다고 가정해요. 거래 비용은 제외했어요.</small>
      </>
    }}
  </Tool>
}

function Gap(){
  const {entry,stop,normalFill,gapFill,normalReturnPct,gapReturnPct}=examples['stop-gap']
  return <>
    <div className="gapComparison">{[normalFill,gapFill].map((fill,i)=><div key={fill}>
      <b>{i?'하락 갭':'정상 체결'}</b>
      <Plot unit="가격(원)" labels={['매수','체결']} ticks={[8000,8500,9000,9500,10000]}
        lines={[['매수가와 체결가',i?[entry,null]:[entry,fill]]]}
        overlay={({x,y,left,right})=><>
          <line x1={left} x2={right} y1={y(stop)} y2={y(stop)} stroke={gold} strokeDasharray="6 4" strokeWidth="2"/>
          <circle cx={x(1)} cy={y(fill)} r="6" fill="#426DA8"/>
        </>}/>
    </div>)}</div>
    <small>금색 점선은 손절 기준 {won(stop)}, 파란 점은 실제 체결가예요. 하락 갭이 생기면 기준 가격에서 거래할 기회가 없을 수 있어요.</small>
    <div className="lcTable"><table><thead><tr><th>구분</th><th>정상 체결</th><th>하락 갭</th></tr></thead>
      <tbody><tr><th>매수가</th><td>{won(entry)}</td><td>{won(entry)}</td></tr>
        <tr><th>실제 체결가</th><td>{won(normalFill)}</td><td>{won(gapFill)}</td></tr>
        <tr><th>손실률 (비용 제외)</th><td>{normalReturnPct}%</td><td>{gapReturnPct}%</td></tr>
      </tbody></table></div>
  </>
}

function Bias(){
  const {columns,rows}=examples['bias-explorer']
  const icons=[SlidersHorizontal,Filter,CalendarClock,Users,Receipt]
  return <div className="lcTable statementList" role="region" tabIndex={0} aria-label="백테스트 검증 방법">
    <table><colgroup><col style={{width:'24%'}}/><col style={{width:'38%'}}/><col style={{width:'38%'}}/></colgroup>
      <thead><tr>{columns.map(c=><th key={c}>{c}</th>)}</tr></thead>
      <tbody>{rows.map(([issue,description,method],i)=>{
        const Icon=icons[i]
        return <tr key={issue}><th scope="row"><Icon color={purple} size={20} aria-hidden/>{issue}</th><td>{description}</td><td>{method}</td></tr>
      })}</tbody>
    </table>
  </div>
}

function Factors(){
  const [factor,set]=useState(0),[scene,select]=useState(0)
  const rows=[...factors].sort((a,b)=>factor?b.momentum-a.momentum:a.pbr-b.pbr)
  const averages=[0,3].map(start=>mean(rows.slice(start,start+3).map(r=>r.returns[scene])))
  const spread=averages[0]-averages[1]
  return <Tool title="팩터의 성과는 항상 일정할까요?" controls={[]} onReset={()=>{set(0);select(0)}} intro={<>
    <p><b>① 종목을 나누는 기준</b></p>
    <Options labels={['가치','모멘텀']} index={factor} onChange={set}/>
    {factor?'직전 수익률이 높은':'PBR이 낮은'} 순서로 정렬해요.
    <div className="lcTable" tabIndex={0} role="region" aria-label="팩터별 기업 순위"><table className="factorRows">
      <thead><tr><th>순위</th><th>기업</th><th>{factor?'직전 수익률':'PBR'}</th><th>그룹</th></tr></thead>
      <tbody>{rows.map((r,i)=><tr key={r.name}><td>{i+1}</td><td>{r.name}</td><td>{factor?r.momentum+'%':r.pbr+'배'}</td><td><i style={{background:i<3?purple:gold}}/>{i<3?'상위':'하위'}</td></tr>)}</tbody>
    </table></div>
    <b>② 이후 시장 성과 시나리오</b>
    <Options labels={['시나리오 A','시나리오 B']} index={scene} onChange={select}/>
  </>}>
    {()=><>
      <small>이후 수익률 · 보라색은 상위 그룹, 금색은 하위 그룹이에요.</small>
      <div className="factorReturns">
        <div><span>0%</span></div>
        {rows.map((r,i)=>{
          const v=r.returns[scene]
          return <div key={r.name}><b>{r.name}</b><div>
            <span style={{left:50+Math.min(v,0)*100/30+'%',width:Math.abs(v)*100/30+'%',background:i<3?purple:gold}}>
              <b className={v<0?'before':'after'}>{v>0?'+':''}{v}%</b>
            </span>
          </div></div>
        })}
      </div>
      <div className="finGrid">{averages.map((v,i)=><Metric key={i} label={(i?'하위':'상위')+' 그룹 평균 수익률'} value={pct(v,2)} negative={v<0}/>)}</div>
      <Metric label="상위 − 하위 그룹 성과 차이" value={(spread>0?'+':'')+pct(spread,2)+'p'} negative={spread<0}/>
      이 시나리오에서는 상위 그룹의 평균 수익률이 하위 그룹보다 {spread>0?'높아요.':'낮아요.'}
      <small>각 그룹의 세 기업에 동일한 비중으로 투자한 산술평균이에요. 거래 비용을 제외한 가상 사례로 실제 전략의 검증 결과나 예측이 아니에요.</small>
    </>}
  </Tool>
}

export const rules:Record<string,ReactNode>={
  'position-calculator':<Position/>,
  'stop-gap':<Gap/>,
  'backtest-simulator':<Backtest/>,
  'bias-explorer':<Bias/>,
  'factor-explorer':<Factors/>
}
