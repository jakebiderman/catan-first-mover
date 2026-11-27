/*
 * crawler.js - in-browser crawler for colonist.io ranked 4-player game histories.
 *
 * Paste into the browser DevTools console while on any https://colonist.io page
 * (logged in), then call the functions described below. All requests go to the site's
 * own JSON endpoints, from your own browser session, at a polite rate.
 *
 *   CC.seed(['player1', 'player2'])        // add starting players (network mode)
 *   await CC.loadLeaderboard()             // optional: fetch the full season leaderboard
 *   CC.run({ mode: 'network' })            // or { mode: 'leaderboard' }
 *   CC.status()                            // progress
 *   CC.stop()                              // stop; a FINAL CSV is downloaded
 *
 * Modes
 *   network      Link-tracing: visit a player, record all their qualifying games, queue every
 *                human co-player. The next player is drawn uniformly at random from the queue
 *                (set CC.CFG.order = 'fifo' for breadth-first order).
 *   leaderboard  Visit players drawn uniformly at random from the season leaderboard; does not
 *                follow co-players. Ratings come from the leaderboard.
 *
 * Output: a CSV (one row per game) is downloaded every CFG.checkpointMin minutes and on stop.
 * Each CSV contains every game collected in this browser session so far.
 *
 * Resume: CC.loadState(json) with {game_ids, visited, queue:[[user, depth]], ratings:{user:rating}}
 * (see build_resume_state.py) skips games and players already collected.
 *
 * Endpoints (observed Nov 2026; undocumented and may change):
 *   /api/profile/{user}/history                 ~100 most recent games
 *   /api/profile/{user}/ranked/{seasonType}     current ratings by mode
 *   /api/leaderboards/Classic4P/?start=&end=&search=   season leaderboard, paged
 */
