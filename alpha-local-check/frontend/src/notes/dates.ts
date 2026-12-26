const calendar=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'})
export const tradingDay=(time:string)=>calendar.format(new Date(time))
export const displayDay=(time:string)=>tradingDay(time).replaceAll('-','.')
export const displayTime=(time:string)=>new Date(time).toLocaleTimeString('ko-KR',{timeZone:'Asia/Seoul',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
