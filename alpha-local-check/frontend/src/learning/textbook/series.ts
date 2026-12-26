export type Day={date:string;open:number;high:number;low:number;close:number;volume:number}
export function aggregate(days:Day[], count:number, unit:number){
  const groups=new Map<string,Day[]>()
  for(const d of days){
    const date=new Date(d.date)
    date.setUTCDate(date.getUTCDate()-(date.getUTCDay()+6)%7)
    const key=unit===0?d.date:unit===1?date.toISOString().slice(0,10):d.date.slice(0,7)
    if(!groups.has(key))groups.set(key,[])
    groups.get(key)!.push(d)
  }
  const start=days.at(-count)!.date
  return Array.from(groups.values()).filter(g=>g.at(-1)!.date>=start).map(g=>{
    const rows=g.filter(d=>d.date>=start)
    const first=rows[0],last=rows.at(-1)!
    const before=new Date(first.date),end=new Date(last.date)
    before.setUTCDate(before.getUTCDate()-(before.getUTCDay()===1?3:1))
    end.setUTCDate(end.getUTCDate()+(end.getUTCDay()===5?3:1))
    const partial=rows.length<g.length || (unit===1 && (new Date(first.date).getUTCDay()!==1 || new Date(last.date).getUTCDay()!==5))
      || (unit===2 && (before.getUTCMonth()===new Date(first.date).getUTCMonth() || end.getUTCMonth()===new Date(last.date).getUTCMonth()))
    return {...first,end:last.date,partial,close:last.close,high:Math.max(...rows.map(r=>r.high)),
      low:Math.min(...rows.map(r=>r.low)),volume:rows.reduce((s,r)=>s+r.volume,0)}
  })
}
export const change=(a:number,b:number)=>(b/a-1)*100
export function sma(v:number[],n:number){
  return v.map((_,i)=>i<n-1?null:v.slice(i+1-n,i+1).reduce((a,b)=>a+b,0)/n)
}
function ema(v:number[],n:number){
  let avg=v[0]
  return v.map(x=>avg+=(x-avg)*2/(n+1))
}
export function indicators(v:number[]){
  let up=0,down=0
  const rsi=v.map((x,i)=>{
    if(!i)return null
    const delta=x-v[i-1],weight=i<=14?1:13/14
    up=weight*up+Math.max(delta,0)/14
    down=weight*down+Math.max(-delta,0)/14
    return i<14?null:down===0?(up?100:50):100*up/(up+down)
  })
  const slow=ema(v,26)
  const macd=ema(v,12).map((x,i)=>x-slow[i])
  const signal=ema(macd,9)
  const hist=macd.map((x,i)=>x-signal[i])
  const mid=sma(v,20)
  const band=(sign:number)=>mid.map((m,i)=>m===null?null:m+sign*2*Math.sqrt(v.slice(i-19,i+1).reduce((s,x)=>s+(x-m)**2,0)/20))
  return {rsi,macd,signal,hist,mid,upper:band(1),lower:band(-1)}
}
