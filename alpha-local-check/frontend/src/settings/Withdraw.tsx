import {useLayoutEffect,useRef,useState} from 'react'
import {useAuth} from '../api/hooks'
import {withdraw} from '../api/auth'

/** 회원 탈퇴. 확인 칸을 체크해야 버튼이 켜진다. 성공하면 이 브라우저의 기록도 지우고 첫 화면으로 간다 */
export function Withdraw(){
 const user=useAuth(),[open,setOpen]=useState(false),[sure,setSure]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('')
 const dialog=useRef<HTMLDialogElement>(null)
 useLayoutEffect(()=>{if(open)dialog.current?.showModal();else dialog.current?.close()},[open])
 if(!user||user==='pending')return null
 function close(){if(!busy){setOpen(false);setSure(false);setError('')}}
 async function run(){
  setBusy(true);setError('')
  try{await withdraw()}
  catch(e){setError(e instanceof Error?e.message:'탈퇴하지 못했어요. 잠시 뒤 다시 시도해 주세요.');setBusy(false);return}
  // 앱 화면이 아직 떠 있을 때 지우면 화면이 빈 프로필을 읽다 멈춘다 → 떠날 때 지운다
  window.addEventListener('pagehide',()=>{try{localStorage.clear();sessionStorage.clear()}catch{/* 저장소를 못 쓰는 브라우저 */}},{once:true})
  location.replace('/')
 }
 return <><h3>회원 탈퇴</h3><p>계정과 서버에 저장된 모든 기록을 삭제합니다.</p><button className="st-danger" onClick={()=>setOpen(true)}>회원 탈퇴</button>
 <dialog className="st-confirm" ref={dialog} aria-labelledby="st-withdraw" onCancel={e=>{e.preventDefault();close()}}><h3 id="st-withdraw">정말 탈퇴하시겠어요?</h3><p>{user.email} 계정과 학습 기록, 투자 성향 진단, 가상 매매, 투자 노트가 모두 삭제돼요.</p><p>삭제한 기록은 복구할 수 없어요.</p>
 <label className="st-sure"><input type="checkbox" checked={sure} disabled={busy} onChange={e=>setSure(e.target.checked)}/>위 내용을 확인했어요.</label>{error&&<p role="alert">{error}</p>}
 <button disabled={busy} onClick={close}>취소</button> <button className="st-danger" disabled={!sure||busy} onClick={run}>{busy?'삭제하는 중':'탈퇴하기'}</button></dialog></>
}
