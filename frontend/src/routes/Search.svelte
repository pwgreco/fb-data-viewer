<script lang="ts">
  import { get, fmtDate, snippetHtml, thumbUrl, type SearchHit } from '../lib/api';
  import { replaceParams, route } from '../lib/router.svelte';

  const KINDS = [
    ['', 'Everything'],
    ['message', 'Messages'],
    ['post', 'Posts'],
    ['comment', 'Comments'],
    ['story', 'Stories'],
    ['video', 'Videos'],
  ];

  let q = $state(route.params.get('q') ?? '');
  let kind = $state(route.params.get('kind') ?? '');
  let person = $state(route.params.get('person') ?? '');
  let from = $state(route.params.get('from') ?? '');
  let to = $state(route.params.get('to') ?? '');
  let sort = $state(route.params.get('sort') ?? 'relevance');

  let results = $state<SearchHit[]>([]);
  let hasMore = $state(false);
  let searching = $state(false);
  let error = $state<string | null>(null);
  let req = 0;
  let input = $state<HTMLInputElement>();

  function params() {
    return { q: q.trim(), kind, person, from, to, sort };
  }

  async function run(offset = 0) {
    const p = params();
    replaceParams(p);
    if (!p.q) {
      results = [];
      hasMore = false;
      return;
    }
    const r = ++req;
    searching = true;
    error = null;
    try {
      const res = await get<{ results: SearchHit[]; has_more: boolean }>('/api/search', {
        ...p,
        offset,
        limit: 50,
      });
      if (r !== req) return;
      results = offset ? [...results, ...res.results] : res.results;
      hasMore = res.has_more;
    } catch (e) {
      if (r === req) error = String(e);
    } finally {
      if (r === req) searching = false;
    }
  }

  let timer: ReturnType<typeof setTimeout>;
  $effect(() => {
    params();
    clearTimeout(timer);
    timer = setTimeout(() => run(0), 250);
    return () => clearTimeout(timer);
  });

  $effect(() => input?.focus());

  const kindLabel: Record<string, string> = {
    message: 'Message',
    post: 'Post',
    comment: 'Comment',
    story: 'Story',
    video: 'Video',
  };
</script>

<div class="search">
  <div class="bar">
    <input
      class="q"
      type="search"
      placeholder="Search messages, posts and comments…"
      bind:value={q}
      bind:this={input}
      aria-label="Search"
    />
    <div class="filters">
      <select bind:value={kind} aria-label="Kind">
        {#each KINDS as [v, label] (v)}<option value={v}>{label}</option>{/each}
      </select>
      <input placeholder="Person" bind:value={person} aria-label="Person" />
      <label>From <input type="date" bind:value={from} /></label>
      <label>To <input type="date" bind:value={to} /></label>
      <select bind:value={sort} aria-label="Sort">
        <option value="relevance">Best match</option>
        <option value="date">Newest first</option>
      </select>
    </div>
  </div>

  <div class="results">
    {#if error}
      <p class="err">{error}</p>
    {:else if !q.trim()}
      <p class="muted hint">
        Type to search. Every word must match; the last word matches as a prefix
        (<em>cre brul</em> finds “crème brûlée”). Accents are ignored.
      </p>
    {:else if !results.length && !searching}
      <p class="muted hint">No matches.</p>
    {/if}

    {#each results as r (r.kind + r.id)}
      <article>
        <div class="meta">
          <span class="kind">{kindLabel[r.kind] ?? r.kind}</span>
          <span class="muted">{fmtDate(r.ts, true)}</span>
          {#if r.person}<span>{r.person}</span>{/if}
          {#if r.thread_id}
            <a href="#/messages/{r.thread_id}?m={r.id}">in {r.thread_title ?? 'conversation'} →</a>
          {/if}
        </div>
        <!-- snippetHtml escapes the text before adding <mark> tags -->
        <p class="snip">{@html snippetHtml(r.snippet)}</p>
        {#if r.media?.length}
          <div class="thumbs">
            {#each r.media as id (id)}<img src={thumbUrl(id)} alt="" loading="lazy" />{/each}
          </div>
        {/if}
      </article>
    {/each}

    {#if hasMore}
      <button class="more" onclick={() => run(results.length)} disabled={searching}>
        {searching ? 'Loading…' : 'Show more'}
      </button>
    {/if}
  </div>
</div>

<style>
  .search {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  .bar {
    padding: 16px 20px 12px;
    border-bottom: 1px solid var(--line);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .q {
    font-size: 17px;
    padding: 10px 14px;
    width: 100%;
    max-width: 760px;
  }
  .filters {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    font-size: 13px;
  }
  .filters label {
    display: inline-flex;
    gap: 6px;
    align-items: center;
    color: var(--muted);
  }
  .results {
    flex: 1;
    overflow-y: auto;
    padding: 8px 20px 32px;
  }
  .hint {
    max-width: 640px;
  }
  .err {
    color: var(--danger);
  }
  article {
    max-width: 820px;
    padding: 12px 0;
    border-bottom: 1px solid var(--line);
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    font-size: 13px;
    align-items: baseline;
  }
  .kind {
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    background: var(--panel-2);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1px 6px;
  }
  .snip {
    margin: 6px 0 0;
    white-space: pre-wrap;
  }
  .thumbs {
    display: flex;
    gap: 6px;
    margin-top: 8px;
  }
  .thumbs img {
    width: 72px;
    height: 72px;
    object-fit: cover;
    border-radius: 6px;
  }
  .more {
    margin-top: 16px;
  }
</style>
