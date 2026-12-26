export const mean=(a:number[])=>a.reduce((sum,v)=>sum+v,0)/a.length
export function deviation(values:number[]){
  const avg=mean(values)
  return Math.sqrt(mean(values.map(v=>(v-avg)**2)))
}
export function drawdown(values:number[]){
  let peak=values[0],worst=0
  for(const v of values){
    peak=Math.max(peak,v)
    worst=Math.min(worst,v/peak-1)
  }
  return worst*100
}
type Bar={open:number;close:number}
type Trade={entry:number;exit:number;net:number}
export function simulate(days:Bar[],lookback:number,hold:number,cost:number){
  const initial=10000000,afterFee=1-cost/200
  let cash=initial,position:{entry:number;capital:number;shares:number}|null=null
  const curve=[initial],trades:Trade[]=[]
  for(const [i,day] of days.entries()){
    // At the open, close any mature position before considering yesterday's signal.
    if(position&&i===position.entry+hold){
      cash=position.shares*day.open*afterFee
      trades.push({entry:position.entry,exit:i,net:cash/position.capital-1})
      position=null
    }
    if(!position&&i>lookback&&i+hold<days.length){
      const prior=days.slice(i-1-lookback,i-1)
      if(days[i-1].close>Math.max(...prior.map(d=>d.close))){
        position={entry:i,capital:cash,shares:cash*afterFee/day.open}
        cash=0
      }
    }
    curve.push(position?position.shares*day.close*afterFee:cash)
  }
  const gains=trades.map(t=>t.net).filter(n=>n>0)
  const losses=trades.map(t=>t.net).filter(n=>n<0)
  return {curve,trades,cash,total:(cash/initial-1)*100,mdd:drawdown(curve),
    win:trades.length?100*gains.length/trades.length:null,
    ratio:gains.length&&losses.length?mean(gains)/-mean(losses):null}
}
