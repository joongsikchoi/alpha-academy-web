import lessons from './bookLessons.json'

export type Block =
 | {type:'markdown';text:string}
 | {type:'heading'|'text'|'purpose'|'emphasis'|'caution';text:string}
 | {type:'list';items:string[];numbered?:boolean}
 | {type:'image';url:string;alt:string;caption?:string}
 | {type:'table';headers:string[];rows:string[][]}
 | {type:'formula';expression:string;terms:string;example?:string}
 | {type:'bars';caption:string;items:{label:string;value:number}[];unit:string}
 | {type:'diagram';steps:string[]}
 | {type:'link';url:string;label:string}
export type Lesson={id:string;courseId:string;number:number;order:number;title:string;advanced:boolean;published:boolean;blocks:Block[]}
export const content:Record<string,Block[]>=Object.fromEntries(
 Object.entries(lessons).map(([id,text])=>[id,[{type:'markdown',text}]])
)
