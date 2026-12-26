import React, { useEffect, useRef, useState } from 'react';
import brandLogo from './artixcode-logo.svg';
import { departments, officeSnapshot, roomStatus, visibleEvents, departmentEvents, advanceCursor, resolveQuality, QUALITY_MODES, EVENT_LABELS } from './office-telemetry.js';
import './office.css';

const nameOf = id => departments.find(d => d.id === id)?.name || 'Unassigned';
function loadQuality() {
  try { const value=localStorage.getItem('artix-office-quality'); return QUALITY_MODES.includes(value)?value:'auto'; }
  catch { return 'auto'; }
}
function useGraphicsQuality() {
  const [preference, setPreference] = useState(loadQuality);
  const [hints,setHints] = useState(()=>({reduced:matchMedia('(prefers-reduced-motion: reduce)').matches, width:innerWidth, hidden:document.hidden, cores:navigator.hardwareConcurrency, memory:navigator.deviceMemory}));
  const [slow,setSlow] = useState(false);
  useEffect(()=>{
    const mq=matchMedia('(prefers-reduced-motion: reduce)');
    const update=()=>setHints(h=>({...h,reduced:mq.matches,width:innerWidth,hidden:document.hidden}));
    mq.addEventListener('change',update); window.addEventListener('resize',update);document.addEventListener('visibilitychange',update);
    return ()=>{mq.removeEventListener('change',update);window.removeEventListener('resize',update);document.removeEventListener('visibilitychange',update);};
  },[]);
  useEffect(()=>{try{localStorage.setItem('artix-office-quality',preference);}catch{}},[preference]);
  const quality=resolveQuality(preference,{...hints,slow});
  // One bounded startup sample per mount, no background rendering loop.
  useEffect(()=>{
    if(preference!=='auto'||hints.reduced||hints.hidden||quality==='low')return;
    let frame, last, intervals=[];
    const sample=now=>{
      if(document.hidden)return;
      if(last!==undefined)intervals.push(now-last);
      last=now;
      if(intervals.length<24)frame=requestAnimationFrame(sample);
      else if(intervals.filter(n=>n>30).length>=8)setSlow(true);
    };
    frame=requestAnimationFrame(sample);
    return()=>cancelAnimationFrame(frame);
  },[preference,hints.reduced,hints.hidden,quality]);
  return {preference,setPreference,quality,reduced:hints.reduced,hidden:hints.hidden};
}

function useHandoffs(journal, connected) {
  const cursor=useRef(null);
  const latestJournal=useRef(journal);
  latestJournal.current=journal;
  const [pulses,setPulses]=useState([]);
  const timer=useRef(null);
  useEffect(()=>{
    const visibility=()=>{
      cursor.current=advanceCursor(null,latestJournal.current,connected).cursor;
      clearTimeout(timer.current);setPulses([]);
    };
    document.addEventListener('visibilitychange',visibility);
    return()=>{document.removeEventListener('visibilitychange',visibility);clearTimeout(timer.current);};
  },[connected]);
  useEffect(()=>{
    const before=cursor.current;
    const next=advanceCursor(before,journal,connected);
    cursor.current=next.cursor;
    if(!connected||!journal||document.hidden||before?.stream!==next.cursor?.stream||next.cursor?.latest<before?.latest){
      clearTimeout(timer.current);setPulses([]);return;
    }
    if(next.handoffs.length){
      setPulses(next.handoffs);
      clearTimeout(timer.current);
      timer.current=setTimeout(()=>setPulses([]),1800);
    }
  },[journal,connected]);
  return connected?pulses:[];
}

function Workstation({ department, status, onSelect }) {
  return <button type="button" className="office-desk desk-0 workstation-control" aria-label={'Inspect '+department.name+' workstation'} onClick={onSelect}>
    <span className="office-screen"/><span className="office-screen secondary-screen"/>
    <span className="office-keyboard"/><span className="office-chair"/>
    <span className="desk-light" data-active={status==='Assigned'}/>
  </button>;
}
function DecorativeDesk() {
  return <div className="office-desk desk-1" aria-hidden="true"><span className="office-screen"/><span className="office-screen secondary-screen"/><span className="office-keyboard"/><span className="office-chair"/></div>;
}
function OfficeRoom({ department,jobs,connected,selected,onSelect,onWorkstation }) {
  const status=roomStatus(jobs,connected), active=status==='Assigned', waiting=status==='Awaiting approval', core=department.id==='executive';
  return <div data-room={department.id} className={'office-room room-'+department.room+(selected?' room-selected':'')+(active?' room-active':'')+(waiting?' room-waiting':'')} style={{'--room-accent':department.accent}}>
    <button type="button" className="room-heading" aria-pressed={selected} aria-label={department.name+', '+status} onClick={onSelect}>
      <span className="room-title">{department.name}</span><span className="room-status"><i/>{status}</span>
    </button>
    <div className="room-interior">
      <div className="room-glass" aria-hidden="true"/><div className="room-floor" aria-hidden="true"/>
      <div className="room-lightbar" aria-hidden="true"/>
      {core?<div className="core-platform" aria-hidden="true"><div className="core-ring"/><div className="core-ring inner"/><div className="core-neurons"/><img src={brandLogo} alt=""/></div>:<><div className="room-equipment" aria-hidden="true"/><div className="office-plant plant-left" aria-hidden="true"/><div className="office-plant plant-right" aria-hidden="true"/></>}
      <Workstation department={department} status={status} onSelect={onWorkstation}/><DecorativeDesk/>
    </div>
    <span className="room-base" aria-hidden="true"/>
  </div>;
}

