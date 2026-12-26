import {useEffect,useState} from 'react'
import {ArrowLeft} from 'lucide-react'
import mark from '../assets/brand-violet.svg'
import {googleConfig,googleLoginWithAccessToken} from '../api/auth'
import {ApiError} from '../api/client'
import './login.css'

// Google 로그인: Google 팝업(토큰 클라이언트)으로 액세스 토큰을 받아 백엔드 POST /auth/google 로 보낸다.
type TokenClient={requestAccessToken:()=>void}
type GoogleOAuth={accounts:{oauth2:{initTokenClient:(o:{client_id:string;scope:string;callback:(r:{access_token?:string;error?:string})=>void;error_callback?:(e:{type:string})=>void})=>TokenClient}}}
function loadGoogle():Promise<GoogleOAuth>{
 const w=window as unknown as {google?:GoogleOAuth}
 if(w.google?.accounts?.oauth2)return Promise.resolve(w.google)
 return new Promise((resolve,reject)=>{
  const el=document.createElement('script');el.src='https://accounts.google.com/gsi/client';el.async=true
  el.onload=()=>w.google?resolve(w.google):reject(new Error('Google 로그인을 불러오지 못했어요.'))
  el.onerror=()=>reject(new Error('Google 로그인을 불러오지 못했어요.'))
  document.head.appendChild(el)
 })
}
/** 처음 온 사람이면 서버가 409 consent_required를 준다 → 동의를 받은 뒤 같은 토큰으로 가입한다 */
const needsConsent=(e:unknown)=>e instanceof ApiError&&(e.detail as {code?:string}|undefined)?.code==='consent_required'
/** 화면이 열릴 때 미리 준비해 둔다(버튼을 누른 순간 바로 팝업을 열어야 브라우저가 막지 않는다) */
async function prepareGoogle(report:(m:string)=>void,askConsent:(token:string)=>void):Promise<TokenClient>{
 const config=await googleConfig().catch(()=>null)
 if(!config)throw new Error('서버에 연결하지 못했어요. 평일 08:30~18:00에 다시 시도해 주세요.')
 if(!config.enabled||!config.client_id)throw new Error('Google 로그인이 아직 설정되지 않았어요.')
 const google=await loadGoogle()
 return google.accounts.oauth2.initTokenClient({client_id:config.client_id,scope:'openid email profile',
  callback:async r=>{
   if(!r.access_token){report('Google 로그인이 취소되었어요.');return}
   try{await googleLoginWithAccessToken(r.access_token);window.location.assign('/app/')}
   catch(e){if(needsConsent(e)){askConsent(r.access_token);return}report(e instanceof Error?e.message:'로그인하지 못했어요.')}
  },
  error_callback:()=>report('Google 로그인 창이 닫혔어요.')})
}

function GoogleMark(){
 return <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">
  <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
  <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
  <path fill="#FBBC05" d="M10.53 28.59a14.3 14.3 0 0 1 0-9.18l-7.97-6.19a23.94 23.94 0 0 0 0 21.56l7.97-6.19z"/>
  <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.91-5.8l-7.73-6c-2.15 1.45-4.92 2.3-8.18 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
 </svg>
}

export function Login(){
 const [message,setMessage]=useState(''),[client,setClient]=useState<TokenClient|null>(null),[problem,setProblem]=useState('')
 const [token,setToken]=useState(''),[age,setAge]=useState(false),[agree,setAgree]=useState(false),[busy,setBusy]=useState(false)
 async function join(){
  setBusy(true);setMessage('')
  try{await googleLoginWithAccessToken(token,true);window.location.assign('/app/')}
  catch(e){setMessage(e instanceof Error?e.message:'가입하지 못했어요. Google 로그인부터 다시 해 주세요.');setBusy(false)}
 }
 useEffect(()=>{prepareGoogle(setMessage,t=>{setMessage('');setToken(t)}).then(setClient).catch(e=>setProblem(e instanceof Error?e.message:'Google 로그인을 준비하지 못했어요.'))},[])
 return <div className="loginPage">
  <a className="loginBack" href="/"><ArrowLeft size={18} aria-hidden="true"/>메인으로 돌아가기</a>
  <main className="loginContent">
   <img width="56" height="64" src={mark} alt=""/>
   <strong>알파 아카데미</strong>
   {token?<><h1>가입 전에 확인해 주세요.</h1>
   <form className="loginConsent" onSubmit={e=>{e.preventDefault();void join()}}>
    <label><input type="checkbox" required checked={age} onChange={e=>setAge(e.target.checked)}/><span>만 14세 이상이에요. (필수)</span></label>
    <label><input type="checkbox" required checked={agree} onChange={e=>setAgree(e.target.checked)}/><span><a href="/terms" target="_blank">이용약관</a>에 동의하고 <a href="/privacy" target="_blank">개인정보처리방침</a>에 따른 개인정보 수집·이용에 동의해요. (필수)</span></label>
    <button className="googleEntry" disabled={!age||!agree||busy}>{busy?'가입하는 중':'동의하고 시작하기'}</button>
    <button type="button" className="loginCancel" disabled={busy} onClick={()=>{setToken('');setAge(false);setAgree(false);setMessage('')}}>가입하지 않기</button>
   </form>
   <small role="status">{message}</small></>:<>
   <h1>당신만의 투자 공부를 시작하세요.</h1>
   <p>나만의 투자 기준을 만들어 가는 첫걸음.</p>
   <button className="googleEntry" onClick={()=>{setMessage('');if(client)client.requestAccessToken();else setMessage(problem||'Google 로그인을 준비하고 있어요. 잠시 뒤 다시 눌러 주세요.')}} aria-describedby="demoNote"><GoogleMark/>Google 계정으로 시작하기</button>
   <p className="loginHint">처음 방문하시는 분도 Google 계정으로 시작할 수 있어요.</p>
   <small id="demoNote" role="status">{message||'처음 방문하면 이용약관과 개인정보 수집에 동의한 뒤 가입돼요.'}</small></>}
  </main>
  <footer><div><a href="/terms">이용약관</a><a href="/privacy">개인정보처리방침</a></div><small>© 2026 ALPHA ACADEMY</small></footer>
 </div>
}
