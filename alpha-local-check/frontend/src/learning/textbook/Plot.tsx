import {type ReactNode,useLayoutEffect,useRef,useState} from 'react'
import {num} from './FinanceTools'

export const purple='var(--brand)', gold='#D6AE70', gray='#A4A4AE'
type Candle={open:number;close:number;low:number;high:number}
type Line=[name:string,values:(number|null)[],color?:string]
export type Axes={x:(i:number)=>number;y:(v:number)=>number;left:number;right:number;top:number;bottom:number;step:number}
type Props={
  overlay?:(axes:Axes)=>ReactNode
  volumeLimit?:number
  unit:string; labels:string[]; lines?:Line[]; prices?:Candle[]; mode?:'line'|'bar'|'candle'
  ticks?:number[]; log?:boolean; highlight?:number; overseas?:boolean; volume?:number[]; hist?:number[]
}
export function Plot({unit,labels,lines=[],prices=[],mode='candle',ticks,log,highlight,overseas,volume,hist,overlay,volumeLimit}:Props){
  const ref=useRef<HTMLDivElement>(null)
  const [width,set]=useState(640)
  useLayoutEffect(()=>{
    const observer=new ResizeObserver(([e])=>set(Math.max(200,e.contentRect.width)))
    observer.observe(ref.current!)
    return ()=>observer.disconnect()
  },[])
  const left=68,right=width-14,top=32,bottom=volume?208:282
  const step=(right-left)/labels.length
  const x=(i:number)=>left+step*(i+.5)
  const values=[...prices.flatMap(p=>[p.low,p.high]),...lines.flatMap(l=>l[1]).filter(v=>v!==null),...(hist?[0,...hist]:[])]
  const min=Math.floor(Math.min(...values)), max=Math.ceil(Math.max(...values))
  const stride=Math.max(1,Math.ceil((max-min)/4))
  const extent=Math.max(Math.abs(min),Math.abs(max),2)
  const grid=ticks??(hist?[-2,-1,0,1,2].map(k=>k*Math.ceil(extent/2)):Array.from({length:5},(_,i)=>min+i*stride))
  const scale=(n:number)=>log?Math.log2(n):n
  const y=(n:number)=>bottom-(bottom-top)*(scale(n)-scale(grid[0]))/(scale(grid.at(-1)!)-scale(grid[0]))
  const colors=overseas?['#3A9365','#C34D50']:['#C34D50','#426DA8']
  const maxVol=volumeLimit??(volume?Math.max(...volume):1)
  const gap=Math.ceil((labels[0].length>4?62:40)/step)
  const series:Line[]=mode==='line'?[['종가',prices.map(p=>p.close)]]:lines
  const legend: [string,string][] = series.map(([name,,color])=>[name,color??purple])
  if(prices.length&&mode!=='line')legend.push(['상승',colors[0]],['하락',colors[1]],['동일가',gray])
  if(hist)legend.push(['히스토그램',gray])
  return <div ref={ref} className="eduPlot">
    <div className="eduKey">{legend.map(([name,c])=><span key={name}><i style={{background:c}}/>{name}</span>)}</div>
    <svg width="100%" height="320" role="img" aria-label={legend.map(l=>l[0]).join(', ')+' · '+unit}>
      <text x={left} y={18}>{unit}</text>
      {highlight!==undefined&&<rect x={x(highlight)-step*.45} y={top} width={step*.9} height={bottom-top} fill={gold} opacity=".16"/>}
      {grid.map(n=><g key={n}>
        <line x1={left} x2={right} y1={y(n)} y2={y(n)} stroke={n===0?gray:'var(--rule)'}/>
        <text x={left-7} y={y(n)+5} textAnchor="end">{num(n)}</text>
      </g>)}
      {labels.map((s,i)=>i%gap===0&&<text key={i} x={Math.max(left,Math.min(x(i),width-26))} y="310" textAnchor="middle">{s}</text>)}
      {volume&&<g><text x={left} y="234">{volumeLimit?'거래량(가상 단위)':'거래량(만 주)'}</text>
        <text x={left-7} y="250" textAnchor="end">{volumeLimit??num(maxVol/10000,1)}</text>
        <text x={left-7} y="290" textAnchor="end">0</text>
        <path d={'M'+left+' 244H'+right+'M'+left+' 288H'+right} stroke="var(--rule)"/>
      </g>}
      {hist?.map((v,i)=><line key={i} x1={x(i)} x2={x(i)} y1={y(0)} y2={y(v)} stroke={gray} strokeWidth={step*.75}/>)}
      {mode!=='line'&&prices.map(({open:o,close:c,high:h,low:l},i)=>{
        const color=o===c?gray:colors[o<c?0:1],r=Math.min(26,step*.34)
        return <g key={i} transform={'translate('+x(i)+' 0)'} stroke={color} fill={color} strokeWidth={Math.min(2,step*.35)}>
          <title>{labels[i]} · 시가 {o} 고가 {h} 저가 {l} 종가 {c}{volume&&' 거래량 '+num(volume[i])+'주'}</title>
          <line y1={y(h)} y2={y(l)}/>
          {mode==='bar'||o===c?<><line x1={-r} y1={y(o)} y2={y(o)}/><line x2={r} y1={y(c)} y2={y(c)}/></>:
            <rect x={-r} width={2*r} y={y(Math.max(o,c))} height={Math.abs(y(o)-y(c))} stroke="none"/>}
          {volume&&<rect x={-r} width={2*r} y={288-44*volume[i]/maxVol} height={44*volume[i]/maxVol} stroke="none"/>}
        </g>
      })}
      {series.map(([name,data,color=purple])=><g key={name}>
        <path d={data.map((v,i)=>v===null?'':(data[i-1]==null?'M':'L')+x(i)+' '+y(v)).join(' ')} fill="none" stroke={color} strokeWidth="2.4"/>
        {data.length<10&&data.map((v,i)=>v!==null&&<circle key={i} cx={x(i)} cy={y(v)} r={i===highlight?6:4} fill={color}><title>{labels[i]} · {num(v,1)}</title></circle>)}
      </g>)}
      {volumeLimit&&volume?.map((v,i)=><rect key={i} x={x(i)-step*.32} y={288-44*v/maxVol} width={step*.64} height={44*v/maxVol} fill={purple}><title>{labels[i]} · {v}</title></rect>)}
      {overlay?.({x,y,left,right,top,bottom,step})}
    </svg>
  </div>
}
