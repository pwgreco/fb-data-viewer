<script lang="ts">
  // One conversation, loaded in windows: newest first by default, or centred on a
  // message (?m=) when opened from search or the lightbox. Scrolling up/down loads more.
  import { tick } from 'svelte';
  import {
    get,
    fileUrl,
    fmtDate,
    thumbUrl,
    type Attachment,
    type Message,
    type MessagePage,
    type Thread,
  } from './api';
  import Lightbox from './Lightbox.svelte';

  interface Props {
    threadId: number;
    focus: number | null;
    owner: string | null;
  }
  let { threadId, focus, owner }: Props = $props();

  let thread = $state<Thread | null>(null);
  let msgs = $state<Message[]>([]);
  let hasOlder = $state(false);
  let hasNewer = $state(false);
  let busy = false;
  let box = $state<HTMLDivElement>();
  let lightbox = $state<number | null>(null);

  let galleryIds = $derived(
    msgs.flatMap((m) =>
      (m.attachments ?? [])
        .filter((a) => a.media_id !== undefined && (a.type === 'photo' || a.type === 'gif' || a.type === 'video'))
        .map((a) => a.media_id as number),
    ),
  );
  let isGroup = $derived((thread?.participants.length ?? 0) > 2);

  async function init() {
    thread = await get<Thread>(`/api/threads/${threadId}`);
    const page = await get<MessagePage>(`/api/threads/${threadId}/messages`, {
      around: focus ?? undefined,
      limit: 100,
    });
    msgs = page.messages;
    hasOlder = page.has_older;
    hasNewer = page.has_newer;
    await tick();
    if (!box) return;
    const target = focus ? box.querySelector(`[data-id="${focus}"]`) : null;
    if (target) target.scrollIntoView({ block: 'center' });
    else box.scrollTop = box.scrollHeight;
  }

  $effect(() => {
    void threadId;
    init();
  });

  async function older() {
    if (busy || !hasOlder || !box || !msgs.length) return;
    busy = true;
    const page = await get<MessagePage>(`/api/threads/${threadId}/messages`, {
      before: msgs[0].id,
      limit: 100,
    });
    const prevHeight = box.scrollHeight;
    msgs = [...page.messages, ...msgs];
    hasOlder = page.has_older;
    await tick();
    box.scrollTop += box.scrollHeight - prevHeight; // keep the view where it was
    busy = false;
  }

  async function newer() {
    if (busy || !hasNewer || !msgs.length) return;
    busy = true;
    const page = await get<MessagePage>(`/api/threads/${threadId}/messages`, {
      after: msgs[msgs.length - 1].id,
      limit: 100,
    });
    msgs = [...msgs, ...page.messages];
    hasNewer = page.has_newer;
    busy = false;
  }

  function onscroll() {
    if (!box) return;
    if (box.scrollTop < 400) older();
    if (box.scrollHeight - box.scrollTop - box.clientHeight < 400) newer();
  }

  function newDay(i: number): boolean {
    if (i === 0) return true;
    return new Date(msgs[i].ts * 1000).toDateString() !== new Date(msgs[i - 1].ts * 1000).toDateString();
  }

  function showSender(i: number): boolean {
    const m = msgs[i];
    if (!isGroup || m.sender === owner) return false;
    return i === 0 || msgs[i - 1].sender !== m.sender || newDay(i);
  }

  function openMedia(a: Attachment) {
    const i = galleryIds.indexOf(a.media_id as number);
    if (i >= 0) lightbox = i;
  }

  function duration(s: number): string {
    if (!s) return 'Missed call';
    const m = Math.floor(s / 60);
    return `Call · ${m ? `${m}m ` : ''}${s % 60}s`;
  }

  function time(ts: number): string {
    return new Date(ts * 1000).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  }
</script>

