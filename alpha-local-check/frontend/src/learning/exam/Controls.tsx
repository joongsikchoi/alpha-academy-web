import {materialUrls} from './materials'
import {useEffect,useRef,useState,type ReactNode} from 'react'
import {Check,ZoomIn} from 'lucide-react'
import {pairAnswers,type Item,type Answer} from './model'

export function Modal({title,children,close}:{title:string;children:ReactNode;close:()=>void}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const el=ref.current!;el.showModal();return ()=>el.close()},[])
 return <dialog ref={ref} className="exModal" aria-label={title} onCancel={e=>{e.preventDefault();close()}}>
 <h2>{title}</h2>{children}</dialog>
}
export function TradeRecord(){
 const rows=[
 ['10.02','크로마텍','매수','커뮤니티에서 다음 주에 대형 계약 발표가 난다는 글을 봤다'],
 ['10.05','루멘바이오','매수','일주일 만에 40% 올랐다. 더 오르기 전에 들어가야 할 것 같다'],
 ['10.12','루멘바이오','추가 매수','산 가격보다 15% 떨어졌다. 더 사서 평균 단가를 낮추자'],
 ['10.20','노바식품','전량 매도','+5%라 일단 확정했다. 루멘바이오는 −25%지만 언젠가 돌아오겠지'],
 ['10.31','—','계좌 점검','계좌 금액의 85%가 루멘바이오에 들어가 있다']]
 return <div className="exLedger"><strong>내 매매 기록 (20X6년 10월)</strong><p>가상 계좌의 거래 메모 · 종목은 모두 가상</p><table><thead><tr>{['날짜','종목','거래','그때 적어둔 메모'].map(t=><th key={t}>{t}</th>)}</tr></thead><tbody>{rows.map(row=><tr key={row[0]}>{row.map((v,i)=><td key={i}>{v}</td>)}</tr>)}</tbody></table><small>교육용 가상 데이터 · 등장하는 회사와 종목은 모두 가상이며 숫자는 설명을 위해 만든 것입니다</small></div>
}
export function Material({image}:{image:string}){
 const [zoom,set]=useState(false)
 const [failed,setFailed]=useState(false)
 if(failed)return <p role="status">문제 참고 이미지 준비 중</p>
 const content=image==='trade-record'?<TradeRecord/>:<img onError={()=>setFailed(true)} src={materialUrls[image]??image} alt="문제 참고 자료"/>
 return <section className="exMaterial">{content}<button className="secondary" onClick={()=>set(true)}><ZoomIn size={16}/> 확대 보기</button>
 {zoom&&<Modal title="참고 자료 확대 보기" close={()=>set(false)}><div className="exZoom">{content}</div><button className="secondary" onClick={()=>set(false)}>닫기</button></Modal>}</section>
}
export function PromptText({text}:{text:string}){
 return <>{text.split(/<u>(.*?)<\/u>/g).map((part,i)=>i%2?<u key={i}>{part}</u>:part)}</>
}
export const typeNames={choice:'객관식',short:'단답형',match:'연결형',multi:'복수 빈칸형'}
export function AnswerField({item:q,value,change,showFieldLabels}:{showFieldLabels?:boolean;item:Item;value?:Answer;change:(a:Answer)=>void}){
 if(q.type==='multi')return <>{q.fields!.map(f=><label className="exShort" key={f.id}><b>({f.id}) {showFieldLabels||f.id.endsWith('a')||f.id.endsWith('b')?f.label:'답변'}{f.grading.kind==='number'&&f.grading.unit&&' ('+f.grading.unit+')'}</b><input aria-label={f.label} value={pairAnswers(value)[f.id]??''} onChange={e=>change({...pairAnswers(value),[f.id]:e.target.value})}/></label>)}</>
 if(q.type==='short')return <label className="exShort"><b>나의 답변{q.grading?.kind==='number'&&q.grading.unit&&' ('+q.grading.unit+')'}</b><input value={typeof value==='string'?value:''} placeholder="정답을 입력하세요." onChange={e=>change(e.target.value)}/><small>{q.sourceNumber&&q.grading?.kind==='unorderedSet'
 ?'두 답은 순서와 관계없이 쉼표(,), 슬래시(/), 가운뎃점(·), 및, 와, 과 중 하나로 구분해 주세요. 공백만으로는 구분되지 않아요.'
 :'띄어쓰기 및 영문 대소문자는 채점에 영향을 주지 않습니다.'}</small></label>
 if(q.type==='match'){
  const pairs=pairAnswers(value)
  return <><h3>{q.stem?'항목별 답변':'날짜별 답변'}</h3>{q.pairs!.map(p=><label className="exPair" key={p.label}><b>{p.label}</b><select value={pairs[p.label]||''} onChange={e=>change({...pairs,[p.label]:e.target.value})}><option value="">{q.stem?'보기 선택':'해당하는 함정 선택'}</option>{q.choices!.map(o=><option key={o.id} value={o.id} disabled={Object.values(pairs).includes(o.id)&&pairs[p.label]!==o.id}>{o.text}</option>)}</select></label>)}<small>{Object.values(pairs).filter(Boolean).length} / {q.pairs!.length}개 선택</small></>
 }
 return <>{q.choices!.map((o,i)=><button key={o.id} className="lcChoice" aria-pressed={value===o.id} onClick={()=>change(value===o.id?'':o.id)}><b>{i+1}</b><span>{o.text}</span>{value===o.id&&<Check size={17}/>}</button>)}</>
}

export function splitPrompt(q:Item){
 const text=q.stem??q.text
 const [question,...rows]=text.split('\n')
 if(q.type!=='choice'||rows.length<2||!q.choices?.length||
    !rows.every(row=>/^[ㄱ-ㅎ]\.\s+\S/.test(row))||
    !q.choices.every(o=>/^[ㄱ-ㅎ](?:,\s*[ㄱ-ㅎ])*$/.test(o.text)&&o.text.split(/,\s*/).every(k=>rows.some(r=>r.startsWith(k+'.'))))){
  return {question:text,rows:[]}
 }
 return {question,rows}
}

export function Statements({rows}:{rows:string[]}){
 return <div className="examStatements"><strong>보기</strong>
  {rows.map(row=><div key={row} className="statementRow"><span>{row.slice(0,2)}</span><span>{row.slice(2)}</span></div>)}
 </div>
}

export function CaseText({text}:{text:string}){
 const [title,...lines]=text.split('\n')
 return <div className="examCase"><strong>{title}</strong>
  {lines.map(line=>{
   const market=line.match(/^(시장 자료 [^:]+:) (.+)$/)
   return market?<div key={line}><strong>{market[1]}</strong>{market[2].split(/(?<=,) /).map(value=><span key={value}>{value}</span>)}</div>:
    <div key={line}>{line.split(/(?<=\.) |(?=\(단위:)/).map(sentence=><span key={sentence}>{sentence}</span>)}</div>
  })}
 </div>
}
