// Typed access to the backend API, plus small formatting helpers.

export type Kind = 'image' | 'video';

export interface MediaItem {
  id: number;
  kind: Kind;
  source: string;
  ts: number | null;
  file_id: number;
  w: number | null;
  h: number | null;
  dups: number;
  caption: string | null;
}

export interface MediaContext {
  source: string;
  type: 'message' | 'post' | 'album' | 'none';
  caption: string | null;
  ts: number | null;
  message_id?: number;
  thread_id?: number;
  thread_title?: string | null;
  sender?: string | null;
  text?: string | null;
  post_kind?: string;
  title?: string | null;
  album?: string | null;
}

export interface MediaDetail extends MediaItem {
  contexts: MediaContext[];
  locations: { container: string; path: string }[];
}

export interface Bucket {
  ym: string | null;
  count: number;
  offset: number;
}

export interface Thread {
  id: number;
  title: string | null;
  folder: string;
  participants: string[];
  count: number;
  first_ts: number | null;
  last_ts: number | null;
}

export interface Attachment {
  type: 'photo' | 'video' | 'gif' | 'audio' | 'file' | 'sticker';
  file?: number;
  media_id?: number;
  mime?: string;
  name?: string;
  missing?: boolean;
}

export interface Message {
  id: number;
  ts: number;
  sender: string | null;
  content: string | null;
  attachments?: Attachment[];
  reactions?: { reaction: string; actor: string }[];
  share?: { link: string | null; text: string | null };
  call_duration?: number;
  unsent?: boolean;
}

export interface MessagePage {
  messages: Message[];
  has_older: boolean;
  has_newer: boolean;
}

export interface SearchHit {
  kind: string;
  id: number;
  ts: number | null;
  person: string | null;
  snippet: string;
  thread_id?: number;
  thread_title?: string | null;
  media?: number[];
}

export interface JobProgress {
  running: boolean;
  phase: string;
  done: number;
  total: number;
  detail: string;
  error: string | null;
  result: Record<string, unknown>;
}

export interface Status {
  data_dir: string;
  index: JobProgress;
  combine: JobProgress;
  counts: Record<string, number>;
  dupes: { groups: number; redundant_files: number; redundant_bytes: number };
  video_cache: { bytes: number; cap: number };
}

type Params = Record<string, string | number | boolean | null | undefined>;

function query(params?: Params): string {
  if (!params) return '';
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== '') q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : '';
}

export async function get<T>(path: string, params?: Params): Promise<T> {
  const r = await fetch(path + query(params));
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}: ${await r.text()}`);
  return (await r.json()) as T;
}

export async function post<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) {
    let detail = r.statusText;
    try {
      detail = (await r.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new Error(String(detail));
  }
  return (await r.json()) as T;
}

export const thumbUrl = (mediaId: number) => `/thumb/${mediaId}`;
export const fileUrl = (fileId: number) => `/file/${fileId}`;

export const SOURCE_LABELS: Record<string, string> = {
  posts: 'Posts',
  albums: 'Albums',
  profile: 'Profile & cover',
  stories: 'Stories',
  videos: 'Videos',
  messages: 'Messenger',
  other: 'Other',
};

export function fmtDate(ts: number | null | undefined, time = false): string {
  if (!ts) return 'Unknown date';
  const d = new Date(ts * 1000);
  const opts: Intl.DateTimeFormatOptions = { year: 'numeric', month: 'short', day: 'numeric' };
  if (time) Object.assign(opts, { hour: 'numeric', minute: '2-digit' });
  return d.toLocaleString(undefined, opts);
}

export function fmtMonth(ym: string | null): string {
  if (!ym) return 'Unknown date';
  const [y, m] = ym.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString(undefined, {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

export function fmtBytes(n: number): string {
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024;
    i++;
  }
  return `${i === 0 ? n : n.toFixed(1)} ${units[i]}`;
}

/** Escape HTML, then turn the search API's \x02/\x03 markers into <mark>. */
export function snippetHtml(s: string): string {
  const esc = s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  return esc.replaceAll('\x02', '<mark>').replaceAll('\x03', '</mark>');
}
