import {CheckVisual} from './CheckVisual'
import {Check} from './Activity'
import questions from './revised-questions.json'
import './revisedCheck.css'

const byAnchor = new Map(questions.map(q => [q.anchor,q]))

export function revisedCheck(id:string){
  const q=byAnchor.get(id)
  if(!q)return null
  return <Check key={id} embedded data={{question:q.question,choices:q.choices,answer:q.correctIndex,reason:q.explanation}}>
    <div className="checkMaterial">
      <p>{q.intro}</p>
      {q.visualId && <CheckVisual id={q.visualId}/>}
      {q.table && <div className="lcTable" tabIndex={0} role="region" aria-label={q.title+' 문제 자료'}>
        <table>
          <thead><tr>{q.table.headers.map(h=><th scope="col" key={h}>{h}</th>)}</tr></thead>
          <tbody>{q.table.rows.map(row=><tr key={row[0]}>{row.map((v,i)=><td key={i}>{v}</td>)}</tr>)}</tbody>
        </table>
      </div>}
    </div>
  </Check>
}
