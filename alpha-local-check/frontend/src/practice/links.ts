import {href} from '../Navigation'
export const trade=href('실습실','가상 매매','보유 자산'),explore=href('실습실','가상 매매','종목 탐색')
export const drawerLink=(code:string)=>trade+'?'+new URLSearchParams({code})
export function stockLink(code:string,state=new URLSearchParams()){
 const q=new URLSearchParams(state);q.set('stock',code)
 return explore+'?'+q
}
export const money=(value:number)=>Math.round(value).toLocaleString('ko-KR')+'원'
export const signed=(v:number,digits=2)=>(v>0?'+':'')+v.toLocaleString('ko-KR',{minimumFractionDigits:digits,maximumFractionDigits:digits})
export const direction=(v:number)=>v>0?'pr-up':v<0?'pr-down':''
