// App-wide index status. Polls fast while a job runs; bumps `version` once the index
// has been (re)built so views can reload their data.
import { get, type Status } from './api';

export const app = $state<{ status: Status | null; version: number; error: string | null }>({
  status: null,
  version: 0,
  error: null,
});

let lastPhase = '';

async function poll() {
  try {
    const s = await get<Status>('/api/status');
    app.status = s;
    app.error = null;
    // The parse phase commits the whole gallery/messages index at once: reload views as
    // soon as it is over, without waiting for the (long) thumbnail phase.
    const before = ['scan', 'dedupe', 'parse'];
    if (before.includes(lastPhase) && !before.includes(s.index.phase)) app.version++;
    lastPhase = s.index.phase;
  } catch (e) {
    app.error = String(e);
  }
  const busy = app.status?.index.running || app.status?.combine.running;
  setTimeout(poll, busy ? 1500 : 8000);
}

export function refreshSoon() {
  setTimeout(async () => {
    try {
      app.status = await get<Status>('/api/status');
    } catch {
      /* next poll will retry */
    }
  }, 300);
}

poll();
