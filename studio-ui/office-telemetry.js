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
