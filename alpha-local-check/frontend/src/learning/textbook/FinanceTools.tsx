import {useState,type ReactNode} from 'react'
import {Slider} from './Calculators'
import {Reset} from './MarketCalculators'

export const num=(n:number,digits=0)=>n.toLocaleString('ko-KR',{minimumFractionDigits:digits,maximumFractionDigits:digits})
export const pct=(n:number,digits=1)=>num(n,digits)+'%'
export const eok=(n:number)=>num(n)+'억 원'
export const won=(n:number)=>num(n)+'원'
export const multiple=(n:number,digits=1)=>num(n,digits)+'배'

export function Metric({label,value,negative=false}:{label:string;value:string;negative?:boolean}){
  return <div className="finMetric">{label}<b className={negative?'loss':'gain'}>{value}</b></div>
}

type Bar=[label:string,value:number,color?:'gold'|'purple'|'lavender']
export function Bars({items,max,format=eok}:{items:Bar[];max:number;format?:(value:number)=>string}){
  return <div className="finBars">{items.map(([label,value,color='purple'])=>
    <div key={label}><div>{label}<b>{format(value)}</b></div>
      <div className="finTrack"><div data-color={color} style={{width:value/max*100+'%'}}/></div>
    </div>)}</div>
}

export function Options({labels,index,onChange}:{labels:string[];index:number;onChange:(i:number)=>void}){
  return <div className="finOptions">{labels.map((label,i)=>
    <button type="button" key={label} aria-pressed={index===i} onClick={()=>onChange(i)}>{label}</button>)}</div>
}

export type Control=[label:string,initial:number,min:number,max:number,step:number,unit?:string]
type Values=number[]
type ToolProps={
  title:string
  controls:Control[]
  children:(values:Values)=>ReactNode
  intro?:ReactNode
  linked?:{values:Values;update:(v:Values)=>void}
  onReset?:()=>void
}
export function Tool({title,controls,children,intro,linked,onReset}:ToolProps){
  const defaults=controls.map(c=>c[1])
  const [local,set]=useState(defaults)
  const values=linked?.values??local
  const update=linked?.update??set
  return <section className="exercise finTool">
    <strong>{title}</strong>{intro}
    {controls.map(([label,,min,max,step,unit='억 원'],i)=>
      <Slider key={label} label={label} min={min} max={max} step={step} unit={unit}
        format={n=>num(n,step<1?1:0)+unit} value={values[i]} change={n=>update(values.map((v,j)=>i===j?n:v))}/>)}
    <div className="finOutput" aria-live="polite">{children(values)}</div>
    <Reset reset={()=>{update(defaults);onReset?.()}}/>
  </section>
}
