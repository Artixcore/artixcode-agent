import test from 'node:test';
import assert from 'node:assert/strict';
import { officeSnapshot, roomStatus, departments } from './office-telemetry.js';

const jobs = [
  {id:'q', status:'queued', role:'backend'},
  {id:'a', status:'running', role:'security', approval:{id:'synthetic'}},
  {id:'b', status:'running', role:'delivery'},
  {id:'c', status:'finished', role:'qa'},
  {id:'d', status:'failed', role:'frontend'},
  {id:'e', status:'cancelled', role:'executive'},
  {id:'f', status:'running'},
];

test('uses only reported running roles, never queued or terminal jobs', () => {
  const s = officeSnapshot(jobs,true);
  assert.equal(s.running.length,3);
  assert.equal(s.queued.length,1);
  assert.deepEqual(s.approvals.map(j=>j.id),['a']);
  assert.deepEqual(s.rooms.security.map(j=>j.id),['a']);
  assert.deepEqual(s.rooms.delivery.map(j=>j.id),['b']);
  for (const d of departments.filter(d=>!['security','delivery'].includes(d.id))) assert.deepEqual(s.rooms[d.id],[]);
  assert.deepEqual(s.unknown.map(j=>j.id),['f']);
});
test('approval takes precedence and idle does not imply provider readiness', () => {
  const s = officeSnapshot(jobs,true);
  assert.equal(roomStatus(s.rooms.security,true),'Awaiting approval');
  assert.equal(roomStatus(s.rooms.delivery,true),'Assigned');
  assert.equal(roomStatus(s.rooms.qa,true),'Idle');
});
test('disconnect discards all previous live state', () => {
  const s = officeSnapshot(jobs,false);
  assert.deepEqual(s,{running:[],queued:[],approvals:[],rooms:{},unknown:[]});
  assert.equal(roomStatus(jobs,false),'Unavailable');
});
test('role transition moves the assignment, terminal state clears it', () => {
  const job={id:'x',status:'running',role:'executive'};
  assert.equal(officeSnapshot([job],true).rooms.executive.length,1);
  job.role='architect';
  assert.equal(officeSnapshot([job],true).rooms.executive.length,0);
  assert.equal(officeSnapshot([job],true).rooms.architect.length,1);
  job.status='finished';
  assert.equal(officeSnapshot([job],true).running.length,0);
});

import { visibleEvents, departmentEvents, advanceCursor, resolveQuality } from './office-telemetry.js';
const handoff = (seq,from_role='executive',role='backend')=>({seq,from_role,role,kind:'handoff',job:'test',mode:'team'});
test('server journal seeds without replay and emits only new real handoffs',()=>{
  const initial={stream:'one',latest:2,events:[handoff(2)]};
  const a=advanceCursor(null,initial,true);
  assert.deepEqual(a.handoffs,[]);
  const b=advanceCursor(a.cursor,{stream:'one',latest:5,events:[handoff(2),handoff(3),{seq:4,kind:'approval_requested',role:'backend'},handoff(5,'backend','executive')]},true);
  assert.deepEqual(b.handoffs.map(e=>e.seq),[3,5]);
  const stale=advanceCursor(b.cursor,initial,true);
  assert.deepEqual(stale.cursor,b.cursor);
  assert.deepEqual(stale.handoffs,[]);
  assert.deepEqual(advanceCursor(stale.cursor,{stream:'one',latest:5,events:[handoff(5)]},true).handoffs,[]);
});
test('disconnect and restart never replay historical events',()=>{
  const j={stream:'one',latest:2,events:[handoff(2)]};
  const a=advanceCursor(null,j,true);
  const b=advanceCursor(a.cursor,j,false);
  assert.equal(b.cursor,null);
  assert.deepEqual(advanceCursor(b.cursor,j,true).handoffs,[]);
  assert.deepEqual(advanceCursor(a.cursor,{stream:'two',latest:7,events:[handoff(7)]},true).handoffs,[]);
  assert.deepEqual(visibleEvents(j,false),[]);
});
test('unknown roles, identical owners and non-handoffs cannot animate',()=>{
  const a=advanceCursor({stream:'one',latest:0},{stream:'one',latest:5,events:[handoff(1,'unknown'),handoff(2,'backend','backend'),{seq:3,kind:'queued'},handoff(4),handoff(5)]},true);
  assert.deepEqual(a.handoffs.map(e=>e.seq),[4,5]);
});
test('department event history includes transfers to and from a role',()=>{
  assert.deepEqual(departmentEvents([handoff(1),handoff(2,'backend','qa'),handoff(3,'qa','security')],'backend').map(e=>e.seq),[1,2]);
});
test('quality selection honors motion, explicit quality, hardware and measured slowness',()=>{
  assert.equal(resolveQuality('high',{reduced:true}),'low');
  assert.equal(resolveQuality('high',{cores:2}),'high');
  assert.equal(resolveQuality('auto',{cores:4}),'low');
  assert.equal(resolveQuality('auto',{slow:true}),'low');
  assert.equal(resolveQuality('auto',{width:390}),'low');
  assert.equal(resolveQuality('auto',{cores:8,memory:16}),'balanced');
});
test('handoff burst is bounded and unsupported event kinds are excluded',()=>{
  const events=Array.from({length:10},(_,i)=>handoff(i+1));events.push({seq:11,kind:'other'});
  assert.equal(visibleEvents({events},true).length,10);
  const result=advanceCursor({stream:'one',latest:0},{stream:'one',latest:11,events},true);
  assert.deepEqual(result.handoffs.map(e=>e.seq),[7,8,9,10]);
});
