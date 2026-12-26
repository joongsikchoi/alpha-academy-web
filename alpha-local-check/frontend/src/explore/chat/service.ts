import {askChat,getChatStatus,resetChat} from '../../api/chat'
import {ApiError,getTokens,onAuthChange} from '../../api/client'
import {toPersonaId} from '../../api/ids'
import {newRef} from '../../api/ref'

export type Source={title:string;url:string}
export type Message={id:string;role:'user'|'assistant';text:string;sources?:Source[]}
type Thread={id:string;draft:string;messages:Message[];status:'idle'|'pending'|'error';error?:string}
type Ask=(request:{personaId:string;conversationId:string;requestId:string;messages:readonly Message[];signal:AbortSignal})=>Promise<{text:string;sources?:Source[]}>

export class PersonaChatService{
 private threads=new Map<string,Thread>()
 private listeners=new Set<()=>void>()
 private requests=new Map<string,AbortController>()
 constructor(private ask?:Ask){}
 get connected(){return !!this.ask}
 /** 보낼 수 없는 이유. null이면 보낼 수 있다 */
 get unavailable():string|null{return this.ask?null:'AI 연결 준비 중'}
 subscribe=(fn:()=>void)=>{this.listeners.add(fn);return ()=>{this.listeners.delete(fn)}}
 thread=(persona:string):Thread=>{
  let thread=this.threads.get(persona)
  if(!thread){thread={id:newRef(),draft:'',messages:[],status:'idle'};this.threads.set(persona,thread)}
  return thread
 }
 protected notify(){this.listeners.forEach(fn=>fn())}
 protected update(persona:string,patch:Partial<Thread>){
  this.threads.set(persona,{...this.thread(persona),...patch});this.listeners.forEach(fn=>fn())
 }
 draft(persona:string,draft:string){this.update(persona,{draft})}
 reset(persona:string){
  this.requests.get(persona)?.abort();this.requests.delete(persona)
  this.threads.delete(persona);this.thread(persona);this.listeners.forEach(fn=>fn())
 }
 async send(persona:string,retry=false){
  const t=this.thread(persona),text=t.draft.trim()
  if(!this.ask||t.status==='pending'||(retry?t.status!=='error':!text))return
  const messages=retry?t.messages:[...t.messages,{id:newRef(),role:'user' as const,text}]
  const controller=new AbortController();this.requests.set(persona,controller)
  this.update(persona,{messages,draft:retry?t.draft:'',status:'pending',error:undefined})
  try{
   const answer=await this.ask({personaId:persona,conversationId:t.id,requestId:messages[messages.length-1].id,messages,signal:controller.signal})
   if(!answer.text?.trim())throw Error('Empty response')
   if(this.thread(persona).id===t.id)this.update(persona,{status:'idle',messages:[...messages,{id:newRef(),role:'assistant',...answer}]})
  }catch(e){if(this.thread(persona).id===t.id)this.update(persona,{status:'error',error:e instanceof ApiError&&e.status?e.message:undefined})}
  finally{if(this.requests.get(persona)===controller)this.requests.delete(persona)}
 }
}

// 백엔드 /chat 연결. 서버가 세션(conversationId)별로 대화를 기억하므로 마지막 질문만 보낸다.
class BackendChat extends PersonaChatService{
 private status:{enabled:boolean;reason:string|null}|null=null
 private loading=false
 private failedAt=0
 constructor(){
  super(async({personaId,conversationId,messages})=>{
   const pid=toPersonaId(personaId)
   if(!pid)throw Error('unknown persona')
   const r=await askChat(pid,messages[messages.length-1].text,conversationId)
   return {text:r.answer}
  })
  onAuthChange(()=>this.notify())
 }
 private load(){
  if(this.status||this.loading||Date.now()-this.failedAt<30000)return
  this.loading=true
  getChatStatus().then(s=>{this.status={enabled:s.enabled,reason:s.reason}},()=>{this.failedAt=Date.now()})
   .finally(()=>{this.loading=false;this.notify()})
 }
 get unavailable(){
  this.load()
  if(!this.status)return this.loading?'AI 연결을 확인하고 있어요.':'AI 서버에 연결할 수 없어요.'
  if(!this.status.enabled)return this.status.reason??'챗봇을 쓸 수 없어요.'
  if(!getTokens())return '로그인하면 질문할 수 있어요.'
  return null
 }
 get connected(){return this.unavailable===null}
 reset(persona:string){
  const id=this.thread(persona).id
  if(this.thread(persona).messages.length&&getTokens())void resetChat(id).catch(()=>{})
  super.reset(persona)
 }
}
export const personaChat:PersonaChatService=new BackendChat()
