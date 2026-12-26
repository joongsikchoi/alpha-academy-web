import type {Investor} from './investors'
import buffett from './profiles/warren-buffett'
import dalio from './profiles/ray-dalio'
import wood from './profiles/cathie-wood'
import burry from './profiles/michael-burry'
import dennis from './profiles/richard-dennis'
import asness from './profiles/cliff-asness'

export type Entry={title:string;text:string}
export type Term={name:string;english:string;meaning:string;reference:string}
export type StudyCase={title:string;type:'투자 판단 사례'|'실패 및 한계 사례';period:string;details:Entry[];origin:string}
type DataTable={headers:string[];rows:string[][];description:string}
export interface Research{
 biography:Entry[];philosophy:Entry;questions:string[];criteria:DataTable;traits:Entry[];summary:Entry
 strategy:Entry[];rules:DataTable|null;caseIntro:string;cases:StudyCase[];termsIntro:string;terms:Term[];sources:Entry[]
}
const profiles:Record<string,Research>={'warren-buffett':buffett,'ray-dalio':dalio,'cathie-wood':wood,'michael-burry':burry,'richard-dennis':dennis,'cliff-asness':asness}
export const palette=['#E7EDF6','#E5F1F0','#F8EAF1','#F8EFE5','#EFEBF6','#EAEEF0']
export function researchFor(p:Investor){return profiles[p.id]}