// Real room positions make the directional path work in every responsive layout.
function Pathways({ campus,pulses,quality }) {
  const [geometry,setGeometry]=useState(null);
  useEffect(()=>{
    const node=campus.current;if(!node)return;
    const measure=()=>{
      const box=node.getBoundingClientRect();
      const rooms=Object.fromEntries([...node.querySelectorAll('[data-room]')].map(el=>{
        const r=el.getBoundingClientRect();return [el.dataset.room,{x:r.left-box.left+r.width/2,y:r.top-box.top+r.height/2,w:r.width,h:r.height}];
      }));
      setGeometry({w:box.width,h:box.height,rooms});
    };
    measure();const observer=new ResizeObserver(measure);observer.observe(node);
    for(const el of node.querySelectorAll('[data-room]'))observer.observe(el);
    return()=>observer.disconnect();
  },[campus]);
  if(!geometry||!pulses.length)return null;
  const {w,h,rooms}=geometry;
  return <svg className="office-pathways" viewBox={'0 0 '+w+' '+h} aria-hidden="true">
    <defs><marker id="office-arrow" markerWidth="7" markerHeight="7" refX="5" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="#a2ffe4"/></marker></defs>
    {pulses.map(e=>{
      const a=rooms[e.from_role],b=rooms[e.role];if(!a||!b)return null;
      const dx=b.x-a.x,dy=b.y-a.y;
      const t1=Math.min((a.w/2)/Math.max(Math.abs(dx),.01),(a.h/2)/Math.max(Math.abs(dy),.01))*.84;
      const t2=Math.min((b.w/2)/Math.max(Math.abs(dx),.01),(b.h/2)/Math.max(Math.abs(dy),.01))*.84;
      const x1=a.x+dx*t1,y1=a.y+dy*t1,x2=b.x-dx*t2,y2=b.y-dy*t2;
      const vertical=Math.abs(dx)<Math.abs(dy);
      const path='M'+x1+' '+y1+' Q'+((x1+x2)/2+(vertical?16:0))+' '+((y1+y2)/2-(vertical?0:16))+' '+x2+' '+y2;
      return <g key={e.seq} data-handoff={e.from_role+'-'+e.role}><path className="path-trace" d={path} markerEnd="url(#office-arrow)"/>{quality!=='low'&&<path className="path-pulse" d={path} pathLength="100"/>}</g>;
    })}
  </svg>;
}