<div class="view">
  <header>
    <div class="title">{thread?.title ?? 'Conversation'}</div>
    {#if thread}
      <div class="muted small">
        {thread.participants.join(', ')} · {thread.count.toLocaleString()} messages ·
        {fmtDate(thread.first_ts)} – {fmtDate(thread.last_ts)}
      </div>
    {/if}
  </header>
  <div class="scroll" bind:this={box} {onscroll}>
    {#if hasOlder}<div class="muted center small">Loading earlier messages…</div>{/if}
    {#each msgs as m, i (m.id)}
      {#if newDay(i)}<div class="day">{fmtDate(m.ts)}</div>{/if}
      {@const mine = m.sender === owner}
      <div class="msg" class:mine class:focus={m.id === focus} data-id={m.id}>
        {#if showSender(i)}<div class="sender">{m.sender}</div>{/if}
        <div class="bubble-wrap" title={fmtDate(m.ts, true)}>
          {#if m.unsent}
            <div class="bubble faint">Message unsent</div>
          {/if}
          {#if m.content}
            <div class="bubble">{m.content}</div>
          {/if}
          {#if m.share?.link}
            <a class="bubble share" href={m.share.link} target="_blank" rel="noreferrer noopener"
              >{m.share.text || m.share.link}</a
            >
          {/if}
          {#if m.call_duration !== undefined}
            <div class="bubble faint">📞 {duration(m.call_duration)}</div>
          {/if}
          {#each m.attachments ?? [] as a, ai (ai)}
            {#if a.missing}
              <div class="bubble faint">({a.type} not in export)</div>
            {:else if (a.type === 'photo' || a.type === 'gif') && a.media_id !== undefined}
              <button class="media" onclick={() => openMedia(a)}>
                <img src={thumbUrl(a.media_id)} alt="" loading="lazy" />
              </button>
            {:else if a.type === 'video' && a.file !== undefined}
              <!-- svelte-ignore a11y_media_has_caption -->
              <video
                class="media"
                controls
                preload="none"
                poster={a.media_id !== undefined ? thumbUrl(a.media_id) : undefined}
                src={fileUrl(a.file)}
              ></video>
            {:else if a.type === 'audio' && a.file !== undefined}
              <audio controls preload="none" src={fileUrl(a.file)}></audio>
            {:else if a.type === 'sticker' && a.file !== undefined}
              <img class="sticker" src={fileUrl(a.file)} alt="sticker" loading="lazy" />
            {:else if a.file !== undefined}
              <a class="bubble share" href={fileUrl(a.file)} download={a.name}>📎 {a.name}</a>
            {/if}
          {/each}
          {#if m.reactions?.length}
            <div class="reactions" title={m.reactions.map((r) => `${r.actor}: ${r.reaction}`).join('\n')}>
              {m.reactions.map((r) => r.reaction).join(' ')}
            </div>
          {/if}
        </div>
        <div class="time muted">{time(m.ts)}</div>
      </div>
    {/each}
    {#if hasNewer}<div class="muted center small">Loading later messages…</div>{/if}
  </div>
</div>

{#if lightbox !== null}
  <Lightbox
    index={lightbox}
    count={galleryIds.length}
    load={async (i) => galleryIds[i]}
    onclose={() => (lightbox = null)}
    onnavigate={(i) => (lightbox = i)}
  />
{/if}

<style>
  .view {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  header {
    padding: 12px 20px;
    border-bottom: 1px solid var(--line);
  }
  .title {
    font-weight: 600;
    font-size: 16px;
  }
  .small {
    font-size: 12px;
  }
  .center {
    text-align: center;
    padding: 8px;
  }
  .scroll {
    flex: 1;
    overflow-y: auto;
    padding: 12px 20px 24px;
  }
  .day {
    text-align: center;
    font-size: 12px;
    color: var(--muted);
    margin: 18px 0 8px;
  }
  .msg {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    margin: 2px 0;
  }
  .msg.mine {
    align-items: flex-end;
  }
  .sender {
    font-size: 12px;
    color: var(--muted);
    margin: 8px 0 2px 12px;
  }
  .bubble-wrap {
    display: flex;
    flex-direction: column;
    gap: 3px;
    align-items: inherit;
    max-width: min(70%, 560px);
  }
  .bubble {
    background: var(--theirs);
    padding: 8px 12px;
    border-radius: 18px;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .mine .bubble {
    background: var(--mine);
  }
  .bubble.faint {
    background: transparent;
    border: 1px solid var(--line);
    color: var(--muted);
    font-style: italic;
  }
  .share {
    text-decoration: underline;
    color: inherit;
  }
  .media {
    padding: 0;
    border: 0;
    border-radius: 14px;
    overflow: hidden;
    background: var(--panel-2);
    max-width: 280px;
  }
  .media img {
    display: block;
    max-width: 280px;
    max-height: 280px;
  }
  video.media {
    max-height: 320px;
  }
  .sticker {
    width: 96px;
    height: 96px;
    object-fit: contain;
  }
  .reactions {
    font-size: 13px;
    background: var(--panel-2);
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 0 6px;
    margin-top: -6px;
  }
  .time {
    font-size: 11px;
    height: 0;
    overflow: hidden;
    transition: height 0.1s;
  }
  .msg:hover .time {
    height: 16px;
  }
  .msg.focus .bubble {
    outline: 2px solid #f5c84c;
  }
</style>
