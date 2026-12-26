import {useState} from 'react'
import {getRun} from './data'
import {SimulationStart} from './Start'
import {SimulationSession} from './Session'
import {SimulationResult} from './Result'
import {simHome} from './Common'
import './sim.css'
function RunScreen({id}:{id:string}){
 const [reveal,setReveal]=useState(false),run=getRun(id)
 if(!run)return <main className="sim"><h1>기록을 찾을 수 없습니다.</h1><a href={simHome}>과거 시뮬레이션으로 돌아가기</a></main>
 return run.status==='완료'?<SimulationResult run={run} reveal={reveal}/>:<SimulationSession initial={run} onSubmit={()=>{window.scrollTo(0,0);setReveal(true)}}/>
}
export function HistoricalSimulationPage(){
 const id=new URLSearchParams(location.hash.split('?')[1]).get('run')
 return id?<RunScreen key={id} id={id}/>:<SimulationStart/>
}