function Timeline({events, connected, scope, onScope, department, available}) {
  const list=(scope==='department'?departmentEvents(events,department.id):events).slice(-30).reverse();
  return <section className="office-timeline">
    <div className="office-timeline-head"><div><h2>Execution timeline</h2><small>{available?'This Studio session · latest 30 matching events':'Session event journal unavailable'}</small></div>
      <select aria-label="Timeline scope" value={scope} onChange={e=>onScope(e.target.value)}><option value="all">All departments</option><option value="department">Selected department</option></select></div>
    {!connected?<p>Connect to view execution events.</p>:!list.length?<p>No matching execution events recorded.</p>:<ol>{list.map(e=><li key={e.seq} className={'event-'+e.kind}>
      <span className="event-dot"/><div><strong>{EVENT_LABELS[e.kind]}</strong><small>{e.kind==='handoff'?nameOf(e.from_role)+' → '+nameOf(e.role):nameOf(e.role)} · {e.mode||'Workflow'} · {String(e.job).slice(0,8)}</small></div>
      <time dateTime={e.at}>{new Date(e.at).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'})}</time>
    </li>)}</ol>}
  </section>;
}

export default function VirtualOffice({jobs,journal,connected,onMissionControl,onStudio,onConversation,onNewTask}) {
  const [selected,setSelected]=useState('executive'),[scope,setScope]=useState('all'),[workstation,setWorkstation]=useState(false);
  const campus=useRef(null),inspector=useRef(null);
  const {preference,setPreference,quality,reduced,hidden}=useGraphicsQuality();
  const pulses=useHandoffs(journal,connected);
  const snapshot=officeSnapshot(jobs,connected),events=visibleEvents(journal,connected);
  const department=departments.find(d=>d.id===selected),roomJobs=snapshot.rooms[selected]||[],roomEvents=departmentEvents(events,selected);
  function select(id, inspect=false){
    setSelected(id);setWorkstation(inspect);
    if(inspect)requestAnimationFrame(()=>inspector.current?.scrollIntoView({block:'nearest',behavior:'auto'}));
  }
  return <div className={'virtual-office graphics-'+quality+(hidden?' office-hidden':'')} data-quality={quality}>
    <div className="office-top">
      <div className="office-brand"><img src={brandLogo} alt="Artixcode"/><div><h2>Virtual office</h2><small>Engineering workspace</small></div></div>
      <div className="office-stats" aria-label="Current queue totals">
        <div><span>Running</span><strong>{connected?snapshot.running.length:'–'}</strong></div>
        <div><span>Queued</span><strong>{connected?snapshot.queued.length:'–'}</strong></div>
        <div><span>Approvals</span><strong>{connected?snapshot.approvals.length:'–'}</strong></div>
      </div>
      <div className="office-controls"><label>Graphics<select aria-label="Graphics quality" value={preference} onChange={e=>setPreference(e.target.value)}>{QUALITY_MODES.map(q=><option key={q} value={q}>{q[0].toUpperCase()+q.slice(1)}</option>)}</select></label><small>{reduced?'Reduced motion':preference==='auto'?'Auto: '+quality:quality+' quality'}</small></div>
      <button type="button" onClick={onStudio}>Studio mode ↗</button>
    </div>
    <div className="office-world">
      <div ref={campus} className="office-campus" aria-label="Interactive engineering departments">
        <div className="campus-grid" aria-hidden="true"/><div className="campus-light" aria-hidden="true"/>
        {departments.map(d=><OfficeRoom key={d.id} department={d} jobs={snapshot.rooms[d.id]||[]} connected={connected} selected={selected===d.id} onSelect={()=>select(d.id)} onWorkstation={()=>select(d.id,true)}/>)}
        <div className="office-concourse" aria-hidden="true"><div className="concourse-garden"/><div className="concourse-sign"><img src={brandLogo} alt=""/><span>ARTIXCODE</span></div><i className="garden-tree one"/><i className="garden-tree two"/></div>
        <Pathways campus={campus} pulses={pulses} quality={quality}/>
      </div>
      <div className="office-legend"><span><i className="legend-active"/>Assigned</span><span><i className="legend-waiting"/>Approval</span><span><i/>Idle</span><span>{connected?'Paths indicate observed role handoffs':'Telemetry unavailable · Connect in Settings'}</span></div>
    </div>
    <div className="office-details">
      <div ref={inspector} className="office-inspect">
        <div className="office-inspect-title"><div><small>{workstation?'Selected workstation':'Selected department'}</small><h2>{department.name}</h2></div><span className="office-status-text" role="status">{roomStatus(roomJobs,connected)}</span></div>
        <p>{department.description}</p>
        <div className="department-monitor"><div><small>Running</small><strong>{connected?roomJobs.length:'–'}</strong></div><div><small>Approvals</small><strong>{connected?roomJobs.filter(j=>j.approval).length:'–'}</strong></div><div><small>Recent events</small><strong>{connected&&journal?roomEvents.length:'–'}</strong></div></div>
        {!connected?<p>Connect to your local Studio to view live job state.</p>:roomJobs.length?<ul>{roomJobs.map(job=><li key={job.id}><span>{job.mode} · {job.id.slice(0,8)}</span><strong>{job.approval?'Awaiting approval':'Running'}</strong></li>)}</ul>:<p>No running job assigned to this department.</p>}
        {connected&&snapshot.unknown.length>0&&<p>{snapshot.unknown.length} running job(s) without a reported department. See Mission control.</p>}
        <div className="office-actions"><button type="button" onClick={onMissionControl}>Mission control</button>{department.id==='chat'?<button type="button" onClick={onConversation}>Open conversations</button>:<button type="button" disabled={!connected} onClick={()=>onNewTask(department.mode)}>New task ↗</button>}</div>
        <small>Department figures reflect the local queue and retained event journal. Roles are sequential; assignment is not proof of inference or completed work.</small>
      </div>
      <Timeline events={events} connected={connected} scope={scope} onScope={setScope} department={department} available={Boolean(journal)}/>
    </div>
  </div>;
}
