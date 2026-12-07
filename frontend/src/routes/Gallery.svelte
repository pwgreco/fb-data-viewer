<script lang="ts">
  // Virtualized photo/video grid over the whole library. The total and month buckets
  // come from /api/gallery/timeline, so every item has a known position: pages of items
  // are fetched by offset only when they scroll into view, and the scrubber can jump
  // straight to any month.
  import {
    get,
    thumbUrl,
    fmtMonth,
    SOURCE_LABELS,
    type Bucket,
    type MediaItem,
  } from '../lib/api';
  import Lightbox from '../lib/Lightbox.svelte';
  import { replaceParams, route } from '../lib/router.svelte';
  import { app } from '../lib/status.svelte';

  const PAGE = 200;
  const GAP = 4;
  const MIN_CELL = 150;

  let sources = $state<{ source: string; count: number }[]>([]);
  let selected = $state<string[]>(route.params.get('source')?.split(',').filter(Boolean) ?? []);
  let type = $state(route.params.get('type') ?? '');

  let total = $state(0);
  let buckets = $state<Bucket[]>([]);
  let pages = $state<Record<number, MediaItem[]>>({});
  let loading = $state(true);
  let inflight = new Set<number>();
  let gen = 0;

  let scroller = $state<HTMLDivElement>();
  let width = $state(0);
  let height = $state(0);
  let scrollTop = $state(0);
  let open = $state<number | null>(null);

  let cols = $derived(Math.max(2, Math.floor((width + GAP) / (MIN_CELL + GAP))));
  let cell = $derived(width > 0 ? (width - GAP * (cols - 1)) / cols : MIN_CELL);
  let rowH = $derived(cell + GAP);
  let rows = $derived(Math.ceil(total / cols));
  let firstRow = $derived(Math.max(0, Math.floor(scrollTop / rowH) - 2));
  let lastRow = $derived(Math.min(rows - 1, Math.ceil((scrollTop + height) / rowH) + 2));
  let visible = $derived.by(() => {
    const out: number[] = [];
    for (let i = firstRow * cols; i <= Math.min(total - 1, (lastRow + 1) * cols - 1); i++) {
      out.push(i);
    }
    return out;
  });
  let currentBucket = $derived(bucketAt(Math.floor(scrollTop / rowH) * cols));

  function filterParams() {
    return { source: selected.join(','), type };
  }

  function bucketAt(index: number): Bucket | undefined {
    let found: Bucket | undefined;
    for (const b of buckets) {
      if (b.offset <= index) found = b;
      else break;
    }
    return found;
  }

  function item(i: number): MediaItem | undefined {
    return pages[Math.floor(i / PAGE)]?.[i % PAGE];
  }

  async function loadPage(p: number) {
    if (pages[p] || inflight.has(p)) return;
    inflight.add(p);
    const g = gen;
    try {
      const r = await get<{ items: MediaItem[] }>('/api/gallery', {
        ...filterParams(),
        offset: p * PAGE,
        limit: PAGE,
      });
      if (g === gen) pages[p] = r.items;
    } finally {
      inflight.delete(p);
    }
  }

  async function itemAt(i: number): Promise<MediaItem | undefined> {
    const p = Math.floor(i / PAGE);
    if (!pages[p]) await loadPage(p);
    return item(i);
  }

  // Reload everything when filters change or the index is rebuilt.
  $effect(() => {
    const params = filterParams();
    void app.version;
    gen++;
    const g = gen;
    pages = {};
    inflight = new Set();
    loading = true;
    replaceParams(params);
    if (scroller) scroller.scrollTop = 0;
    get<{ total: number; buckets: Bucket[] }>('/api/gallery/timeline', params).then((r) => {
      if (g !== gen) return;
      total = r.total;
      buckets = r.buckets;
      loading = false;
    });
  });

  $effect(() => {
    void app.version;
    get<{ source: string; count: number }[]>('/api/gallery/sources').then((s) => (sources = s));
  });

  // Fetch the pages that the visible rows need.
  $effect(() => {
    if (!visible.length) return;
    const first = Math.floor(visible[0] / PAGE);
    const last = Math.floor(visible[visible.length - 1] / PAGE);
    for (let p = first; p <= last; p++) loadPage(p);
  });

  function toggleSource(s: string) {
    selected = selected.includes(s) ? selected.filter((x) => x !== s) : [...selected, s];
  }

  // ---- timeline scrubber ----
  let rail = $state<HTMLDivElement>();
  let railH = $state(0);
  let hoverY = $state<number | null>(null);
  let dragging = false;

  let marks = $derived.by(() => {
    const out: { y: number; label: string }[] = [];
    if (!total || !railH) return out;
    let lastYear = '';
    let lastY = -100;
    for (const b of buckets) {
      const year = b.ym ? b.ym.slice(0, 4) : '?';
      if (year === lastYear) continue;
      lastYear = year;
      const y = (Math.floor(b.offset / cols) / Math.max(1, rows)) * railH;
      if (y - lastY < 18) continue;
      lastY = y;
      out.push({ y, label: year });
    }
    return out;
  });

  function fractionAt(clientY: number): number {
    const r = rail!.getBoundingClientRect();
    return Math.min(1, Math.max(0, (clientY - r.top) / r.height));
  }

  function scrubTo(clientY: number) {
    if (!scroller) return;
    const row = Math.floor(fractionAt(clientY) * rows);
    scroller.scrollTop = row * rowH;
  }

  function hoverLabel(y: number): string {
    const row = Math.floor((y / Math.max(1, railH)) * rows);
    return fmtMonth(bucketAt(row * cols)?.ym ?? null);
  }

  let thumbY = $derived(rows > 0 ? (Math.floor(scrollTop / rowH) / rows) * railH : 0);
