import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {ArrowLeft} from 'lucide-react'
import {fill,legalReady} from './info'
import terms from './terms.md?raw'
import privacy from './privacy.md?raw'
import './legal.css'

/** 이전 화면으로: 같은 사이트에서 왔으면 뒤로, 새 탭으로 열렸으면 탭을 닫고, 아니면 첫 화면 */
function goBack(e:{preventDefault:()=>void}){
 let same=false
 try{same=!!document.referrer&&new URL(document.referrer).origin===location.origin&&!/\/(terms|privacy)$/.test(new URL(document.referrer).pathname)}catch{}
 if(same&&history.length>1){e.preventDefault();history.back();return}
 if(window.opener||history.length<=1){e.preventDefault();window.close();setTimeout(()=>{location.href='/'},150)}
}
/** /terms, /privacy. 본문은 같은 폴더의 md 파일, 빈칸은 info.ts */
export function Legal({kind}:{kind:'terms'|'privacy'}){
 return <div className="legalPage"><nav><a href="/" onClick={goBack}><ArrowLeft size={18} aria-hidden="true"/>이전 화면으로</a><span><a href="/terms" aria-current={kind==='terms'?'page':undefined}>이용약관</a><a href="/privacy" aria-current={kind==='privacy'?'page':undefined}>개인정보처리방침</a></span></nav>
 {!legalReady&&<p className="legalDraft" role="note">팀에서 검토 중인 초안이에요. 아직 시행되지 않았어요.</p>}
 <main><Markdown remarkPlugins={[remarkGfm]} components={{table:p=><div className="legalTable" tabIndex={0} role="region" aria-label="표"><table>{p.children}</table></div>}}>{fill(kind==='terms'?terms:privacy)}</Markdown></main></div>
}
