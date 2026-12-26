// 화면을 켜 둔 채로도 새 시장 자료·공시·해설이 들어오게 한다: 10분마다, 그리고 탭으로 돌아왔을 때 다시 받는다.
import {useEffect,useRef} from 'react'
import {useApi} from '../api/hooks'
import {getEdition,todayKST,type Edition} from './feed'
const EVERY=10*60_000,MIN_GAP=60_000
/** date를 비우면 항상 오늘(자정이 지나면 새 날짜로). 지난 날짜는 바뀌지 않으므로 다시 받지 않는다 */
export function useEdition(date?:string){
 const last=useRef<{date:string;edition:Edition|null;at:number}|null>(null)
 const r=useApi(async()=>{
  const day=date??todayKST()
  try{const edition=await getEdition(day);last.current={date:day,edition,at:Date.now()};return edition}
  catch(e){if(last.current?.date===day)return last.current.edition;throw e} // 자동 갱신이 잠깐 실패해도 보던 화면은 유지
 },[date])
 const {reload}=r
 useEffect(()=>{
  const refresh=()=>{
   if(document.hidden||(date&&date!==todayKST()))return
   if(Date.now()-(last.current?.at??0)<MIN_GAP)return
   reload()
  }
  const timer=setInterval(refresh,EVERY)
  document.addEventListener('visibilitychange',refresh)
  return()=>{clearInterval(timer);document.removeEventListener('visibilitychange',refresh)}
 },[date,reload])
 return r
}
