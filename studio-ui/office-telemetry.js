// The office is a view of the existing local job queue, not a new scheduler.
export const departments = [
  { id: 'architect', name: 'Architecture', accent: '#9db2ff', room: 'architecture', mode: 'architecture', description: 'Repository architecture and module boundaries.' },
  { id: 'backend', name: 'Backend engineering', accent: '#50d7bf', room: 'backend', mode: 'team', description: 'Backend implementation reviews and data integrity.' },
  { id: 'frontend', name: 'Frontend engineering', accent: '#bca2ff', room: 'frontend', mode: 'team', description: 'Interface behavior, accessibility and API contracts.' },
  { id: 'security', name: 'Security', accent: '#eac179', room: 'security', mode: 'security', description: 'Security review and authorization risks.' },
  { id: 'executive', name: 'Command center', accent: '#71e5c0', room: 'executive', mode: 'team', description: 'Executive orchestration and specialist assignment.' },
  { id: 'qa', name: 'Quality assurance', accent: '#70b9ff', room: 'qa', mode: 'audit', description: 'Regression test design and acceptance criteria.' },
  { id: 'chat', name: 'Collaborative engineering', accent: '#f0a7cd', room: 'chat', description: 'Direct conversations with the configured chat role.' },
  { id: 'delivery', name: 'Development & delivery', accent: '#a7d989', room: 'delivery', mode: 'proposal', description: 'Proposal and controlled development workflows, including human approvals.' },
];

export function officeSnapshot(jobs, connected) {
  if (!connected) return { running: [], queued: [], approvals: [], rooms: {}, unknown: [] };
  const running = jobs.filter(job => job.status === 'running');
  const queued = jobs.filter(job => job.status === 'queued');
  const approvals = running.filter(job => Boolean(job.approval));
  const rooms = Object.fromEntries(departments.map(({id}) => [id, running.filter(job => job.role === id)]));
  return { running, queued, approvals, rooms, unknown: running.filter(job => !departments.some(d => d.id === job.role)) };
}

export function roomStatus(roomJobs, connected) {
  if (!connected) return 'Unavailable';
  if (roomJobs.some(job => job.approval)) return 'Awaiting approval';
  if (roomJobs.length) return 'Assigned';
  return 'Idle';
}

export const EVENT_LABELS = Object.freeze({
  queued: 'Queued', started: 'Execution started', assigned: 'Role assigned',
  handoff: 'Role handoff', approval_requested: 'Approval requested',
  approval_granted: 'Approval granted', approval_declined: 'Approval declined',
  approval_timed_out: 'Approval timed out', approval_cancelled: 'Approval cancelled',
  stop_requested: 'Stop requested', finished: 'Workflow ended', failed: 'Workflow failed',
  cancelled: 'Workflow cancelled',
});

export function visibleEvents(journal, connected) {
  if (!connected || !journal || !Array.isArray(journal.events)) return [];
  return journal.events.filter(e => Object.hasOwn(EVENT_LABELS, e.kind)).slice(-256);
}

export function departmentEvents(events, id) {
  return events.filter(e => e.role === id || e.from_role === id);
}

// A reconnect, new browser view or restarted server seeds the cursor without replay.
export function advanceCursor(cursor, journal, connected) {
  if (!connected || !journal || typeof journal.stream !== 'string' || !Number.isSafeInteger(journal.latest))
    return { cursor:null, handoffs:[] };
  const next = {stream:journal.stream, latest:journal.latest};
  if (!cursor || cursor.stream !== next.stream) return {cursor:next, handoffs:[]};
  if (next.latest <= cursor.latest) return {cursor, handoffs:[]};
  const ids = new Set(departments.map(d=>d.id));
  const handoffs = visibleEvents(journal,true).filter(e =>
    e.seq > cursor.latest && e.seq <= next.latest && e.kind === 'handoff' &&
    e.from_role !== e.role && ids.has(e.from_role) && ids.has(e.role));
  return {cursor:next, handoffs:handoffs.slice(-4)};
}

export const QUALITY_MODES = ['auto','low','balanced','high'];
export function resolveQuality(preference, { reduced=false, cores=0, memory=0, width=1200, slow=false }={}) {
  if (reduced) return 'low';
  if (preference !== 'auto' && QUALITY_MODES.includes(preference)) return preference;
  if (slow || (cores > 0 && cores <= 4) || (memory > 0 && memory <= 4) || width < 600) return 'low';
  return 'balanced';
}
