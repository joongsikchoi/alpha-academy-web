import {useState} from 'react'
import {ArrowLeftRight,ChartColumn,ChartNoAxesCombined,FileSearch,Scale} from 'lucide-react'
import {Metric,Tool,eok,num} from './FinanceTools'
import {Plot} from './Plot'
import examples from './financeExamples.json'

export function Credit(){
  const [unpaid,set]=useState([60])
  const [collected,collect]=useState(false)
  return <Tool title="외상 매출과 현금의 차이" intro={<small>제품 판매 100만 원 · 원가 40만 원 현금 지급 · 다른 거래와 비용은 없다고 가정해요.</small>}
    controls={[['아직 받지 못한 판매 대금',60,0,100,10,'만 원']]} linked={{values:unpaid,update:v=>{set(v);collect(false)}}}>
    {([amount])=><>
      <div className="finGrid"><div className="wash"><Metric label="회계상 이익" value="60만 원"/></div>
        <div className="finNeutral"><Metric label="실제 순현금 유입" value={60-amount+'만 원'} negative={amount>60}/></div>
      </div>
      <p>미수령 매출채권 · {amount}만 원</p>
      <button type="button" className="primary" disabled={!amount} onClick={()=>{set([0]);collect(true)}}>남은 외상 대금 받기</button>
      {collected&&<div className="feedback">대금을 받으면서 현금은 증가했지만 이미 기록한 매출과 이익은 다시 증가하지 않아요.</div>}
    </>}
  </Tool>
}

const icons:Record<string,typeof Scale>={scale:Scale,'chart-column':ChartColumn,'arrow-left-right':ArrowLeftRight,'chart-no-axes-combined':ChartNoAxesCombined,'file-search':FileSearch}
export function Statements(){
  const s=examples['statement-explorer']
  return <>
    <div className="lcTable statementList" tabIndex={0} role="region" aria-label={s.title}>
      <table>
        <colgroup>{s.columnWidths.map(w=><col key={w} style={{width:w+'%'}}/>)}</colgroup>
        <thead><tr>{s.headers.map(h=><th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{s.rows.map(([label,key,question,items],i)=>{
          const Icon=icons[key]
          return <tr key={key}><th scope="row"><Icon aria-hidden size={20} color={i<3?'var(--brand)':'var(--secondary-text)'}/>{label}</th>
            <td>{question}</td><td>{items}</td></tr>
        })}</tbody>
      </table>
    </div>
    <p className="statementTip"><b>{s.footerTitle}</b><br/>{s.footer}</p>
  </>
}

export function Balance(){
  const b=examples['balance-sheet-calculator']
  return <div>
    <b>{b.title}</b>
    <div className="assetSplit">
      <b style={{width:b.segmentsPct[0]+'%'}}>부채 {eok(b.liabilities)}</b>
      <b style={{width:b.segmentsPct[1]+'%'}}>자본 {eok(b.equity)}</b>
    </div>
    자산 {eok(b.assets)} = 부채 {eok(b.liabilities)} + 자본 {eok(b.equity)}<br/>
    부채비율 = {b.liabilities} ÷ {b.equity} × 100 = {b.debtRatioPct}%
  </div>
}

export function Annual(){
  const a=examples['annual-financials']
  const label=(k:string)=>k==='영업현금흐름'?'영업활동 현금흐름':k
  const rows:Record<string,number[]>=a.rows
  return <>
    <small>단위 · {a.unit}, %</small>
    <div className="lcTable yearComparison" tabIndex={0} role="region" aria-label={a.title}>
      <table><thead><tr><th scope="col">항목</th>{a.years.map(y=><th key={y} scope="col">{y}</th>)}</tr></thead>
        <tbody>{Object.entries(rows).filter(([k])=>k!=='CAPEX').map(([k,vs])=>
          <tr key={k}><th scope="row">{label(k)}</th>{vs.map((v,i)=>
            <td key={i}>{k==='영업이익률'?num(v,1)+'%':num(v,k==='매출액'?0:2)}</td>)}</tr>)}</tbody>
      </table>
    </div>
    <div className="chartBook annualPlot">
      <Plot unit={a.unit} ticks={[0,200,400,600,800]} labels={a.years}
        lines={a.chartSeries.map((k,i)=>[label(k),rows[k],i===0?'var(--brand)':a.chartColors[i]])}/>
    </div>
    <ul>{a.notes.map(note=><li key={note}>{note}</li>)}</ul>
  </>
}