</script>

<div class="gallery">
  <div class="filters">
    {#each sources as s (s.source)}
      <button
        class="chip"
        class:on={selected.includes(s.source)}
        onclick={() => toggleSource(s.source)}
      >
        {SOURCE_LABELS[s.source] ?? s.source} <span class="n">{s.count.toLocaleString()}</span>
      </button>
    {/each}
    <div class="spacer"></div>
    <div class="seg" role="group" aria-label="Media type">
      <button class:on={type === ''} onclick={() => (type = '')}>All</button>
      <button class:on={type === 'image'} onclick={() => (type = 'image')}>Photos</button>
      <button class:on={type === 'video'} onclick={() => (type = 'video')}>Videos</button>
    </div>
    <span class="muted count">{total.toLocaleString()} items</span>
  </div>

  <div class="body">
    <div
      id="gallery"
      class="grid-scroll"
      bind:this={scroller}
      bind:clientWidth={width}
      bind:clientHeight={height}
      onscroll={(e) => (scrollTop = (e.currentTarget as HTMLDivElement).scrollTop)}
    >
      {#if !loading && total === 0}
        <div class="empty">
          {#if app.status?.index.running}
            Indexing your export… photos will appear when parsing finishes.
          {:else}
            No photos or videos match these filters.
          {/if}
        </div>
      {:else}
        <div class="grid" style:height="{rows * rowH}px">
          {#each visible as i (i)}
            {@const m = item(i)}
            <button
              class="cell"
              style:top="{Math.floor(i / cols) * rowH}px"
              style:left="{(i % cols) * (cell + GAP)}px"
              style:width="{cell}px"
              style:height="{cell}px"
              onclick={() => (open = i)}
              disabled={!m}
              aria-label={m?.caption ?? 'media item'}
            >
              {#if m}
                <img src={thumbUrl(m.id)} alt="" loading="lazy" decoding="async" />
                {#if m.kind === 'video'}<span class="badge play">▶</span>{/if}
                {#if m.dups > 1}<span class="badge dup" title="Also in {m.dups - 1} other place(s)"
                    >×{m.dups}</span
                  >{/if}
              {/if}
            </button>
          {/each}
        </div>
      {/if}
    </div>

    {#if total > 0}
      <div
        class="rail"
        bind:this={rail}
        bind:clientHeight={railH}
        role="scrollbar"
        aria-controls="gallery"
        aria-valuenow={Math.round((thumbY / Math.max(1, railH)) * 100)}
        tabindex="-1"
        onpointerdown={(e) => {
          dragging = true;
          (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
          scrubTo(e.clientY);
        }}
        onpointermove={(e) => {
          hoverY = e.clientY - rail!.getBoundingClientRect().top;
          if (dragging) scrubTo(e.clientY);
        }}
        onpointerup={() => (dragging = false)}
        onpointerleave={() => (hoverY = null)}
      >
        {#each marks as mk (mk.label)}
          <span class="year" style:top="{mk.y}px">{mk.label}</span>
        {/each}
        <span class="thumb" style:top="{thumbY}px">
          <span class="now">{fmtMonth(currentBucket?.ym ?? null)}</span>
        </span>
        {#if hoverY !== null}
          <span class="hover" style:top="{hoverY}px">{hoverLabel(hoverY)}</span>
        {/if}
      </div>
    {/if}
  </div>
</div>

{#if open !== null}
  <Lightbox
    index={open}
    count={total}
    load={async (i) => (await itemAt(i))?.id}
    onclose={() => (open = null)}
    onnavigate={(i) => {
      open = i;
      const row = Math.floor(i / cols);
      if (scroller && (row * rowH < scrollTop || (row + 1) * rowH > scrollTop + height)) {
        scroller.scrollTop = row * rowH - height / 3;
      }
    }}
  />
{/if}

<style>
  .gallery {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  .filters {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    padding: 10px 16px;
    border-bottom: 1px solid var(--line);
  }
  .spacer {
    flex: 1;
  }
  .seg {
    display: inline-flex;
  }
  .seg button {
    border-radius: 0;
    font-size: 13px;
  }
  .seg button:first-child {
    border-radius: 8px 0 0 8px;
  }
  .seg button:last-child {
    border-radius: 0 8px 8px 0;
  }
  .seg button.on {
    background: var(--accent-2);
    border-color: var(--accent-2);
  }
  .count {
    font-size: 13px;
    font-variant-numeric: tabular-nums;
    min-width: 90px;
    text-align: right;
  }
  .body {
    flex: 1;
    min-height: 0;
    display: flex;
  }
  .grid-scroll {
    flex: 1;
    overflow-y: auto;
    padding: 8px 0 8px 16px;
    scrollbar-width: none;
  }
  .grid-scroll::-webkit-scrollbar {
    display: none;
  }
  .grid {
    position: relative;
  }
  .cell {
    position: absolute;
    padding: 0;
    border: 0;
    border-radius: 4px;
    overflow: hidden;
    background: var(--panel-2);
  }
  .cell img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }
  .cell:hover img {
    filter: brightness(1.12);
  }
  .badge {
    position: absolute;
    font-size: 11px;
    background: #000a;
    color: #fff;
    border-radius: 6px;
    padding: 2px 6px;
    pointer-events: none;
  }
  .play {
    left: 6px;
    bottom: 6px;
  }
  .dup {
    right: 6px;
    top: 6px;
  }
  .rail {
    position: relative;
    width: 64px;
    flex-shrink: 0;
    margin: 8px 0;
    cursor: ns-resize;
    user-select: none;
    touch-action: none;
  }
  .year {
    position: absolute;
    right: 12px;
    font-size: 11px;
    color: var(--muted);
    transform: translateY(-50%);
  }
  .thumb {
    position: absolute;
    right: 0;
    width: 4px;
    height: 24px;
    border-radius: 2px;
    background: var(--accent);
  }
  .now {
    position: absolute;
    right: 10px;
    top: 50%;
    transform: translateY(-50%);
    white-space: nowrap;
    font-size: 11px;
    color: var(--text);
    background: var(--panel-2);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1px 6px;
    opacity: 0;
    transition: opacity 0.2s;
  }
  .rail:hover .now {
    opacity: 0;
  }
  .grid-scroll:hover + .rail .now {
    opacity: 1;
  }
  .hover {
    position: absolute;
    right: 14px;
    transform: translateY(-50%);
    white-space: nowrap;
    font-size: 12px;
    background: var(--accent-2);
    color: #fff;
    border-radius: 6px;
    padding: 2px 8px;
    pointer-events: none;
    z-index: 2;
  }
</style>
