import React, { useState } from 'react';
import brandLogo from './artixcode-logo.svg';
import { departments, officeSnapshot, roomStatus } from './office-telemetry.js';
import './office.css';

function Workstation({ variant = 0 }) {
  return <div className={'office-desk desk-' + variant}>
    <span className="office-screen"/><span className="office-screen secondary-screen"/>
    <span className="office-keyboard"/><span className="office-chair"/>
  </div>;
}
function OfficeRoom({ department, jobs, connected, selected, onSelect }) {
  const status = roomStatus(jobs, connected);
  const active = status === 'Assigned', waiting = status === 'Awaiting approval';
  const core = department.id === 'executive';
  return <button type="button" className={'office-room room-' + department.room + (selected ? ' room-selected' : '') + (active ? ' room-active' : '') + (waiting ? ' room-waiting' : '')}
    style={{'--room-accent': department.accent}} aria-pressed={selected}
    aria-label={department.name + ', ' + status} onClick={onSelect}>
    <div className="room-heading"><span className="room-title">{department.name}</span><span className="room-status"><i/>{status}</span></div>
    <div className="room-interior" aria-hidden="true">
      <div className="room-glass"/><div className="room-floor"/>
      {core ? <><div className="core-platform"><div className="core-ring"/><div className="core-ring inner"/><img src={brandLogo} alt=""/></div><Workstation variant={0}/><Workstation variant={1}/></> :
        <><Workstation variant={0}/><Workstation variant={1}/><div className="room-equipment"/><div className="office-plant plant-left"/><div className="office-plant plant-right"/></>}
    </div>
    <span className="room-base" aria-hidden="true"/>
  </button>;
}

export default function VirtualOffice({ jobs, connected, onMissionControl, onStudio, onConversation, onNewTask }) {
  const [selected, setSelected] = useState('executive');
  const snapshot = officeSnapshot(jobs, connected);
  const department = departments.find(d => d.id === selected);
  const roomJobs = snapshot.rooms[selected] || [];
  return <div className="virtual-office">
    <div className="office-top">
      <div className="office-brand"><img src={brandLogo} alt="Artixcode"/><div><h2>Virtual office</h2><small>Engineering workspace</small></div></div>
      <div className="office-stats" aria-label="Current queue totals">
        <div><span>Running</span><strong>{connected ? snapshot.running.length : '–'}</strong></div>
        <div><span>Queued</span><strong>{connected ? snapshot.queued.length : '–'}</strong></div>
        <div><span>Approvals</span><strong>{connected ? snapshot.approvals.length : '–'}</strong></div>
      </div>
      <button type="button" onClick={onStudio}>Studio mode ↗</button>
    </div>
    <div className="office-world">
      <div className="office-campus" aria-label="Interactive engineering departments">
        <div className="campus-grid" aria-hidden="true"/>
        {departments.map(d => <OfficeRoom key={d.id} department={d} jobs={snapshot.rooms[d.id] || []} connected={connected} selected={selected === d.id} onSelect={() => setSelected(d.id)}/>)}
        <div className="office-concourse" aria-hidden="true"><div className="concourse-garden"/><div className="concourse-sign"><img src={brandLogo} alt=""/><span>ARTIXCODE</span></div></div>
      </div>
      <div className="office-legend"><span><i className="legend-active"/>Assigned</span><span><i className="legend-waiting"/>Approval</span><span><i/>Idle</span><span>{connected ? 'Local queue telemetry' : 'Telemetry unavailable · Connect in Settings'}</span></div>
    </div>
    <div className="office-inspect">
      <div className="office-inspect-title"><div><small>Selected department</small><h2>{department.name}</h2></div><span className="office-status-text" role="status">{roomStatus(roomJobs, connected)}</span></div>
      <p>{department.description}</p>
      {!connected ? <p>Connect to your local Studio to view live job state.</p> : roomJobs.length ? <ul>{roomJobs.map(job => <li key={job.id}><span>{job.mode} · {job.id.slice(0,8)}</span><strong>{job.approval ? 'Awaiting approval' : 'Running'}</strong></li>)}</ul> : <p>No running job assigned to this department.</p>}
      {connected && snapshot.unknown.length > 0 && <p>{snapshot.unknown.length} running job(s) without a reported department. See Mission control.</p>}
      <div className="office-actions">
        <button type="button" onClick={onMissionControl}>Mission control</button>
        {department.id === 'chat' ? <button type="button" onClick={onConversation}>Open conversations</button> : <button type="button" disabled={!connected} onClick={() => onNewTask(department.mode)}>New task ↗</button>}
      </div>
      <small>Departments represent available workflow roles, not separate concurrent workers. Assignment is not proof of model inference or completed work.</small>
    </div>
  </div>;
}
