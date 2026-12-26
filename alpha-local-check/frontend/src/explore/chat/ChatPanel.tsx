import {useEffect,useLayoutEffect,useRef,useState,useSyncExternalStore,type CSSProperties} from 'react'
import {createPortal} from 'react-dom'
import {ArrowUp,ArrowRight,Check,Copy,SquarePen,X} from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type {Investor} from '../investors'
import {palette} from '../research'
import type {Message} from './service'
import {chatService as personaChat,mockMode} from './mock'
import {questions} from './questions'
import './chat.css'

// 챗봇 답은 '•' 목록과 한 줄 바꿈을 쓴다. 마크다운은 둘 다 한 문단으로 붙여 버리므로 목록으로 바꾸고, 줄 바꿈은 chat.css에서 살린다
const toMarkdown=(text:string)=>text.replace(/^[ \t]*•[ \t]*/gm,'- ')
function Reply({p,message}:{p:Investor;message:Message}){
 const [notice,setNotice]=useState('')
 async function copy(){try{await navigator.clipboard.writeText(message.text);setNotice('복사했어요.')}catch{setNotice('복사할 수 없어요.')}}
 return <div className="chatReply"><img src={p.portrait} alt=""/><div><b>{p.name} AI</b><div className="chatBubble"><Markdown remarkPlugins={[remarkGfm]} skipHtml components={{img:()=>null,a:({href,children})=>href&&/^https?:\/\//i.test(href)?<a href={href} target="_blank" rel="noopener noreferrer">{children}</a>:<>{children}</>}}>{toMarkdown(message.text)}</Markdown>
 {message.sources?.filter(s=>/^https?:\/\//i.test(s.url)).map(s=><a className="chatSource" key={s.url} href={s.url} target="_blank" rel="noopener noreferrer">출처 · {s.title}</a>)}</div><button aria-label="답변 복사" onClick={copy}>{notice==='복사했어요.'?<Check size={14}/>:<Copy size={14}/>}</button><small role="status">{notice}</small></div></div>
}
function ResetPrompt({cancel,reset}:{cancel:()=>void;reset:()=>void}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const d=ref.current!;d.showModal();return ()=>d.close()},[])
 return <dialog className="chatConfirm" ref={ref} aria-label="새로운 대화를 시작할까요?" onCancel={e=>{e.preventDefault();cancel()}}>
 <h3>새로운 대화를 시작할까요?</h3><p>현재 페르소나와의 대화 기록이 초기화됩니다.</p><div><button className="secondary" onClick={cancel}>취소</button><button className="primary" onClick={reset}>새 대화 시작</button></div></dialog>
}
function Conversation({p}:{p:Investor}){
 const t=useSyncExternalStore(personaChat.subscribe,()=>personaChat.thread(p.id))
 const unavailable=useSyncExternalStore(personaChat.subscribe,()=>personaChat.unavailable)
 const input=useRef<HTMLTextAreaElement>(null),feed=useRef<HTMLDivElement>(null),follow=useRef(true)
 useLayoutEffect(()=>{if(input.current){input.current.style.height='auto';input.current.style.height=input.current.scrollHeight+'px'}},[t.draft])
 useLayoutEffect(()=>{if(feed.current&&follow.current)feed.current.scrollTop=feed.current.scrollHeight},[t.messages,t.status])
 function send(retry=false){follow.current=true;void personaChat.send(p.id,retry)}
 return <><div className="chatFeed" ref={feed} onScroll={e=>{const n=e.currentTarget;follow.current=n.scrollHeight-n.scrollTop-n.clientHeight<48}}>
 {!t.messages.length?<div className="chatWelcome"><img src={p.portrait} alt=""/><h3>{p.name}{(p.name.charCodeAt(p.name.length-1)-0xac00)%28?'과':'와'} 함께 배우는 투자</h3><p>투자 철학부터 전략까지, 궁금한 내용을 자유롭게 질문해 보세요.</p><h4>이런 질문으로 시작해 보세요.</h4>{questions[p.id].map(q=><button key={q} onClick={()=>{personaChat.draft(p.id,q);input.current?.focus()}}>{q}<ArrowRight size={17}/></button>)}</div>:
 <div className="chatMessages" role="log" aria-live="polite">{t.messages.map(m=>m.role==='user'?<div className="chatUser" key={m.id}>{m.text}</div>:<Reply key={m.id} p={p} message={m}/>)}{t.status==='pending'&&<div className="chatReply"><img src={p.portrait} alt=""/><p className="chatBubble" role="status">답변을 작성하고 있어요.</p></div>}{t.status==='error'&&<div role="alert">{t.error??'답변을 불러오지 못했어요. 다시 시도해 주세요.'} <button className="secondary" onClick={()=>send(true)}>다시 시도</button></div>}</div>}</div>
 <div className="chatComposer">{unavailable&&<small className="chatAvailability" role="status">{unavailable}</small>}<div><textarea ref={input} rows={1} aria-label="질문 입력" placeholder="궁금한 내용을 질문해 보세요." value={t.draft} onChange={e=>personaChat.draft(p.id,e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing&&e.nativeEvent.keyCode!==229){e.preventDefault();send()}}}/><button aria-label="질문 전송" disabled={!!unavailable||!t.draft.trim()||(!mockMode&&t.status==='pending')} onClick={()=>send()}><ArrowUp size={18}/></button></div><small>교육용 AI 페르소나이며, 실제 인물의 견해를 대변하지 않습니다. 투자 권유가 아닙니다.</small></div></>
}
export function ChatPanel({p,close}:{p:Investor;close:()=>void}){
 const [closing,setClosing]=useState(false),[resetFor,setReset]=useState(''),panel=useRef<HTMLElement>(null),closeButton=useRef<HTMLButtonElement>(null)
 useLayoutEffect(()=>{
  const bar=document.querySelector('.bar')!
  function fit(){panel.current?.style.setProperty('--chat-top',Math.max(0,bar.getBoundingClientRect().bottom)+'px')}
  fit();const ro=new ResizeObserver(fit);ro.observe(bar);window.addEventListener('scroll',fit,{passive:true});closeButton.current?.focus({preventScroll:true})
  return ()=>{ro.disconnect();window.removeEventListener('scroll',fit)}
 },[])
 useEffect(()=>{setReset('')},[p.id])
 useEffect(()=>{if(closing){const id=setTimeout(close,matchMedia('(prefers-reduced-motion: reduce)').matches?0:270);return ()=>clearTimeout(id)}},[closing,close])
 useEffect(()=>{function key(e:KeyboardEvent){if(e.key==='Escape'&&!document.querySelector('dialog[open]')){setClosing(true)}}
 document.addEventListener('keydown',key);return ()=>document.removeEventListener('keydown',key)},[])
 return createPortal(<aside ref={panel} role="region" aria-label={p.name+' AI 대화'} className={'ixChat'+(closing?' chatClosing':'')} style={{'--accent':p.color,'--pastel':palette[p.order-1]} as CSSProperties}>
 <header><img src={p.portrait} alt=""/><div><strong>{p.name}</strong><small>AI 페르소나 · {p.keywords[0]}</small></div><button aria-label="새 대화" onClick={()=>setReset(p.id)}><SquarePen size={19}/></button><button aria-label="대화 닫기" ref={closeButton} onClick={()=>setClosing(true)}><X size={20}/></button></header>
 {mockMode&&<small className="chatMode">UI 테스트 모드 · AI 서버 미연결</small>}
 <Conversation key={p.id} p={p}/>{resetFor===p.id&&<ResetPrompt cancel={()=>setReset('')} reset={()=>{personaChat.reset(p.id);setReset('')}}/>}</aside>,document.body)
}
