<script lang="ts">
  // Full-screen viewer. Works over any ordered list: `load(i)` returns the media id at
  // position i (the gallery fetches pages on demand; Messenger passes a fixed list).
  import {
    get,
    fileUrl,
    fmtDate,
    SOURCE_LABELS,
    type MediaDetail,
  } from './api';

  interface Props {
    index: number;
    count: number;
    load: (i: number) => Promise<number | undefined>;
    onclose: () => void;
    onnavigate: (i: number) => void;
  }

  let { index, count, load, onclose, onnavigate }: Props = $props();

  let detail = $state<MediaDetail | null>(null);
  let error = $state<string | null>(null);
  let showInfo = $state(true);
  let req = 0;

  $effect(() => {
    const i = index;
    const r = ++req;
    error = null;
    load(i)
      .then((id) => (id === undefined ? null : get<MediaDetail>(`/api/media/${id}`)))
      .then((d) => {
        if (r === req) detail = d;
      })
      .catch((e) => {
        if (r === req) error = String(e);
      });
  });

  function step(d: number) {
    const i = index + d;
    if (i >= 0 && i < count) onnavigate(i);
  }

  function onkey(e: KeyboardEvent) {
    if (e.key === 'Escape') onclose();
    else if (e.key === 'ArrowLeft') step(-1);
    else if (e.key === 'ArrowRight') step(1);
    else if (e.key === 'i') showInfo = !showInfo;
  }
</script>

<svelte:window onkeydown={onkey} />

<div class="lb" role="dialog" aria-modal="true" aria-label="Media viewer">
  <div class="stage">
    <button class="close" onclick={onclose} aria-label="Close">✕</button>
    <button class="nav prev" onclick={() => step(-1)} disabled={index <= 0} aria-label="Previous"
      >‹</button
    >
    {#if error}
      <p class="muted">{error}</p>
    {:else if detail}
      {#key detail.id}
        {#if detail.kind === 'video'}
          <!-- svelte-ignore a11y_media_has_caption -->
          <video src={fileUrl(detail.file_id)} controls autoplay preload="metadata"></video>
        {:else}
          <img src={fileUrl(detail.file_id)} alt={detail.caption ?? ''} />
        {/if}
      {/key}
    {/if}
    <button
      class="nav next"
      onclick={() => step(1)}
      disabled={index >= count - 1}
      aria-label="Next">›</button
    >
    <button class="info-toggle" onclick={() => (showInfo = !showInfo)}>
      {showInfo ? 'Hide info' : 'Info'}
    </button>
  </div>

  {#if showInfo && detail}
    <aside>
      <div class="date">{fmtDate(detail.ts, true)}</div>
      <div class="muted small">
        {SOURCE_LABELS[detail.source] ?? detail.source} · {index + 1} of {count.toLocaleString()}
      </div>
      {#if detail.caption}<p class="caption">{detail.caption}</p>{/if}

      {#each detail.contexts as c, ci (ci)}
        <section>
          {#if c.type === 'message'}
            <div class="label">Messenger</div>
            <a href="#/messages/{c.thread_id}?m={c.message_id}" onclick={onclose}>
              {c.thread_title ?? 'Conversation'} →
            </a>
            {#if c.sender || c.text}
              <p class="quote">
                {#if c.sender}<strong>{c.sender}</strong>{/if}
                {#if c.text}{c.text}{/if}
              </p>
            {/if}
          {:else if c.type === 'post'}
            <div class="label">{c.post_kind === 'comment' ? 'Comment' : 'Post'}</div>
            {#if c.title}<div class="muted small">{c.title}</div>{/if}
            {#if c.text}<p class="quote">{c.text}</p>{/if}
          {:else if c.type === 'album'}
            <div class="label">Album</div>
            <div>{c.album ?? 'Untitled album'}</div>
            {#if c.text}<p class="quote">{c.text}</p>{/if}
          {/if}
          {#if c.caption && c.caption !== detail.caption}<p class="quote">{c.caption}</p>{/if}
        </section>
      {/each}

      {#if detail.locations.length > 1}
        <section>
          <div class="label">Also in {detail.locations.length - 1} other place(s)</div>
          <ul class="locs">
            {#each detail.locations as l, li (li)}
              <li><span class="muted">{l.container}</span><br />{l.path}</li>
            {/each}
          </ul>
        </section>
      {:else if detail.locations.length === 1}
        <section>
          <div class="label">File</div>
          <div class="path"><span class="muted">{detail.locations[0].container}</span><br />{detail.locations[0].path}</div>
        </section>
      {/if}
      <p class="muted small keys">← → to browse · i for info · Esc to close</p>
    </aside>
  {/if}
</div>

<style>
  .lb {
    position: fixed;
    inset: 0;
    z-index: 50;
    display: flex;
    background: #000e;
  }
  .stage {
    position: relative;
    flex: 1;
    min-width: 0;
    display: grid;
    place-items: center;
    padding: 24px 64px;
  }
  img,
  video {
    max-width: 100%;
    max-height: calc(100vh - 48px);
    object-fit: contain;
    border-radius: 4px;
  }
  .nav {
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    font-size: 36px;
    line-height: 1;
    padding: 8px 14px;
    background: #0008;
    border: 0;
  }
  .prev {
    left: 12px;
  }
  .next {
    right: 12px;
  }
  .close {
    position: absolute;
    top: 12px;
    left: 12px;
    background: #0008;
    border: 0;
    z-index: 1;
  }
  .info-toggle {
    position: absolute;
    top: 12px;
    right: 12px;
    background: #0008;
    border: 0;
    font-size: 13px;
  }
  aside {
    width: 340px;
    flex-shrink: 0;
    overflow-y: auto;
    background: var(--panel);
    border-left: 1px solid var(--line);
    padding: 20px;
  }
  .date {
    font-size: 17px;
    font-weight: 600;
  }
  .small {
    font-size: 13px;
  }
  .caption {
    margin: 14px 0 0;
    white-space: pre-wrap;
  }
  section {
    margin-top: 18px;
    padding-top: 14px;
    border-top: 1px solid var(--line);
  }
  .label {
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: var(--muted);
    margin-bottom: 6px;
  }
  .quote {
    margin: 8px 0 0;
    white-space: pre-wrap;
    color: #cfd3da;
  }
  .quote strong {
    display: block;
    font-size: 13px;
  }
  .locs {
    list-style: none;
    padding: 0;
    margin: 0;
    font-size: 12px;
    word-break: break-all;
  }
  .locs li + li {
    margin-top: 8px;
  }
  .path {
    font-size: 12px;
    word-break: break-all;
  }
  .keys {
    margin-top: 24px;
  }
  @media (max-width: 800px) {
    aside {
      display: none;
    }
  }
</style>
