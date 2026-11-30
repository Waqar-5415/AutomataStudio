/* app.js - Automata Studio user interface.
 * All automata computations are done by the Python engine (toalib); this file only
 * calls the JSON API, draws tables / diagrams and drives the interaction.            */
(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let DEFAULT_RE = 'gnp + gg(nn + n + nnn)* + pn';             // confirmed by /api/expression on start
  const TABS = [
    { id: 'nfa', title: 'Thompson NFA', sub: 'RE → ε-NFA', count: (d) => d.stats.nfa_states },
    { id: 'dfa', title: 'Subset DFA', sub: 'ε-closure + subsets', count: (d) => d.stats.dfa_states },
    { id: 'min', title: 'Minimized DFA', sub: 'Hopcroft / table-filling', count: (d) => d.stats.min_states },
    { id: 'sim', title: 'Simulate', sub: 'test strings step by step' },
    { id: 'theory', title: 'Theory & code', sub: 'concept → function map' },
    { id: 'export', title: 'Report & export', sub: 'HTML report, SVG, PNG, DOT' },
  ];

  const state = {
    data: null, regex: DEFAULT_RE, tab: 'nfa', algo: 'hopcroft', showTrap: false,
    simAuto: 'dfa', simText: '', simResults: [], simSel: 0, simStep: 0, simTimer: null,
    views: [], theme: 'blueprint', token: 0,
  };
  window.__state = state;                                          // handy for debugging / tests

  /* ------------------------------------------------------------------ helpers */
  async function api(path, body) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    return r.json();
  }
  const store = {
    get(k, d) { try { return localStorage.getItem(k) || d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } },
  };
  const fmtSet = (a) => (a && a.length ? '{' + a.join(',') + '}' : '∅');
  const mark = (name, start, final) =>
    (start ? '<span class="tag s" title="start state">→</span>' : '') +
    (final ? '<span class="tag f" title="final state">*</span>' : '') + esc(name);
  function groupEdges(triples) {
    const m = new Map();
    triples.forEach(([a, sym, b]) => {
      const k = a + '>' + b;
      if (!m.has(k)) m.set(k, { from: String(a), to: String(b), labels: [] });
      m.get(k).labels.push(sym);
    });
    return [...m.values()].map((e) => ({ from: e.from, to: e.to, label: e.labels.join(', ') }));
  }
  function table(headers, rows, cls) {
    return `<div class="tw"><table class="t ${cls || ''}"><thead><tr>${headers.map((h) => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  }

  /* ----------------------------------------------------------- graph builders */
  function nfaGraph(d) {
    const n = d.nfa;
    const clos = {};
    n.closure.forEach((c) => { clos[c.state] = c.closure; });
    const nodes = [];
    for (let i = 0; i < n.n_states; i++) {
      nodes.push({ id: String(i), label: String(i), start: i === n.start, final: i === n.accept,
        tip: `NFA state ${i}  ·  ε-closure = ${fmtSet(clos[i])}` });
    }
    return { nodes, edges: groupEdges(n.transitions), start: String(n.start) };
  }
  function dfaGraph(m, labelPrefix) {
    const nodes = m.states.map((s) => ({
      id: s.name, label: s.name, start: s.start, final: s.final, trap: s.trap,
      tip: s.trap ? 'trap (dead) state' : `${s.name} = ${labelPrefix} {${s.info.join(', ')}}`,
    }));
    const triples = [];
    Object.keys(m.delta).forEach((a) => Object.keys(m.delta[a]).forEach((sym) => triples.push([a, sym, m.delta[a][sym]])));
    return { nodes, edges: groupEdges(triples), start: m.start };
  }
  function withoutTrap(g) {
    const trap = new Set(g.nodes.filter((n) => n.trap).map((n) => n.id));
    if (!trap.size) return g;
    return { start: g.start, nodes: g.nodes.filter((n) => !trap.has(n.id)),
      edges: g.edges.filter((e) => !trap.has(e.from) && !trap.has(e.to)) };
  }
  const dfaView = (d) => (state.showTrap ? d.dfa_complete : d.dfa);
  function graphOf(kind) {
    const d = state.data;
    if (kind === 'nfa') return nfaGraph(d);
    if (kind === 'dfa') return dfaGraph(dfaView(d), 'NFA states');
    const g = dfaGraph(d.minimization.min_dfa, 'merged DFA states');
    return state.showTrap ? g : withoutTrap(g);
  }
  function mount(container, kind, opts) {
    const gv = new GraphView(container, Object.assign({ title: kind }, opts));
    gv.setGraph(graphOf(kind));
    state.views.push(gv);
    return gv;
  }
  function mountGraph(container, graph, opts) {
    const gv = new GraphView(container, opts);
    gv.setGraph(graph);
    state.views.push(gv);
    return gv;
  }

  /* ------------------------------------------------------------------- tables */
  function nfaTable(d) {
    const n = d.nfa;
    const cols = d.alphabet.concat(['ε']);
    const map = {};
    n.transitions.forEach(([a, sym, b]) => { ((map[a] = map[a] || {})[sym] = map[a][sym] || []).push(b); });
    const rows = [];
    for (let s = 0; s < n.n_states; s++) {
      rows.push(`<tr><td>${mark(s, s === n.start, s === n.accept)}</td>` +
        cols.map((c) => { const t = (map[s] || {})[c]; return t ? `<td>${fmtSet(t)}</td>` : '<td class="dash">–</td>'; }).join('') + '</tr>');
    }
    return table(['State'].concat(cols), rows);
  }
  function closureTable(d) {
    return table(['State', 'ε-closure'], d.nfa.closure.map((c) => `<tr><td>${c.state}</td><td>${fmtSet(c.closure)}</td></tr>`));
  }
  function dfaTable(m, subsetLabel, merged) {
    const rows = m.states.map((s) => {
      const isMerged = merged && s.info.length > 1;
      const info = s.trap ? '(trap)' : subsetLabel === 'members'
        ? s.info.map((x) => `<span class="mem">${esc(x)}</span>`).join('') : fmtSet(s.info);
      return `<tr class="${isMerged ? 'merged' : ''} ${s.trap ? 'trap' : ''}"><td>${mark(s.name, s.start, s.final)}</td>` +
        `<td class="subset">${info}</td>` +
        m.alphabet.map((c) => { const t = m.delta[s.name][c]; return t ? `<td>${esc(t)}</td>` : '<td class="dash">–</td>'; }).join('') + '</tr>';
    });
    const head = subsetLabel === 'members' ? 'Merged DFA states' : 'NFA states in subset';
    return table(['State', head].concat(m.alphabet), rows);
  }
  function minTable(d) {
    const m = d.minimization.min_dfa;
    const trap = m.trap;
    const sub = state.showTrap ? m : Object.assign({}, m, { states: m.states.filter((s) => !s.trap) });
    const copy = JSON.parse(JSON.stringify(sub));
    if (!state.showTrap) copy.delta = Object.fromEntries(Object.keys(copy.delta).filter((k) => k !== trap).map((k) =>
      [k, Object.fromEntries(Object.entries(copy.delta[k]).filter(([, v]) => v !== trap))]));
    return dfaTable(copy, 'members', true);
  }

  /* -------------------------------------------------------------------- views */
  /* --------------------------------------------- what this expression means */
  const BRANCHES = [
    ['gnp', 'exactly the string gnp'],
    ['gg(nn + n + nnn)*', 'gg followed by any number of n (nn, n and nnn together build every length, so the star behaves like n*)'],
    ['pn', 'exactly the string pn'],
  ];
  // keyed by the shortest input that reaches the state of the minimized DFA
  const MEANING = {
    '': 'Nothing read yet. g starts gnp or gg…, p starts pn.',
    'g': 'Read g. A second g continues gg…, an n continues gnp.',
    'p': 'Read p. Only n can follow (pn).',
    'gg': 'Read gg: accepted. Any number of n may follow.',
    'gn': 'Read gn. Only p can follow (gnp).',
    'pn': 'Read pn or gnp: accepted. Nothing may follow.',
    'n': 'Dead end: no accepted string starts like this.',
  };
  function guideTable(d) {
    const rows = d.minimization.min_dfa.states.map((s) => `<tr class="${s.trap ? 'trap' : ''}"><td>${mark(s.name, s.start, s.final)}</td>
      <td>${s.access === '' ? 'ε' : esc(s.access || '–')}</td><td>${esc(MEANING[s.access] || '')}</td></tr>`);
    return table(['State', 'Shortest input', 'What it means'], rows, 'map');
  }

  function clearViews() {
    state.views.forEach((v) => { v.dead = true; });
    state.views = [];
    if (state.simTimer) { clearInterval(state.simTimer); state.simTimer = null; }
  }

  function trapToggle() {
    return `<label class="check"><input type="checkbox" id="trapChk" ${state.showTrap ? 'checked' : ''}> Show trap (dead) state ∅</label>`;
  }
  function bindTrap() {
    const c = $('#trapChk');
    if (c) c.addEventListener('change', () => { state.showTrap = c.checked; renderView(); });
  }

  function viewNFA(root) {
    const d = state.data;
    root.innerHTML = `
      <div class="card">
        <h3 class="serif">Thompson's construction: regular expression → ε-NFA</h3>
        <p class="sub">Each operator of <code class="mono">${esc(d.normalized)}</code> adds a small piece of NFA with one start and one accept state.
          ${d.stats.nfa_states} states and ${d.stats.nfa_transitions} transitions were built. Click a construction step below to light up the piece it created.</p>
        <div id="g-nfa"></div>
      </div>
      <div class="grid wide-l">
        <div class="card"><h3 class="serif">NFA transition table</h3>
          <p class="sub">Columns are input symbols plus ε. <span class="tag s">→</span> start, <span class="tag f">*</span> accept.</p>
          ${nfaTable(d)}
          <h3 class="serif" style="margin-top:18px">ε-closure of every state</h3>
          <p class="sub">States reachable using only ε-moves, used by the subset construction.</p>
          ${closureTable(d)}
        </div>
        <div class="card"><div class="row" style="justify-content:space-between"><h3 class="serif">Construction steps (${d.nfa.steps.length})</h3>
          <button class="btn small" id="clearHl">Show everything</button></div>
          <p class="sub">Parsed structure: <code class="mono">${esc(d.explicit)}</code></p>
          <div class="log" id="steps">${d.nfa.steps.map((s, i) => `
            <div class="step" data-i="${i}" tabindex="0" role="button" aria-label="Highlight step ${s.no}">
              <div class="h"><span class="k">#${s.no}</span>${esc(s.title)}</div>
              <div class="b"><code>${esc(s.expression)}</code> start ${s.start} → accept ${s.accept}<br>${esc(s.text)}</div>
            </div>`).join('')}</div>
        </div>
      </div>`;
    const gv = mount($('#g-nfa'), 'nfa', { radius: 17, gx: 92, gy: 74 });
    const steps = d.nfa.steps;
    const pick = (i) => {
      document.querySelectorAll('#steps .step').forEach((e) => e.classList.toggle('on', Number(e.dataset.i) === i));
      if (i < 0) return gv.highlight(null);
      const s = steps[i];
      gv.highlight({ nodes: new Set(s.states.map(String)), edges: new Set(s.edges.map((e) => e[0] + '>' + e[2])) });
    };
    root.querySelectorAll('#steps .step').forEach((e) => {
      e.addEventListener('click', () => pick(Number(e.dataset.i)));
      e.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(Number(e.dataset.i)); } });
    });
    $('#clearHl').addEventListener('click', () => pick(-1));
  }

  function viewDFA(root) {
    const d = state.data;
    const m = dfaView(d);
    root.innerHTML = `
      <div class="card">
        <div class="row" style="justify-content:space-between"><h3 class="serif">Subset construction: NFA → DFA</h3>${trapToggle()}</div>
        <p class="sub">Every DFA state is a <b>set of NFA states</b>. Start = ε-closure of the NFA start;
          a subset is final when it contains the NFA accept state (${d.nfa.accept}). ${d.stats.dfa_states} DFA states were reached.</p>
        <div id="g-dfa"></div>
      </div>
      <div class="grid wide-l">
        <div class="card"><h3 class="serif">DFA transition table</h3>
          <p class="sub">A dash means no transition (the empty set, i.e. the dead state).</p>
          ${dfaTable(m, 'subset', false)}</div>
        <div class="card"><h3 class="serif">How each state was built</h3>
          <p class="sub">For every subset T and symbol a:  U = ε-closure( move(T, a) ).</p>
          <div class="log" id="steps">${d.subset_steps.map((s, i) => s.kind === 'start'
            ? `<div class="step" data-i="${i}"><div class="h"><span class="k">start</span>${esc(s.text)}</div></div>`
            : `<div class="step" data-i="${i}" tabindex="0" role="button"><div class="h"><span class="k">${esc(s.state)}</span>${esc(s.text.replace(/^Process /, ''))}</div>
              <div class="b">${table(['symbol', 'move(T,a)', 'ε-closure', 'goes to'], s.moves.map((mv) => `<tr><td>${esc(mv.symbol)}</td><td>${fmtSet(mv.move)}</td><td>${fmtSet(mv.closure)}</td>
                <td>${mv.target ? esc(mv.target) + (mv.new ? ' <span class="tag s">new</span>' : '') : '<span class="dash">dead</span>'}</td></tr>`))}</div></div>`).join('')}</div>
        </div>
      </div>`;
    bindTrap();
    const gv = mount($('#g-dfa'), 'dfa', { radius: 24, gx: 150, gy: 96 });
    root.querySelectorAll('#steps .step[tabindex]').forEach((e) => {
      const act = () => {
        const s = d.subset_steps[Number(e.dataset.i)];
        document.querySelectorAll('#steps .step').forEach((x) => x.classList.toggle('on', x === e));
        const nodes = new Set([s.state]); const edges = new Set();
        s.moves.forEach((mv) => { if (mv.target) { nodes.add(mv.target); edges.add(s.state + '>' + mv.target); } });
        gv.highlight({ nodes, edges, active: s.state });
      };
      e.addEventListener('click', act);
      e.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') act(); });
    });
  }

  function partitionChips(part) {
    return part.map((b) => `<span class="mem">{${b.map(esc).join(', ')}}</span>`).join(' ');
  }
  function hopcroftLog(d) {
    return d.minimization.hopcroft.steps.map((s) => `
      <div class="step"><div class="h"><span class="k">${s.kind === 'round' ? 'R' + s.no : s.kind}</span>${esc(s.text)}</div>
      ${s.splits && s.splits.length ? `<div class="b">${s.splits.map((x) => `split {${x.block.map(esc).join(', ')}} on '${esc(x.symbol)}' into {${x.into[0].map(esc).join(', ')}} and {${x.into[1].map(esc).join(', ')}}`).join('<br>')}</div>` : ''}
      <div class="b">P = ${partitionChips(s.partition)}</div></div>`).join('');
  }
  function tableFillingLog(d) {
    const tf = d.minimization.table_filling;
    const st = tf.states;
    const cell = {};
    tf.matrix.forEach((m) => { cell[m.a + '|' + m.b] = m; });
    const head = ['']; for (let j = 0; j < st.length - 1; j++) head.push(esc(st[j]));
    const rows = [];
    for (let i = 1; i < st.length; i++) {
      let r = `<tr><td><b>${esc(st[i])}</b></td>`;
      for (let j = 0; j < st.length - 1; j++) {
        if (j >= i) { r += '<td></td>'; continue; }
        const c = cell[st[j] + '|' + st[i]];
        r += c && c.round !== null && c.round !== undefined ? `<td title="${esc(c.reason)}">✗ ${c.round}</td>` : `<td title="equivalent" style="background:color-mix(in srgb,var(--accent-2) 30%,transparent)">≡</td>`;
      }
      rows.push(r + '</tr>');
    }
    return `<p class="sub">✗ n = pair distinguished in round n (hover for the reason); ≡ = never marked, so the states are equivalent and get merged.</p>${table(head, rows)}
      <div style="margin-top:12px">${tf.rounds.map((r) => `<div class="step"><div class="h"><span class="k">R${r.round}</span>${esc(r.text)}</div>
      ${r.marked.length ? `<div class="b">${r.marked.map((p) => `(${esc(p[0])}, ${esc(p[1])})`).join('  ')}</div>` : ''}</div>`).join('')}</div>`;
  }

  function viewMin(root) {
    const d = state.data, mn = d.minimization;
    const before = dfaView(d);
    const merged = mn.groups.filter((g) => g.merged);
    root.innerHTML = `
      <div class="card">
        <div class="row" style="justify-content:space-between">
          <h3 class="serif">DFA minimization: ${d.stats.dfa_states} → ${d.stats.min_states} states</h3>
          <div class="row">${trapToggle()}
            <div class="seg" role="group" aria-label="Minimization algorithm">
              <button data-a="hopcroft" aria-pressed="${state.algo === 'hopcroft'}">Hopcroft</button>
              <button data-a="table" aria-pressed="${state.algo === 'table'}">Table-filling</button></div></div></div>
        <p class="sub">Equivalent states (they accept exactly the same continuations) are merged.
          ${merged.length ? 'Merged: ' + merged.map((g) => `<span class="mem">${g.members.map(esc).join(' + ')} → ${esc(g.name)}</span>`).join(' ') : 'No states could be merged: the DFA was already minimal.'}
          ${d.added_trap ? ' A trap state ∅ was added temporarily because minimization needs a complete DFA.' : ''}</p>
        <div id="g-min"></div>
        <div class="verify"><span class="pill ${mn.agree ? 'ok' : ''}">${mn.agree ? '✓ Hopcroft and table-filling give the same partition' : '✗ the two algorithms disagree'}</span></div>
      </div>
      <div class="grid two">
        <div class="card"><h3 class="serif">Before minimization</h3><p class="sub">${before.states.length} states${state.showTrap && d.added_trap ? ' (completed with ∅)' : ''}</p>${dfaTable(before, 'subset', false)}</div>
        <div class="card"><h3 class="serif">After minimization</h3><p class="sub">Highlighted rows are merged groups.</p>${minTable(d)}</div>
      </div>
      <div class="card"><h3 class="serif">What each minimized state means</h3>
        <p class="sub">The shortest input that reaches the state, and what can still happen from it.</p>${guideTable(d)}</div>
      <div class="card"><h3 class="serif">${state.algo === 'hopcroft' ? "Hopcroft's partition refinement, step by step" : 'Table-filling (Myhill–Nerode) tables'}</h3>
        <div class="log">${state.algo === 'hopcroft' ? hopcroftLog(d) : tableFillingLog(d)}</div></div>`;
    bindTrap();
    root.querySelectorAll('.seg button').forEach((b) => b.addEventListener('click', () => { state.algo = b.dataset.a; renderView(); }));
    const gv = mount($('#g-min'), 'min', { radius: 24, gx: 150, gy: 96 });
    root.querySelectorAll('tr.merged').forEach((tr) => {
      tr.style.cursor = 'pointer';
      tr.addEventListener('click', () => {
        const name = tr.querySelector('td').textContent.replace(/[→*]/g, '');
        gv.highlight({ nodes: new Set([name]), active: name });
      });
    });
  }

  /* --------------------------------------------------------------- simulation */
  function simGraph() {
    const d = state.data;
    return state.simAuto === 'dfa' ? dfaGraph(d.dfa, 'NFA states') : dfaGraph(d.minimization.min_dfa, 'merged DFA states');
  }
  function viewSim(root) {
    const d = state.data;
    if (!state.simText) state.simText = d.samples.accepted.slice(0, 2).concat(d.samples.rejected.slice(0, 2)).join('\n');
    root.innerHTML = `
      <div class="grid two">
        <div>
          <div class="card">
            <h3 class="serif">String simulation</h3>
            <p class="sub">One string per line. Each symbol is run through the ${state.simAuto === 'dfa' ? 'DFA' : 'minimized DFA'} and every transition is listed.</p>
            <label class="sr" for="simText">Test strings</label>
            <textarea id="simText" spellcheck="false" placeholder="gnp">${esc(state.simText)}</textarea>
            <div class="row" style="margin-top:10px">
              <button class="btn primary" id="runSim" style="padding:9px 22px;font-size:15px">Run</button>
              <button class="btn small" id="addEps" title="Append the empty string">+ ε</button>
              <div class="seg" role="group" aria-label="Automaton to simulate">
                <button data-m="dfa" aria-pressed="${state.simAuto === 'dfa'}">DFA</button>
                <button data-m="min" aria-pressed="${state.simAuto === 'min'}">Minimized DFA</button></div>
            </div>
            <p class="sub" style="margin:12px 0 6px">Try these (alphabet: ${d.alphabet.map(esc).join(', ')}):</p>
            <div class="chips">${d.samples.accepted.map((s) => `<button class="chip acc" data-s="${esc(s)}" title="accepted">${esc(s)}</button>`).join('')}
              ${d.samples.rejected.map((s) => `<button class="chip rej" data-s="${esc(s)}" title="rejected">${esc(s)}</button>`).join('')}</div>
          </div>
          <div class="card" id="resCard"><h3 class="serif">Results</h3><div id="results"></div></div>
        </div>
        <div>
          <div class="card" style="position:sticky;top:12px">
            <h3 class="serif">Follow the run</h3>
            <div class="player" id="player"></div>
            <div id="g-sim"></div>
          </div>
        </div>
      </div>`;
    const gv = mountGraph($('#g-sim'), simGraph(), { radius: 24, gx: 130, gy: 90, title: 'simulation' });
    $('#g-sim').classList.add('short'); gv.fit();
    $('#simText').addEventListener('input', (e) => { state.simText = e.target.value; });
    $('#addEps').addEventListener('click', () => { $('#simText').value += ($('#simText').value && !$('#simText').value.endsWith('\n') ? '\n' : '') + 'ε'; state.simText = $('#simText').value; });
    root.querySelectorAll('.chip').forEach((c) => c.addEventListener('click', () => {
      const t = $('#simText'); t.value += (t.value && !t.value.endsWith('\n') ? '\n' : '') + c.dataset.s; state.simText = t.value;
    }));
    root.querySelectorAll('.seg button').forEach((b) => b.addEventListener('click', () => { state.simAuto = b.dataset.m; runSim(); }));
    $('#runSim').addEventListener('click', runSim);
    state.simGV = gv;
    if (state.simResults.length) paintResults(); else runSim();
  }
  async function runSim() {
    const lines = (state.simText || '').split(/\r?\n/).map((s) => s.trim()).filter((s) => s.length);
    const res = await api('/api/simulate', { regex: state.regex, strings: lines.length ? lines : ['ε'], automaton: state.simAuto });
    if (!res.ok) return;
    state.simResults = res.results; state.simSel = 0; state.simStep = 0;
    if (state.tab === 'sim') { renderView(); }
  }
  function paintResults() {
    const box = $('#results');
    if (!box) return;
    box.innerHTML = state.simResults.map((r, i) => `
      <div class="res ${i === state.simSel ? 'sel' : ''}" data-i="${i}" tabindex="0" role="button">
        <div class="head"><span class="w">${esc(r.input)}</span>
          <span class="badge ${r.accepted ? 'acc' : 'rej'}">${r.accepted ? 'Accepted' : 'Rejected'}</span></div>
        <div class="trace">${r.lines.map((l, k) => `<span class="l ${i === state.simSel && k === state.simStep - 1 ? 'cur' : ''} ${k === r.lines.length - 1 ? 'fin' : ''}">${esc(l)}</span>`).join('\n')}</div>
        <div class="agree">${r.nfa_agrees ? '✓' : '✗'} NFA simulation agrees &nbsp; ${r.oracle_agrees ? '✓' : '✗'} Python re agrees</div>
      </div>`).join('');
    box.querySelectorAll('.res').forEach((e) => {
      const pick = () => { state.simSel = Number(e.dataset.i); state.simStep = 0; stopPlay(); paintResults(); paintPlayer(); };
      e.addEventListener('click', pick);
      e.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') pick(); });
    });
    paintPlayer();
  }
  function stopPlay() { if (state.simTimer) { clearInterval(state.simTimer); state.simTimer = null; } }
  function paintPlayer() {
    const r = state.simResults[state.simSel];
    const p = $('#player');
    if (!r || !p) return;
    const n = r.steps.length;
    const k = Math.min(state.simStep, n);
    const symbols = r.input === 'ε' ? [] : r.input.split('');
    p.innerHTML = `
      <div class="tape" aria-label="Input tape">${symbols.length ? symbols.map((c, i) => `<span class="cell ${i < k - 1 ? 'done' : ''} ${i === k - 1 ? 'now' : ''}">${esc(c)}</span>`).join('') : '<span class="agree">empty string ε</span>'}</div>
      <div class="row" style="width:100%">
        <button class="btn small" data-c="first" title="Back to start">⏮</button>
        <button class="btn small" data-c="prev" title="Previous step">◀</button>
        <button class="btn small" data-c="play" title="Play / pause">${state.simTimer ? '❚❚ Pause' : '▶ Play'}</button>
        <button class="btn small" data-c="next" title="Next step">▶|</button>
        <button class="btn small" data-c="last" title="Jump to the end">⏭</button>
        <span class="agree">step ${k} / ${n}</span></div>`;
    p.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
      const c = b.dataset.c;
      if (c === 'first') state.simStep = 0;
      if (c === 'prev') state.simStep = Math.max(0, state.simStep - 1);
      if (c === 'next') state.simStep = Math.min(n, state.simStep + 1);
      if (c === 'last') state.simStep = n;
      if (c === 'play') {
        if (state.simTimer) stopPlay();
        else {
          if (state.simStep >= n) state.simStep = 0;
          state.simTimer = setInterval(() => {
            if (state.simStep >= n) { stopPlay(); paintPlayer(); return; }
            state.simStep++; paintPlayer(); paintResultsSoft();
          }, 750);
        }
      } else stopPlay();
      paintPlayer(); paintResultsSoft();
    }));
    // diagram
    const gv = state.simGV;
    if (!gv || gv.dead) return;
    const trail = new Set([r.start]); const edges = new Set(); let active = r.start;
    for (let i = 0; i < k; i++) {
      const s = r.steps[i];
      if (s.to) { trail.add(s.to); edges.add(s.from + '>' + s.to); active = s.to; }
    }
    gv.highlight({ trail, edges, active });
  }
  function paintResultsSoft() {
    document.querySelectorAll('#results .res').forEach((e, i) => {
      const r = state.simResults[i];
      e.querySelectorAll('.l').forEach((l, k) => l.classList.toggle('cur', i === state.simSel && k === state.simStep - 1 && k < r.lines.length));
    });
  }

  /* ------------------------------------------------------------------- theory */
  function ruleGraphs() {
    const E = 'ε';
    return [
      { t: 'Rule 1: a single symbol  a', p: 'Two states joined by one arc labelled a. (ε works the same way with label ε.)',
        g: { start: 's', nodes: [{ id: 's', label: 's', start: true }, { id: 'f', label: 'f', final: true }], edges: [{ from: 's', to: 'f', label: 'a' }] } },
      { t: 'Rule 2: union  r + s', p: 'A new start branches by ε into both machines; both end by ε in a new accept state.',
        g: { start: 'S', nodes: [{ id: 'S', label: 'S', start: true }, { id: 'r0', label: 'r₀' }, { id: 'r1', label: 'r₁' }, { id: 's0', label: 's₀' }, { id: 's1', label: 's₁' }, { id: 'F', label: 'F', final: true }],
          edges: [{ from: 'S', to: 'r0', label: E }, { from: 'S', to: 's0', label: E }, { from: 'r0', to: 'r1', label: 'N(r)' }, { from: 's0', to: 's1', label: 'N(s)' }, { from: 'r1', to: 'F', label: E }, { from: 's1', to: 'F', label: E }] } },
      { t: 'Rule 3: concatenation  r s', p: 'An ε-arc from the accept state of N(r) to the start state of N(s).',
        g: { start: 'r0', nodes: [{ id: 'r0', label: 'r₀', start: true }, { id: 'r1', label: 'r₁' }, { id: 's0', label: 's₀' }, { id: 's1', label: 's₁', final: true }],
          edges: [{ from: 'r0', to: 'r1', label: 'N(r)' }, { from: 'r1', to: 's0', label: E }, { from: 's0', to: 's1', label: 'N(s)' }] } },
      { t: 'Rule 4: Kleene star  r*', p: 'New start and accept. ε lets us skip r, enter r, repeat r (back arc) or leave.',
        g: { start: 'S', nodes: [{ id: 'S', label: 'S', start: true }, { id: 'r0', label: 'r₀' }, { id: 'r1', label: 'r₁' }, { id: 'F', label: 'F', final: true }],
          edges: [{ from: 'S', to: 'r0', label: E }, { from: 'r0', to: 'r1', label: 'N(r)' }, { from: 'r1', to: 'F', label: E }, { from: 'r1', to: 'r0', label: E }, { from: 'S', to: 'F', label: E }] } },
    ];
  }
  function viewTheory(root) {
    root.innerHTML = `
      <div class="card prose">
        <h3 class="serif">The expression and its language</h3>
        <p>The expression <code>gnp + gg(nn + n + nnn)* + pn</code> is a union of three branches over the alphabet {g, n, p}:</p>
        ${table(['Branch', 'Strings it matches'], BRANCHES.map((b) => `<tr><td><code>${esc(b[0])}</code></td><td>${esc(b[1])}</td></tr>`), 'map')}
        <p style="margin-top:12px">The language is <b>L = { gnp, pn } ∪ { g g nᵏ : k ≥ 0 }</b>.
          Accepted: <code>gg</code>, <code>ggn</code>, <code>ggnnn</code>, <code>gnp</code>, <code>pn</code>.
          Rejected: <code>g</code>, <code>gn</code>, <code>gnpp</code>, <code>pnn</code>, <code>ggp</code>, and anything containing a symbol other than g, n, p.</p>
      </div>
      <div class="card prose">
        <h3 class="serif">Theoretical background</h3>
        <p><b>Regular expression → NFA (Thompson).</b> A regular expression is built from symbols, union (+), concatenation and star (*).
          Thompson's construction turns each operator into a small ε-NFA with exactly one start and one accept state, so the NFA for an
          expression of length m has at most 2m states. It was chosen because it is purely structural: the NFA can be built by walking the parse tree once.</p>
        <p><b>NFA → DFA (subset construction).</b> A DFA state is a <i>set</i> of NFA states. Two operations drive it:
          <code>ε-closure(T)</code> (everything reachable from T by ε-moves only) and <code>move(T, a)</code> (everything reachable by one a-arc).
          The new transition is δ(T, a) = ε-closure(move(T, a)); a set is final when it contains the NFA accept state.</p>
        <p><b>DFA minimization.</b> Two states are equivalent when no string can tell them apart (Myhill–Nerode). <i>Hopcroft's algorithm</i>
          starts from {final, non-final} and repeatedly splits blocks using splitter sets, in O(n·|Σ|·log n). <i>Table-filling</i> marks distinguishable pairs
          until nothing changes, in O(n²·|Σ|). Both are implemented by hand and must agree; the program checks this on every run.</p>
        <p><b>Automata and compilers.</b> Checking that an expression is well formed (matching parentheses, no <span class="kbd">a++b</span>) is a
          parsing problem. The same pipeline, regular expression → DFA, is how lexical analysers (scanners) recognise tokens.</p>
        <h4>The four Thompson rules</h4>
        <div class="rules" id="rules"></div>
      </div>
      <div class="card">
        <h3 class="serif">Where each concept lives in the code</h3>
        <p class="sub">Every step shown in this program is produced by the Python function named below (folder <span class="kbd">toalib/</span>).</p>
        ${table(['Automata concept', 'File and function', 'What it does'], [
          ['Syntax check, precedence', 'regex_parser.py · parse, _Parser', 'Recursive-descent parser; reports the exact position of every error.'],
          ['Thompson rules 0-4', 'thompson.py · _Builder.build', 'Builds the ε-NFA bottom-up and logs every rule application.'],
          ['ε-closure', 'thompson.py · NFA.epsilon_closure', 'Depth-first search that follows only ε-arcs.'],
          ['move(T, a)', 'thompson.py · NFA.move', 'Union of the a-successors of every state in T.'],
          ['DFA state = subset of NFA states', 'dfa.py · subset_construction', 'A work-list of frozensets; each new subset becomes q0, q1, …'],
          ['Final DFA state', 'dfa.py · subset_construction', 'A subset is final if it contains the NFA accept state.'],
          ['Complete DFA / trap state', 'dfa.py · complete', 'Adds ∅ so that every transition is defined before minimizing.'],
          ['Hopcroft partition refinement', 'minimize.py · hopcroft_partition', 'Blocks, work-list and inverse transitions; logs every split.'],
          ['Table-filling', 'minimize.py · table_filling_partition', 'Marks distinguishable pairs round by round.'],
          ['Merging equivalent states', 'minimize.py · build_minimized', 'One state per block; shows which DFA states were merged.'],
          ['String simulation', 'dfa.py · simulate', 'Walks the DFA symbol by symbol and prints q --a--> q′.'],
          ['Correctness checks', 'analysis.py · verify', 'Compares NFA, DFA, minimal DFA and Python re on all short strings, plus an exact product-automaton equivalence test.'],
        ].map((r) => `<tr><td>${r[0]}</td><td><span class="kbd">${r[1]}</span></td><td>${r[2]}</td></tr>`), 'map')}
      </div>`;
    const host = $('#rules');
    ruleGraphs().forEach((r) => {
      const div = document.createElement('div');
      div.className = 'rule';
      div.innerHTML = `<h5>${r.t}</h5><div class="gvhost"></div><p>${r.p}</p>`;
      host.appendChild(div);
      mountGraph($('.gvhost', div), r.g, { radius: 15, gx: 96, gy: 60, toolbar: false, title: 'rule' });
    });
  }

  /* ------------------------------------------------------------------- export */
  function viewExport(root) {
    const d = state.data;
    root.innerHTML = `
      <div class="grid two">
        <div class="card">
          <h3 class="serif">Report</h3>
          <p class="sub">A single HTML file with the theory, every construction step, all tables, the three diagrams, simulation examples and the verification result.
            Open it and choose Print → Save as PDF to hand it in.</p>
          <div class="row" style="margin-bottom:12px">
            <label class="check">Prepared by (optional) <input id="stuName" class="mono" style="background:var(--code);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:6px 10px" value="${esc(store.get('toa.by', ''))}" placeholder="name"></label>
          </div>
          <div class="row">
            <button class="btn primary" id="repDl" style="padding:10px 22px;font-size:15px">Download report</button>
            <button class="btn" id="repOpen">Open for printing</button>
          </div>
        </div>
        <div class="card">
          <h3 class="serif">Diagrams and source files</h3>
          <p class="sub">Vector SVG or 2× PNG of each diagram in the current theme, or Graphviz DOT text for use with other tools.</p>
          <div class="row" style="margin-bottom:10px"><b style="min-width:110px">NFA</b>
            <button class="btn small" data-x="nfa.svg">SVG</button><button class="btn small" data-x="nfa.png">PNG</button><button class="btn small" data-x="nfa.dot">DOT</button></div>
          <div class="row" style="margin-bottom:10px"><b style="min-width:110px">DFA</b>
            <button class="btn small" data-x="dfa.svg">SVG</button><button class="btn small" data-x="dfa.png">PNG</button><button class="btn small" data-x="dfa.dot">DOT</button></div>
          <div class="row"><b style="min-width:110px">Minimized DFA</b>
            <button class="btn small" data-x="min.svg">SVG</button><button class="btn small" data-x="min.png">PNG</button><button class="btn small" data-x="min.dot">DOT</button></div>
        </div>
      </div>
      <div class="card"><h3 class="serif">Verification of this run</h3>
        <p class="sub">Independent checks done by the engine for <code class="mono">${esc(d.regex)}</code>.</p>
        ${verifyList(d)}</div>
      <div id="offscreen" style="position:fixed;left:-99999px;top:0;width:1100px;height:480px"></div>`;
    $('#stuName').addEventListener('input', (e) => store.set('toa.by', e.target.value));
    $('#repDl').addEventListener('click', async () => gvDownload('Automata_Report.html', new Blob([await buildReport()], { type: 'text/html' })));
    $('#repOpen').addEventListener('click', async () => {
      const url = URL.createObjectURL(new Blob([await buildReport()], { type: 'text/html' }));
      window.open(url, '_blank');
    });
    root.querySelectorAll('[data-x]').forEach((b) => b.addEventListener('click', async () => {
      const [kind, fmt] = b.dataset.x.split('.');
      if (fmt === 'dot') {
        const r = await api('/api/dot', { regex: state.regex, kind });
        return gvDownload(`${kind}.dot`, new Blob([r.dot], { type: 'text/plain' }));
      }
      const host = $('#offscreen');
      const gv = new GraphView(host, Object.assign({ toolbar: false, title: kind }, kind === 'nfa' ? { radius: 17, gx: 92, gy: 74 } : { radius: 24, gx: 150, gy: 96 }));
      gv.setGraph(graphOf(kind));
      const pal = themeColorsFor(host);
      if (fmt === 'svg') gvDownload(`${kind}.svg`, new Blob([gv.toSVG(pal)], { type: 'image/svg+xml' }));
      else gvDownload(`${kind}.png`, await gv.toPNG(pal));
    }));
  }
  function themeColorsFor(node) {
    const cs = getComputedStyle(document.documentElement);
    const g = (n) => cs.getPropertyValue(n).trim();
    return { canvas: g('--canvas'), edge: g('--edge'), hot: g('--edge-hot'), label: g('--edge-label'), pill: g('--pill') };
  }
  function verifyList(d) {
    const v = d.verification;
    return `<div class="verify">
      <span class="pill ${v.all_agree ? 'ok' : ''}">${v.all_agree ? '✓' : '✗'} NFA = DFA = minimized DFA = Python re on ${v.strings_checked} strings (up to length ${v.max_length})</span>
      <span class="pill ${v.exact_equivalence ? 'ok' : ''}">${v.exact_equivalence ? '✓' : '✗'} DFA ≡ minimized DFA (exact product-automaton test)</span>
      <span class="pill ${v.algorithms_agree ? 'ok' : ''}">${v.algorithms_agree ? '✓' : '✗'} Hopcroft = table-filling partition</span></div>`;
  }

  /* ------------------------------------------------------------ HTML report */
  async function svgOf(kind) {
    const host = document.createElement('div');
    host.style.cssText = 'position:fixed;left:-99999px;top:0;width:1100px;height:480px';
    document.body.appendChild(host);
    const gv = new GraphView(host, Object.assign({ toolbar: false, title: kind }, kind === 'nfa' ? { radius: 17, gx: 92, gy: 74 } : { radius: 24, gx: 150, gy: 96 }));
    gv.setGraph(graphOf(kind));
    const out = gv.toSVG(GV_LIGHT);
    host.remove();
    return out;
  }
  async function buildReport() {
    const d = state.data;
    const by = String((($('#stuName') || {}).value) || store.get('toa.by', '')).trim();
    const keepTrap = state.showTrap; state.showTrap = false;
    const [nfaSvg, dfaSvg, minSvg] = [await svgOf('nfa'), await svgOf('dfa'), await svgOf('min')];
    state.showTrap = keepTrap;
    const testStrings = d.samples.accepted.slice(0, 4).concat(d.samples.rejected.slice(0, 3), ['gnx', 'ε']);
    const sim = await api('/api/simulate', { regex: d.regex, strings: testStrings, automaton: 'dfa' });
    const bad = ['(a+b', 'a++b', 'a+', '*a', '()', 'a)', 'a$b', '(a + b)*abb', 'gnp + gg(nn + n + nnn)*'];
    const errs = [];
    for (const b of bad) { const r = await api('/api/analyze', { regex: b }); errs.push([b, r.error ? r.error.message : '']); }
    const rows = (a) => a.map((r) => '<tr>' + r.map((c) => `<td>${c}</td>`).join('') + '</tr>').join('');
    const css = `body{font:15px/1.55 Georgia,serif;color:#111;max-width:980px;margin:30px auto;padding:0 22px}
      h1{font-size:30px;margin:0 0 4px} h2{border-bottom:2px solid #1d4ed8;padding-bottom:4px;margin-top:34px;color:#1d4ed8;page-break-after:avoid}
      h3{margin:20px 0 6px} table{border-collapse:collapse;margin:8px 0 14px;font:13px Consolas,monospace}
      th,td{border:1px solid #9aa7bd;padding:4px 10px;text-align:center} th{background:#e8eefb} td:first-child{text-align:left}
      .box{border:1px solid #9aa7bd;border-radius:8px;padding:8px;margin:10px 0;overflow:auto;background:#fff} svg{max-width:100%;height:auto}
      .ok{color:#15803d;font-weight:700} .no{color:#b91c1c;font-weight:700} code{background:#eef2fb;padding:1px 5px;border-radius:4px;font-family:Consolas,monospace}
      pre{background:#f1f5fb;padding:8px 12px;border-radius:6px;font:13px/1.6 Consolas,monospace;white-space:pre-wrap}
      .meta{color:#444} .step{margin:3px 0;font-size:13.5px} @media print{h2{page-break-before:auto} .box{page-break-inside:avoid}}`;
    const nfaRows = (() => {
      const cols = d.alphabet.concat(['ε']); const map = {};
      d.nfa.transitions.forEach(([a, sym, b]) => { ((map[a] = map[a] || {})[sym] = map[a][sym] || []).push(b); });
      const out = [];
      for (let i = 0; i < d.nfa.n_states; i++) out.push([(i === d.nfa.start ? '→ ' : '') + (i === d.nfa.accept ? '* ' : '') + i].concat(cols.map((c) => (map[i] || {})[c] ? fmtSet(map[i][c]) : '–')));
      return { head: ['State'].concat(cols), rows: out };
    })();
    const dfaRows = (m, members) => m.states.map((s) => [(s.start ? '→ ' : '') + (s.final ? '* ' : '') + s.name, s.trap ? '(trap)' : (members ? s.info.join(' + ') : fmtSet(s.info))].concat(m.alphabet.map((c) => m.delta[s.name][c] || '–')));
    const head = (h) => '<tr>' + h.map((x) => `<th>${esc(x)}</th>`).join('') + '</tr>';
    const mn = d.minimization;
    const mm = mn.min_dfa;
    const guide = mm.states.map((s) => `<tr><td>${(s.start ? '→ ' : '') + (s.final ? '* ' : '') + esc(s.name)}</td><td>${s.access === '' ? 'ε' : esc(s.access || '–')}</td><td style="text-align:left">${esc(MEANING[s.access] || '')}</td></tr>`).join('');
    const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Automata report - ${esc(d.regex)}</title><style>${css}</style></head><body>
<h1>Regular Expression to Minimal DFA</h1>
<p class="meta">${by ? `Prepared by: <b>${esc(by)}</b><br>` : ''}Regular expression: <code>${esc(d.regex)}</code> &nbsp; parsed as <code>${esc(d.explicit)}</code><br>Alphabet: {${d.alphabet.join(', ')}}</p>
<h2>Scope and requirement coverage</h2>
<p>This report covers the regular expression <code>${esc(d.regex)}</code> only: its ε-NFA, DFA, minimal DFA, diagrams, string simulation and error handling. Malformed input is reported with a friendly message and the exact position of the error; any other expression is not supported.</p>
<table><tr><th>Requirement of the course brief</th><th>Where it is done (report section / program tab)</th></tr>
${[
 ['RE → NFA with Thompson\'s construction, intermediate steps, transition table with ε-moves', 'Section 2 / tab "Thompson NFA"'],
 ['NFA → DFA by subset construction with ε-closure, NFA states of every DFA state', 'Section 3 / tab "Subset DFA"'],
 ['DFA minimization with own Hopcroft and Table-Filling code (no library), before and after tables', 'Section 4 / tab "Minimized DFA"'],
 ['Automatic diagrams: start state green, final states double circle (blue), labelled transitions; all tables shown', 'Sections 2-4 / diagram canvases, SVG, PNG and DOT export'],
 ['String simulation module, several strings, step-by-step trace, Accepted / Rejected', 'Section 5 / tab "Simulate"'],
 ['Error detection for invalid expressions with friendly messages', 'Section 6 / input box'],
 ['Theory, mapping of every coded step to an automata concept, input / output examples', 'Section 1, 5 and tab "Theory &amp; code"'],
].map((r) => `<tr><td style="text-align:left">${r[0]}</td><td style="text-align:left">${r[1]}</td></tr>`).join('')}</table>
<h2>1. Theoretical background</h2>
<p><b>Thompson's construction</b> converts a regular expression into an ε-NFA by structural induction. Each operator adds at most two states and the result has one start and one accept state: a symbol a is two states joined by an a-arc; union r+s adds a new start with ε-arcs into both parts and ε-arcs from both into a new accept; concatenation links the accept state of r to the start state of s by ε; star r* adds a new start and accept with ε-arcs to skip, enter, repeat and leave r.</p>
<p><b>Subset construction</b> converts the NFA to a DFA. Each DFA state is a set of NFA states. The start state is ε-closure({start}); the transition on a is ε-closure(move(T, a)); a set containing the NFA accept state is final.</p>
<p><b>DFA minimization.</b> Two states are equivalent when no string distinguishes them (Myhill-Nerode). Hopcroft's algorithm refines the partition {F, Q\\F} using splitter sets; the table-filling algorithm marks distinguishable pairs until no change. Both were implemented manually, without library routines, and give the same partition.</p>
<h3>Language of the expression</h3>
<p>Because the alternative <code>n</code> is inside the star, <code>(nn + n + nnn)*</code> generates exactly the strings <code>n<sup>k</sup></code> (k ≥ 0), so the language is
<b>L = { gnp, pn } ∪ { g g n<sup>k</sup> : k ≥ 0 }</b> over the alphabet {g, n, p}. The minimal DFA has ${d.stats.min_states} states (plus one trap state for the dead configuration), and every string that is not in L, or that contains a symbol outside {g, n, p}, is rejected.</p>
<h2>2. Thompson NFA (${d.stats.nfa_states} states)</h2>
<div class="box">${nfaSvg}</div>
<h3>Transition table (with ε-moves)</h3><table>${head(nfaRows.head)}${rows(nfaRows.rows)}</table>
<h3>Construction steps</h3>${d.nfa.steps.map((s) => `<div class="step"><b>#${s.no} ${esc(s.title)}</b> on <code>${esc(s.expression)}</code>: ${esc(s.text)}</div>`).join('')}
<h2>3. Subset construction (${d.stats.dfa_states} DFA states)</h2>
<div class="box">${dfaSvg}</div>
<h3>DFA transition table</h3><table>${head(['State', 'NFA states'].concat(d.dfa.alphabet))}${rows(dfaRows(d.dfa, false))}</table>
<h3>Construction steps</h3>${d.subset_steps.map((s) => s.kind === 'start' ? `<div class="step">${esc(s.text)}</div>` : `<div class="step"><b>${esc(s.state)}</b> = ${fmtSet(s.subset)}${s.final ? ' (final)' : ''}: ${s.moves.map((m) => `on ${esc(m.symbol)}: closure(move)=${fmtSet(m.closure)} → ${m.target || 'dead'}`).join('; ')}</div>`).join('')}
<h2>4. Minimized DFA (${d.stats.min_states} states${d.stats.min_states_complete !== d.stats.min_states ? ' plus trap' : ''})</h2>
<div class="box">${minSvg}</div>
<h3>Before minimization</h3><table>${head(['State', 'NFA states'].concat(d.dfa.alphabet))}${rows(dfaRows(d.dfa, false))}</table>
<h3>After minimization</h3><table>${head(['State', 'Merged DFA states'].concat(mm.alphabet))}${rows(dfaRows(mm, true))}</table>
<h3>What each state of the minimized DFA means</h3><table>${head(['State', 'Shortest input', 'Meaning'])}${guide}</table>
<h3>Hopcroft steps</h3>${mn.hopcroft.steps.map((s) => `<div class="step">${esc(s.text)}<br><code>P = ${s.partition.map((b) => '{' + b.join(',') + '}').join(' ')}</code></div>`).join('')}
<p>Table-filling gives the same partition: <span class="${mn.agree ? 'ok' : 'no'}">${mn.agree ? 'yes' : 'NO'}</span></p>
<h2>5. String simulation</h2><pre>${sim.ok ? sim.results.map((r) => esc(r.input) + ':\n  ' + r.lines.map(esc).join('\n  ')).join('\n\n') : ''}</pre>
<h2>6. Error detection for invalid expressions</h2><table><tr><th>Input</th><th>Message</th></tr>${errs.map((e) => `<tr><td>${esc(e[0])}</td><td style="text-align:left">${esc(e[1])}</td></tr>`).join('')}</table>
<h2>7. Verification</h2>${verifyList(d).replace(/class="pill ok"/g, 'class="ok"').replace(/class="pill "/g, 'class="no"').replace(/<div class="verify">/, '<div>').replace(/<\/span>/g, '</span><br>')}
</body></html>`;
    return html;
  }

  /* ------------------------------------------------------------------- shell */
  function renderPipe() {
    const d = state.data;
    $('#pipe').innerHTML = TABS.map((t) => `
      <button class="stage ${!d ? 'dim' : ''}" role="tab" data-t="${t.id}" aria-selected="${state.tab === t.id}">
        ${t.count && d ? `<span class="n">${t.count(d)}</span>` : ''}<b>${t.title}</b><small>${t.sub}</small></button>`).join('');
    $('#pipe').querySelectorAll('.stage').forEach((b) => b.addEventListener('click', () => { state.tab = b.dataset.t; renderPipe(); renderView(); }));
  }
  function renderSummary() {
    const d = state.data;
    const box = $('#summary');
    if (!d) { box.innerHTML = ''; return; }
    box.innerHTML = `<span class="pill proj">L = { gnp, pn } ∪ { ggnᵏ : k ≥ 0 }</span>` +
      `<span class="pill">Alphabet {${d.alphabet.join(', ')}}</span>` +
      `<span class="pill">Parsed as ${esc(d.explicit)}</span>` +
      `<span class="pill ${d.verification.all_agree ? 'ok' : ''}">${d.verification.all_agree ? '✓ Verified' : '✗ Check failed'} on ${d.verification.strings_checked} strings</span>` +
      d.warnings.map((w) => `<span class="warnb">⚠ ${esc(w)}</span>`).join('');
  }
  const normalize = (s) => String(s).replace(/\s+/g, '');
  function renderView() {
    const root = $('#view');
    clearViews();
    if (!state.data) { root.innerHTML = '<div class="empty">Enter a regular expression above to start.</div>'; return; }
    const f = { nfa: viewNFA, dfa: viewDFA, min: viewMin, sim: viewSim, theory: viewTheory, export: viewExport }[state.tab];
    f(root);
  }
  function renderAll() { renderPipe(); renderSummary(); renderView(); }

  function showError(err, text) {
    const box = $('#errbox');
    const input = $('#re');
    input.classList.add('bad'); input.classList.remove('good');
    let shown = '';
    if (err.position) {
      const a = err.position - 1, b = Math.max(err.end || err.position, err.position);
      shown = `<div class="show mono">${esc(text.slice(0, a))}<mark>${esc(text.slice(a, b)) || ' '}</mark>${esc(text.slice(b))}</div>`;
    }
    box.hidden = false;
    const title = err.code === 'other_expression' ? 'Expression not supported.' : 'Invalid regular expression.';
    box.innerHTML = `<div class="err" role="alert"><strong>${title}</strong> ${esc(err.message)}${shown}` +
      (err.code === 'other_expression' ? '<div style="margin-top:10px"><button class="btn small" id="restoreErr" type="button">Restore expression</button></div>' : '') + '</div>';
    const rb = $('#restoreErr');
    if (rb) rb.addEventListener('click', () => { $('#re').value = DEFAULT_RE; convert(DEFAULT_RE); });
  }
  function clearError() {
    $('#errbox').hidden = true; $('#errbox').innerHTML = '';
    $('#re').classList.remove('bad'); $('#re').classList.add('good');
  }

  async function convert(text) {
    const token = ++state.token;
    $('#view').classList.add('loading');
    let res;
    try { res = await api('/api/analyze', { regex: text, algorithm: state.algo }); }
    catch (e) { res = { ok: false, error: { message: 'Cannot reach the Python server. Is run.py still running?' } }; }
    if (token !== state.token) return;
    $('#view').classList.remove('loading');
    if (res.ok) {
      state.data = res; state.regex = text; state.simResults = []; state.simText = '';
      clearError(); renderAll();
    } else {
      showError(res.error, text);
    }
  }

  /* -------------------------------------------------------------------- init */
  function setTheme(t) {
    state.theme = t;
    document.documentElement.dataset.theme = t;
    document.querySelectorAll('.sw').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.t === t)));
    store.set('toa.theme', t);
    if (state.data) { const keep = { sel: state.simSel, step: state.simStep }; renderView(); state.simSel = keep.sel; state.simStep = keep.step; }
  }

  async function init() {
    document.querySelectorAll('.sw').forEach((b) => b.addEventListener('click', () => setTheme(b.dataset.t)));
    setTheme(store.get('toa.theme', 'blueprint'));
    try { const pr = await (await fetch('/api/expression')).json(); DEFAULT_RE = pr.regex; } catch (e) { /* keep built-in defaults */ }
    const re = $('#re');
    re.value = DEFAULT_RE;
    let timer = null;
    re.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => convert(re.value), 280); });
    re.addEventListener('keydown', (e) => { if (e.key === 'Enter') { clearTimeout(timer); convert(re.value); } });
    $('#go').addEventListener('click', () => convert(re.value));
    $('#reset').addEventListener('click', () => { re.value = DEFAULT_RE; convert(DEFAULT_RE); re.focus(); });
    document.querySelectorAll('.key').forEach((k) => k.addEventListener('click', () => {
      const s = re.selectionStart, e = re.selectionEnd, t = k.dataset.k;
      re.setRangeText(t, s, e, 'end'); re.focus(); re.dispatchEvent(new Event('input'));
    }));
    renderPipe();
    await convert(DEFAULT_RE);
  }
  window.__app = { state, renderView, renderAll, convert, themeColorsFor, graphOf, verifyList, table, nfaTable, dfaTable, minTable, closureTable, dfaView, esc, fmtSet, store };
  document.addEventListener('DOMContentLoaded', init);
})();
