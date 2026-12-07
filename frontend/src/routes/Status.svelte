<script lang="ts">
  import { fmtBytes, post, type JobProgress } from '../lib/api';
  import { app, refreshSoon } from '../lib/status.svelte';

  let out = $state('');
  let fixDates = $state(true);
  let message = $state<string | null>(null);
  let failed = $state(false);

  let s = $derived(app.status);

  function pct(j: JobProgress): number {
    return j.total ? Math.min(100, (100 * j.done) / j.total) : 0;
  }

  function progressText(j: JobProgress): string {
    if (!j.total) return j.phase;
    if (j.phase === 'dedupe' || j.phase === 'combine') {
      return `${j.phase}: ${fmtBytes(j.done)} of ${fmtBytes(j.total)}`;
    }
    return `${j.phase}: ${j.done.toLocaleString()} of ${j.total.toLocaleString()}`;
  }

  async function reindex() {
    message = null;
    try {
      await post('/api/index');
      refreshSoon();
    } catch (e) {
      failed = true;
      message = String(e);
    }
  }

  async function startCombine() {
    message = null;
    failed = false;
    try {
      const r = await post<{ started: boolean }>('/api/combine', { out, fix_dates: fixDates });
      if (!r.started) message = 'A combine job is already running.';
      refreshSoon();
    } catch (e) {
      failed = true;
      message = String(e).replace(/^Error: /, '');
    }
  }

  const COUNT_LABELS: Record<string, string> = {
    containers: 'Zips & folders',
    files: 'Files',
    media: 'Photos & videos',
    threads: 'Conversations',
    messages: 'Messages',
    posts: 'Posts & comments',
    thumbs_pending: 'Thumbnails pending',
  };
</script>

<div class="status">
  {#if !s}
    <p class="muted">Loading…</p>
  {:else}
    <section>
      <h2>Library</h2>
      <p class="path">{s.data_dir}</p>
      <div class="counts">
        {#each Object.entries(s.counts) as [k, v] (k)}
          <div class="count">
            <div class="n">{v.toLocaleString()}</div>
            <div class="muted">{COUNT_LABELS[k] ?? k}</div>
          </div>
        {/each}
      </div>
    </section>

    <section>
      <h2>Index</h2>
      {#if s.index.running}
        <div class="bar"><div style:width="{pct(s.index)}%"></div></div>
        <p>{progressText(s.index)} <span class="muted detail">{s.index.detail}</span></p>
      {:else if s.index.error}
        <p class="err">Indexing failed: {s.index.error}</p>
      {:else}
        <p class="muted">Up to date.</p>
      {/if}
      <button onclick={reindex} disabled={s.index.running}>Re-scan for changes</button>
      <p class="muted small">
        Picks up zips or folders added to, changed in or removed from the data directory.
        Details are logged to <code>.fbviewer/index.log</code>.
      </p>
    </section>

    <section>
      <h2>Duplicates</h2>
      {#if s.dupes.groups}
        <p>
          {s.dupes.redundant_files.toLocaleString()} redundant copies in
          {s.dupes.groups.toLocaleString()} groups of identical files
          ({fmtBytes(s.dupes.redundant_bytes)}). The gallery shows one copy of each, marked
          ×N; the combined archive leaves the extra copies out.
        </p>
      {:else}
        <p class="muted">No exact duplicates found.</p>
      {/if}
    </section>

    <section>
      <h2>Combined archive</h2>
      <p class="muted small">
        Writes one zip with Facebook's folder layout, every part merged and duplicates removed.
        Media is stored without recompression. The source zips are not touched. Choose a path
        <strong>outside</strong> the data directory.
      </p>
      <div class="form">
        <input
          placeholder="/path/to/facebook-combined.zip"
          bind:value={out}
          aria-label="Output path"
          disabled={s.combine.running}
        />
        <label><input type="checkbox" bind:checked={fixDates} /> Add missing photo dates (EXIF)</label>
        <button
          class="primary"
          onclick={startCombine}
          disabled={!out.trim() || s.combine.running || s.index.running}
        >
          Build archive
        </button>
      </div>
      {#if message}<p class:err={failed}>{message}</p>{/if}
      {#if s.combine.running}
        <div class="bar"><div style:width="{pct(s.combine)}%"></div></div>
        <p>{progressText(s.combine)}</p>
      {:else if s.combine.error}
        <p class="err">{s.combine.error}</p>
      {:else if s.combine.result?.out}
        <p>
          Wrote <code>{s.combine.result.out}</code>: {s.combine.result.files} files,
          {s.combine.result.duplicates_skipped} duplicates left out,
          {s.combine.result.exif_dates_added} photo dates added.
        </p>
      {/if}
    </section>

    <section>
      <h2>Video cache</h2>
      <p class="muted">
        {fmtBytes(s.video_cache.bytes)} of {fmtBytes(s.video_cache.cap)} used by videos extracted
        from compressed zip entries so they can be seeked. Clear it with
        <code>fbv cache clear &lt;dir&gt;</code>.
      </p>
    </section>
  {/if}
</div>

<style>
  .status {
    height: 100%;
    overflow-y: auto;
    padding: 8px 24px 40px;
    max-width: 920px;
  }
  section {
    padding: 16px 0;
    border-bottom: 1px solid var(--line);
  }
  h2 {
    font-size: 15px;
    margin: 0 0 10px;
  }
  .path {
    font-family: ui-monospace, monospace;
    font-size: 13px;
    color: var(--muted);
    margin: 0 0 12px;
  }
  .counts {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 10px;
  }
  .count {
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 10px 12px;
    font-size: 12px;
  }
  .count .n {
    font-size: 20px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .bar {
    height: 6px;
    background: var(--panel-2);
    border-radius: 3px;
    overflow: hidden;
    margin: 8px 0;
  }
  .bar div {
    height: 100%;
    background: var(--accent);
    transition: width 0.4s;
  }
  .detail {
    font-size: 12px;
    word-break: break-all;
  }
  .small {
    font-size: 13px;
  }
  .err {
    color: var(--danger);
  }
  .form {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
  }
  .form input:not([type]) {
    flex: 1;
    min-width: 280px;
  }
  .form label {
    font-size: 13px;
    display: inline-flex;
    gap: 6px;
    align-items: center;
  }
  code {
    font-size: 12px;
  }
</style>
