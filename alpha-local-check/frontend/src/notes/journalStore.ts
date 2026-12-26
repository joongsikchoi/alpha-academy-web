// 투자 노트(실제 거래 직접 입력). 12-04 팀원 화면의 저장 모듈을 서버(/me/journal) 저장으로 바꾼 것.
import {tradingDay} from './dates'
import {newRef} from '../api/ref'
import {createJournal,deleteJournalRow,editJournal,listJournal,resetJournalRows,type JournalRow} from '../api/me'

export const journalKey='aa-personal-investment-journal-changed'
export const today=()=>tradingDay(new Date().toISOString())
export const sections=[
 {key:'reason',title:'01. 매매 이유',hint:'왜 이 종목을 매수하거나 매도했나요?',placeholder:'이번 매매를 결정하게 된 이유를 작성해 보세요.'},
 {key:'basis',title:'02. 판단 근거',hint:'어떤 정보와 투자 기준을 참고했나요?',placeholder:'기업 실적, 재무 정보, 시장 상황, 뉴스 등 참고한 내용을 기록해 보세요.'},
 {key:'plan',title:'03. 향후 계획',hint:'앞으로 어떤 기준으로 판단할 계획인가요?',placeholder:'추가로 확인할 정보나 앞으로 지키고 싶은 투자 기준을 작성해 보세요.'}
] as const
export type JournalFields={date:string;code:string;side:'매수'|'매도';price:number;qty:number;reason:string;basis:string;plan:string}
export type JournalEntry=JournalRow
export const format=(n:number)=>n.toLocaleString('ko-KR',{maximumFractionDigits:8})
export function valid(f:JournalFields){
 const timestamp=Date.parse(f.date+'T00:00:00Z')
 return Number.isFinite(timestamp)&&new Date(timestamp).toISOString().slice(0,10)===f.date&&f.date<=today()&&/^\d{6}$/.test(f.code)&&['매수','매도'].includes(f.side)&&f.price>0&&Number.isSafeInteger(f.qty)&&f.qty>0&&Number.isFinite(f.price*f.qty)&&f.price*f.qty<=Number.MAX_SAFE_INTEGER
}
const changed=()=>window.dispatchEvent(new Event(journalKey))
export const readJournal=():Promise<JournalEntry[]>=>listJournal()
/** id: 새 기록이면 폼이 만든 UUID(client_ref), 수정이면 서버 id. previous가 있으면 수정 */
export async function saveJournal(f:JournalFields,id:string,previous?:string){
 if(!valid(f))throw Error('거래 정보를 확인해 주세요.')
 if(previous)await editJournal(id,f,newRef(),previous);else await createJournal(f,id)
 changed()
}
export async function deleteJournal(record:JournalEntry){await deleteJournalRow(record.id,record.updated);changed()}
export async function resetJournal(){await resetJournalRows();changed()}