(() => {
  const CFG = {
    minDelayMs: 1500, maxDelayMs: 3000,   // polite jittered delay between requests
    season: 22,                           // seasonType for /ranked/{season} (Season 19 = 22)
    order: 'random',                      // network mode queue order: 'random' | 'fifo'
    fetchRatings: true,                   // network mode: look up each visited player's rating
    checkpointMin: 10,
    filePrefix: 'catan_games',
    maxPlayers: Infinity, maxGames: Infinity,
  };

  const S = {
    queue: [], enq: new Set(), visited: new Set(), seenIds: new Set(), games: new Map(),
    ratings: new Map(), leaderboard: null, lbQueue: [], running: false, stop: false,
    log: [], errors: 0, requests: 0, visitedThisRun: 0,
  };

  // Timers run in a Web Worker so Chrome does not throttle them in background tabs.
  const worker = new Worker(URL.createObjectURL(new Blob(
    ['onmessage = e => setTimeout(() => postMessage(e.data.id), e.data.ms)'])));
  let nextId = 0; const pending = new Map();
  worker.onmessage = e => { pending.get(e.data)?.(); pending.delete(e.data); };
  const sleep = ms => new Promise(r => { const id = ++nextId; pending.set(id, r); worker.postMessage({ id, ms }); });
  const jitter = () => sleep(CFG.minDelayMs + Math.random() * (CFG.maxDelayMs - CFG.minDelayMs));
  const log = m => { S.log.push(`${new Date().toISOString().slice(11, 19)} ${m}`); if (S.log.length > 500) S.log.splice(0, 250); };

  async function get(url) {
    for (let attempt = 0; attempt < 5; attempt++) {
      await jitter(); S.requests++;
      try {
        const r = await fetch(url, { credentials: 'include' });
        if (r.ok) return await r.json();
        if (r.status === 404) return null;
        if ([429, 500, 502, 503, 504].includes(r.status)) {
          const wait = (+r.headers.get('Retry-After') || 2 ** attempt * 10) * 1000;
          log(`HTTP ${r.status}, backing off ${wait / 1000}s`); await sleep(wait); continue;
        }
        log(`HTTP ${r.status} ${url}`); return null;
      } catch (e) { log(`network error ${e}`); await sleep(2 ** attempt * 5000); }
    }
    S.errors++; return null;
  }

  // Ranked 4-player base game, base map, 10 VP, public, platform-assigned turn order recorded.
  const isStandard = g => {
    const s = g.setting;
    return s.gameType === 6 && s.eloType === 4 && s.mapSetting === 0 && s.victoryPointsToWin === 10 &&
      !s.privateGame && !s.playOrderSelectionActive && g.players.length === 4 &&
      g.players.map(p => p.playOrder).sort().join() === '1,2,3,4';
  };

  const enqueue = (user, depth) => {
    const k = user.toLowerCase();
    if (user !== 'Deleted User' && !S.enq.has(k)) { S.enq.add(k); S.queue.push([user, depth]); }
  };
  const popQueue = () => {
    if (CFG.order === 'fifo') return S.queue.shift();
    const i = Math.floor(Math.random() * S.queue.length), x = S.queue[i];
    S.queue[i] = S.queue[S.queue.length - 1]; S.queue.pop(); return x;
  };

  async function rating(user) {
    const r = await get(`/api/profile/${encodeURIComponent(user)}/ranked/${CFG.season}`);
    const base = Array.isArray(r) ? r.find(m => m.modeType === 0) : null;
    return base && base.skillRating && base.skillRating !== '-' ? +base.skillRating : null;
  }

  function addGames(history, depth, source, follow) {
    let added = 0;
    for (const g of history.filter(isStandard)) {
      if (S.seenIds.has(g.id)) continue;
      S.seenIds.add(g.id); added++;
      S.games.set(g.id, {
        id: g.id, start: +g.startTime, duration: +g.duration, turns: g.turnCount, finished: g.finished,
        dice: g.setting.diceSetting, vp: g.setting.victoryPointsToWin, depth, source,
        players: g.players.map(p => ({ seat: p.playOrder, user: p.username, uid: p.userId, pts: p.points,
          rank: p.rank, fin: p.finished, quit: p.quitWithPenalty, human: p.isHuman,
          device: p.deviceTypeId, color: p.playerColor })),
      });
      if (follow) for (const p of g.players) if (p.isHuman) enqueue(p.username, depth + 1);
    }
    return added;
  }

  async function visit(user, depth, mode) {
    const k = user.toLowerCase();
    if (S.visited.has(k)) return;
    S.visited.add(k); S.visitedThisRun++;
    const h = await get(`/api/profile/${encodeURIComponent(user)}/history`);
    if (mode === 'network' && CFG.fetchRatings) { const r = await rating(user); if (r != null) S.ratings.set(k, r); }
    if (!h || !h.gameDatas) return;
    const added = addGames(h.gameDatas, depth, user, mode === 'network');
    log(`${mode === 'leaderboard' ? '[LB]' : `[d=${depth}]`} ${user}: +${added} (games ${S.games.size})`);
  }

  async function loadLeaderboard({ mode = 'Classic4P', pageSize = 100 } = {}) {
    const rows = [];
    for (let start = 1; ; start += pageSize) {
      const page = await get(`/api/leaderboards/${mode}/?start=${start}&end=${start + pageSize - 1}&search=`);
      if (!Array.isArray(page) || !page.length) break;
      for (const r of page) rows.push({ username: r.username, skillRating: r.skillRating, rank: r.rank,
        gamesPlayed: r.totalGamesPlayed, winRate: r.winRate, country: r.countryCode });
    }
    S.leaderboard = rows;
    for (const r of rows) S.ratings.set(r.username.toLowerCase(), r.skillRating);
    log(`leaderboard: ${rows.length} rated players`);
    return rows.length;
  }

  async function run({ mode = 'network' } = {}) {
    if (S.running) return 'already running';
    if (mode === 'leaderboard') {
      if (!S.leaderboard) throw new Error('call CC.loadLeaderboard() first');
      S.lbQueue = S.leaderboard.map(r => r.username).filter(u => !S.visited.has(u.toLowerCase()));
      for (let i = S.lbQueue.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [S.lbQueue[i], S.lbQueue[j]] = [S.lbQueue[j], S.lbQueue[i]]; }
    }
    S.running = true; S.stop = false; S.visitedThisRun = 0;
    const checkpoints = (async () => {
      while (S.running) { await sleep(CFG.checkpointMin * 60000); if (S.running) download('checkpoint'); }
    })();
    try {
      while (!S.stop && S.visitedThisRun < CFG.maxPlayers && S.games.size < CFG.maxGames) {
        if (mode === 'leaderboard') { if (!S.lbQueue.length) break; await visit(S.lbQueue.pop(), -1, mode); }
        else { if (!S.queue.length) break; const [u, d] = popQueue(); await visit(u, d, mode); }
      }
    } finally { S.running = false; download('FINAL'); }
    return status();
  }

  function rows() {
    const out = [];
    for (const g of S.games.values()) {
      const bySeat = Object.fromEntries(g.players.map(p => [p.seat, p]));
      const winners = g.players.filter(p => p.pts >= g.vp);
      const r = { game_id: g.id, start_time: new Date(g.start).toISOString(), duration_s: Math.round(g.duration / 1000),
        turns: g.turns, dice_setting: g.dice, finished: g.finished, completed: winners.length === 1,
        any_quit: g.players.some(p => p.quit || !p.human), winner_seat: winners.length === 1 ? winners[0].seat : '',
        crawl_depth: g.depth, source_player: g.source };
      for (let i = 1; i <= 4; i++) {
        const p = bySeat[i];
        Object.assign(r, { [`p${i}_user`]: p.user, [`p${i}_rating_now`]: S.ratings.get(p.user.toLowerCase()) ?? '',
          [`p${i}_vp`]: p.pts, [`p${i}_rank`]: p.rank, [`p${i}_quit`]: p.quit, [`p${i}_human`]: p.human,
          [`p${i}_uid`]: p.uid, [`p${i}_device`]: p.device, [`p${i}_color`]: p.color, [`p${i}_finished`]: p.fin });
      }
      out.push(r);
    }
    return out;
  }

  function toCsv(objs) {
    if (!objs.length) return '';
    const cols = Object.keys(objs[0]);
    const esc = v => /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v);
    return [cols.join(','), ...objs.map(o => cols.map(c => esc(o[c])).join(','))].join('\n');
  }

  function download(tag = 'checkpoint') {
    const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([toCsv(rows())], { type: 'text/csv' }));
    a.download = `${CFG.filePrefix}_${tag}_${stamp}.csv`; a.click();
  }

  function downloadLeaderboard() {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([toCsv(S.leaderboard || [])], { type: 'text/csv' }));
    a.download = 'colonist_leaderboard.csv'; a.click();
  }

  function loadState(st) {
    for (const id of st.game_ids || []) S.seenIds.add(String(id));
    for (const v of st.visited || []) { S.visited.add(v); S.enq.add(v); }
    for (const [u, d] of st.queue || []) enqueue(u, d);
    for (const [u, r] of Object.entries(st.ratings || {})) S.ratings.set(u, r);
    log(`resumed: ${S.seenIds.size} known games, ${S.visited.size} visited, ${S.queue.length} queued`);
  }

  const status = () => ({ running: S.running, games: S.games.size, knownGames: S.seenIds.size,
    visited: S.visited.size, queue: S.queue.length, lbLeft: S.lbQueue.length,
    requests: S.requests, errors: S.errors, last: S.log.slice(-3) });

  window.CC = { CFG, S, seed: users => users.forEach(u => enqueue(u, 0)), loadLeaderboard, run,
    stop: () => { S.stop = true; }, status, download, downloadLeaderboard, loadState, rows };
  return 'crawler loaded: CC.seed([...]); CC.run()';
})();
