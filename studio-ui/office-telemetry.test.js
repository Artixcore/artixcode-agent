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
