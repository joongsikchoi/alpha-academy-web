import {useState} from 'react'
import {backtest} from './trendData.json'
import {Options,Tool,Metric,pct,won,num} from './FinanceTools'
import {Plot,purple} from './Plot'
import {simulate} from './strategy'
import {days} from './Trends'

export function Backtest(){
  const [period,setPeriod]=useState(0),[duration,setDuration]=useState(1)
  const periods=[5,10,20],durations=[3,5,10]
  return <Tool title="100거래일 돌파 규칙 백테스트 실습" intro={<>
    돌파 기준 기간<Options labels={periods.map(d=>d+'일')} index={period} onChange={setPeriod}/>
    보유 기간<Options labels={durations.map(d=>d+'일')} index={duration} onChange={setDuration}/>
  </>} controls={[['왕복 거래 비용',0.3,0,2,0.1,'%']]} onReset={()=>{setPeriod(0);setDuration(1)}}>
    {([fee])=>{
      const {curve,trades,win,ratio,total,cash,mdd}=simulate(backtest,periods[period],durations[duration],fee)
      const prices=backtest.flatMap(d=>[d.open,d.close])
      const min=Math.floor(Math.min(...prices)/1000)*1000
      const span=Math.ceil((Math.max(...prices)-min)/4000)*1000
      return <>
        <div className="finGrid">
          <Metric label="누적 수익률" value={pct(total,2)} negative={total<0}/>
          <Metric label="최대 낙폭" value={pct(mdd,2)} negative={mdd<0}/>
          <Metric label="승률" value={win===null?'N/A':pct(win)}/>
          <Metric label="손익비" value={ratio===null?'N/A':num(ratio,2)}/>
          <Metric label="완료 거래" value={trades.length+'회'}/>
          <Metric label="최종 자산" value={won(cash)}/>
        </div>
        <p>당일 종가가 직전 {periods[period]}거래일 최고 종가를 넘으면 다음 시가에 전액 진입해요. {durations[duration]}거래일 뒤 시가에 청산해요.</p>
        <Plot labels={days(backtest.length)} unit="주가(원) · 거래일" lines={[['종가',backtest.map(d=>d.close)]]} ticks={[0,1,2,3,4].map(k=>min+span*k)}
          overlay={({x,y})=>trades.map(({entry,exit})=><g key={entry}>
            <rect x={x(exit)-5} y={y(backtest[exit].open)-5} width="10" height="10" fill="none" stroke="#426DA8" strokeWidth={2}/>
            <circle cx={x(entry)} cy={y(backtest[entry].open)} r="3.5" fill="#C34D50"/>
          </g>)}/>
        <small>● 진입 시가 · □ 청산 시가 · 같은 날 두 표시가 겹치면 청산 후 재진입했어요.</small>
        <Plot labels={days(curve.length,0)} unit="계좌 자산(만 원) · 거래일" lines={[['예상 청산 비용 반영',curve.map(v=>v/10000),purple]]}/>
        <details open><summary>완료된 거래 내역 ({trades.length}회)</summary>
          <div className="lcTable"><table><thead><tr><th>신호일</th><th>진입일·시가</th><th>청산일·시가</th><th>순수익률</th></tr></thead>
            <tbody>{trades.map(({entry,exit,net})=><tr key={entry}><td>{entry}일</td>
              {[entry,exit].map(i=><td key={i}>{i+1}일 · {won(backtest[i].open)}</td>)}<td>{pct(net*100,2)}</td></tr>)}</tbody>
          </table></div>{!trades.length&&'완료된 거래가 없어요.'}
        </details>
        <small>초기 1,000만 원으로 소수 주식을 매매해요. 한 번에 하나만 보유하며 기간 안에 청산할 수 있는 신호만 사용해요. 왕복 비용을 매수와 매도에 절반씩 적용하고, 매일 종가 평가액에도 예상 매도 비용을 반영해요.</small>
        <small>승률에는 본전 거래도 분모에 포함해요. 손익비는 거래당 평균 이익률을 평균 손실률의 크기로 나눠요. 세금과 체결 가격 차이는 따로 계산하지 않아요. 실제 주문이나 실습실 계좌에 연결되지 않아요.</small>
      </>
    }}
  </Tool>
}
