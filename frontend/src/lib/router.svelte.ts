// Minimal hash router: #/gallery, #/messages/12?m=345, #/search?q=...

function parse() {
  const raw = location.hash.slice(1) || '/gallery';
  const [path, qs] = raw.split('?');
  return { path, params: new URLSearchParams(qs ?? '') };
}

export const route = $state(parse());

window.addEventListener('hashchange', () => {
  const r = parse();
  route.path = r.path;
  route.params = r.params;
});

export function go(path: string, params?: Record<string, string | number | null | undefined>) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== null && v !== undefined && v !== '') q.set(k, String(v));
  }
  const s = q.toString();
  location.hash = s ? `${path}?${s}` : path;
}

/** Update the query string without adding a history entry. */
export function replaceParams(params: Record<string, string | number | null | undefined>) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== '') q.set(k, String(v));
  }
  const s = q.toString();
  history.replaceState(null, '', `#${route.path}${s ? `?${s}` : ''}`);
  route.params = q;
}
