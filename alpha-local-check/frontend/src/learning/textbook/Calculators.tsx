type SliderProps={format?:(value:number)=>string;label:string;value:number;unit:string;min:number;max:number;step:number;change:(value:number)=>void}
export function Slider({label,value,unit,min,max,step,change,format}:SliderProps){
  const display=format??((n:number)=>n+unit)
  return <label className="slider">
    <span>{label}<b>{display(value)}</b></span>
    <input aria-label={label} type="range" disabled={min===max} min={min} max={max} step={step} value={value}
      aria-valuetext={display(value)} onChange={event=>change(event.target.valueAsNumber)}/>
    <small>{display(min)}<span>{display(max)}</span></small>
  </label>
}
