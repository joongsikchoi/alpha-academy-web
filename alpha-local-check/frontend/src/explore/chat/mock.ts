import {PersonaChatService,personaChat} from './service'
import {newRef} from '../../api/ref'

// 화면 확인용 가짜 답변. VITE_PERSONA_CHAT_MOCK=true일 때만 쓰고, 기본은 백엔드 /chat에 연결한다.
export const mockMode=import.meta.env.VITE_PERSONA_CHAT_MOCK==='true'
const samples=[
 '**테스트 답변**\n\n메시지가 도착했어요. 지금은 채팅 화면의 동작을 확인하는 중이에요. 실제 AI 서버가 연결되면 이 자리에 질문에 대한 답변이 표시됩니다.',
 '**테스트 답변 · 목록 보기**\n\n긴 답변이 화면에 어떻게 표시되는지 확인할 수 있는 예시예요.\n\n1. 여러 줄로 질문을 입력해 보세요.\n2. 위로 스크롤해 이전 메시지를 읽어 보세요.\n3. 아래 복사 버튼으로 이 답변을 복사해 보세요.\n\n이 목록은 화면 테스트를 위해 미리 작성한 문구입니다.'
]
class MockChat extends PersonaChatService{
 private timers=new Map<string,Set<number>>()
 get connected(){return true}
 get unavailable(){return null}
 async send(persona:string){
  const thread=this.thread(persona),text=thread.draft.trim()
  if(!text)return
  const message={id:newRef(),role:'user' as const,text}
  const sample=thread.messages.filter(m=>m.role==='user').length%samples.length
  const timers=this.timers.get(persona)??new Set<number>()
  this.timers.set(persona,timers)
  this.update(persona,{draft:'',messages:[...thread.messages,message],status:'pending'})
  const timer=window.setTimeout(()=>{
   timers.delete(timer)
   const current=this.thread(persona)
   if(current.id!==thread.id)return
   const messages=[...current.messages]
   messages.splice(messages.findIndex(m=>m.id===message.id)+1,0,{id:newRef(),role:'assistant',text:samples[sample]})
   this.update(persona,{messages,status:timers.size?'pending':'idle'})
  },1000)
  timers.add(timer)
 }
 reset(persona:string){
  this.timers.get(persona)?.forEach(timer=>window.clearTimeout(timer))
  this.timers.delete(persona)
  super.reset(persona)
 }
}
export const chatService:PersonaChatService=mockMode?new MockChat():personaChat
