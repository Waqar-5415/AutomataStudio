/* graph.js - Automatic state-diagram drawing (pure SVG, no libraries, works offline).
 *
 * Layout  : layered left-to-right drawing.  Back edges are found with a DFS,
 *           ranks come from the longest path in the remaining DAG, and the order
 *           inside each rank is improved with barycenter sweeps (Sugiyama style).
 * Drawing : start state = green + incoming arrow, final states = DOUBLE circle
 *           (blue), normal states = white, transitions labelled with symbols.
 * Extras  : drag nodes, wheel-zoom, pan, fit, re-layout, full-screen, SVG / PNG export.
 */
(function (global) {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  let uid = 0;

  const NODE = {
    fill: '#ffffff', stroke: '#0f172a', text: '#0f172a',
    start: '#4ade80', final: '#dbeafe', ring: '#2563eb',
    trap: '#cbd5e1', trapStroke: '#64748b',
    visited: '#fde68a', active: '#fb923c', dim: 0.22,
  };
  const LIGHT = { canvas: '#ffffff', edge: '#475569', hot: '#e11d48', label: '#0f172a', pill: '#ffffff' };

  function el(name, attrs, parent) {
    const e = document.createElementNS(NS, name);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function themeColors(node) {
    const cs = getComputedStyle(node);
    const g = (n) => cs.getPropertyValue(n).trim();
    return { canvas: g('--canvas'), edge: g('--edge'), hot: g('--edge-hot'), label: g('--edge-label'), pill: g('--pill') };
  }

  /* ------------------------------------------------------------------ layout */
  function computeLayout(nodes, edges, startId, gx, gy) {
    const ids = nodes.map((n) => n.id);
    const out = new Map(ids.map((i) => [i, []]));
    edges.forEach((e) => { if (e.from !== e.to) out.get(e.from).push(e.to); });

    // 1. DFS -> back edges
    const color = new Map();
    const back = new Set();
    function dfs(root) {
      const stack = [[root, 0]];
      color.set(root, 1);
      while (stack.length) {
        const top = stack[stack.length - 1];
        const u = top[0];
        const outs = out.get(u);
        if (top[1] < outs.length) {
          const v = outs[top[1]++];
          const c = color.get(v) || 0;
          if (c === 1) back.add(u + '>' + v);
          else if (c === 0) { color.set(v, 1); stack.push([v, 0]); }
        } else { color.set(u, 2); stack.pop(); }
      }
    }
    if (ids.includes(startId)) dfs(startId);
    ids.forEach((i) => { if (!color.get(i)) dfs(i); });

    // 2. longest-path ranking on the DAG of forward edges
    const fwd = new Map(ids.map((i) => [i, []]));
    const indeg = new Map(ids.map((i) => [i, 0]));
    edges.forEach((e) => {
      if (e.from === e.to || back.has(e.from + '>' + e.to)) return;
      fwd.get(e.from).push(e.to);
      indeg.set(e.to, indeg.get(e.to) + 1);
    });
    const rank = new Map(ids.map((i) => [i, 0]));
    const queue = ids.filter((i) => indeg.get(i) === 0);
    while (queue.length) {
      const u = queue.shift();
      fwd.get(u).forEach((v) => {
        rank.set(v, Math.max(rank.get(v), rank.get(u) + 1));
        indeg.set(v, indeg.get(v) - 1);
        if (indeg.get(v) === 0) queue.push(v);
      });
    }

    // 3. order inside ranks (barycenter sweeps)
    const maxRank = Math.max(0, ...ids.map((i) => rank.get(i)));
    const layers = Array.from({ length: maxRank + 1 }, () => []);
    ids.forEach((i) => layers[rank.get(i)].push(i));
    const preds = new Map(ids.map((i) => [i, []]));
    const succs = new Map(ids.map((i) => [i, []]));
    edges.forEach((e) => {
      if (e.from === e.to || back.has(e.from + '>' + e.to)) return;
      succs.get(e.from).push(e.to);
      preds.get(e.to).push(e.from);
    });
    const idx = new Map();
    const reindex = () => layers.forEach((L) => L.forEach((id, k) => idx.set(id, k)));
    reindex();
    const bary = (id, nb) => {
      const a = nb.get(id);
      if (!a.length) return idx.get(id);
      return a.reduce((s, x) => s + idx.get(x), 0) / a.length;
    };
    for (let it = 0; it < 10; it++) {
      for (let r = 1; r <= maxRank; r++) { layers[r].sort((a, b) => bary(a, preds) - bary(b, preds)); reindex(); }
      for (let r = maxRank - 1; r >= 0; r--) { layers[r].sort((a, b) => bary(a, succs) - bary(b, succs)); reindex(); }
    }

    const pos = new Map();
    layers.forEach((L, r) => L.forEach((id, k) => pos.set(id, { x: r * gx, y: (k - (L.length - 1) / 2) * gy })));
    return { pos, rank, back };
  }

  /* -------------------------------------------------------------------- view */
  class GraphView {
    constructor(container, opts) {
      this.opts = Object.assign({ radius: 22, gx: 120, gy: 84, toolbar: true, title: 'diagram' }, opts || {});
      this.container = container;
      this.id = ++uid;
      this.hl = { nodes: null, edges: null, active: null, trail: new Set() };
      this.graph = null;
      container.classList.add('gv');
      container.innerHTML = '';
      this.svg = el('svg', { class: 'gv-svg', xmlns: NS, tabindex: '0', role: 'img', 'aria-label': this.opts.title });
      container.appendChild(this.svg);
      this.vb = { x: 0, y: 0, w: 800, h: 400 };
      this._bind();
      if (this.opts.toolbar) this._toolbar();
    }

    /* ---- public API ---- */
    setGraph(graph) {
      this.graph = graph;
      this.relayout();
    }
    relayout() {
      const g = this.graph;
      if (!g) return;
      const L = computeLayout(g.nodes, g.edges, g.start, this.opts.gx, this.opts.gy);
      this.pos = L.pos; this.rank = L.rank; this.back = L.back;
      this.render();
      this.fit();
    }
    highlight(h) {
      this.hl = Object.assign({ nodes: null, edges: null, active: null, trail: new Set() }, h || {});
      this.render();
    }
    fit() {
      if (!this.pos || !this.pos.size) return;
      const b = this.bounds();
      const cw = this.container.clientWidth || 800, ch = this.container.clientHeight || 400;
      const aspect = cw / ch;
      let w = b.w, h = b.h;
      if (w / h < aspect) w = h * aspect; else h = w / aspect;
      // do not zoom in beyond 1.25x on tiny graphs
      const minW = cw / 1.25, minH = ch / 1.25;
      if (w < minW) { w = minW; h = w / aspect; }
      this.vb = { x: b.x + b.w / 2 - w / 2, y: b.y + b.h / 2 - h / 2, w, h };
      this._applyVB();
    }
    bounds() {
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      this.pos.forEach((p) => { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); });
      const R = this.opts.radius;
      const padL = R + 70, padR = R + 40, padT = R + 85, padB = R + 70;
      return { x: x0 - padL, y: y0 - padT, w: x1 - x0 + padL + padR, h: y1 - y0 + padT + padB };
    }
    zoom(f, cx, cy) {
      const v = this.vb;
      const px = cx === undefined ? v.x + v.w / 2 : cx, py = cy === undefined ? v.y + v.h / 2 : cy;
      const nw = v.w / f, nh = v.h / f;
      this.vb = { x: px - (px - v.x) / f, y: py - (py - v.y) / f, w: nw, h: nh };
      this._applyVB();
    }
    toSVG(palette) {
      const P = palette || LIGHT;
      const b = this.bounds();
      const svg = this._build(P, true);
      svg.setAttribute('viewBox', `${b.x} ${b.y} ${b.w} ${b.h}`);
      svg.setAttribute('width', Math.round(b.w));
      svg.setAttribute('height', Math.round(b.h));
      const bg = el('rect', { x: b.x, y: b.y, width: b.w, height: b.h, fill: P.canvas });
      svg.insertBefore(bg, svg.firstChild);
      return new XMLSerializer().serializeToString(svg);
    }
    async toPNG(palette) {
      const P = palette || themeColors(this.container);
      const svgText = this.toSVG(P);
      const b = this.bounds();
      const scale = 2;
      const img = new Image();
      const url = URL.createObjectURL(new Blob([svgText], { type: 'image/svg+xml;charset=utf-8' }));
      await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = url; });
      const c = document.createElement('canvas');
      c.width = Math.round(b.w * scale); c.height = Math.round(b.h * scale);
      const ctx = c.getContext('2d');
      ctx.fillStyle = P.canvas; ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      return new Promise((res) => c.toBlob(res, 'image/png'));
    }

    /* ---- internals ---- */
    _applyVB() {
      const v = this.vb;
      this.svg.setAttribute('viewBox', `${v.x} ${v.y} ${v.w} ${v.h}`);
    }
    render() {
      if (!this.graph || !this.pos) return;
      const P = themeColors(this.container);
      const fresh = this._build(P, false);
      // swap children (keeps the <svg> element and its listeners)
      while (this.svg.firstChild) this.svg.removeChild(this.svg.firstChild);
      while (fresh.firstChild) this.svg.appendChild(fresh.firstChild);
      this._applyVB();
    }

    _build(P, forExport) {
      const g = this.graph, pos = this.pos, R = this.opts.radius;
      const svg = el('svg', { xmlns: NS });
      const mid = `gv${this.id}`;
      const defs = el('defs', {}, svg);
      [['n', P.edge], ['h', P.hot]].forEach(([k, col]) => {
        const m = el('marker', { id: `${mid}-${k}`, markerWidth: 9, markerHeight: 9, refX: 8, refY: 4.5, orient: 'auto', markerUnits: 'userSpaceOnUse' }, defs);
        el('path', { d: 'M0,0.5 L9,4.5 L0,8.5 z', fill: col }, m);
      });
      const font = 'Consolas, "Cascadia Mono", "SF Mono", Menlo, monospace';
      const hl = this.hl;
      const nodeDim = (id) => hl.nodes && !hl.nodes.has(id);
      const edgeKey = (e) => e.from + '>' + e.to;
      const edgeDim = (e) => hl.edges ? !hl.edges.has(edgeKey(e)) : (hl.nodes && !(hl.nodes.has(e.from) && hl.nodes.has(e.to)));
      const has = new Set(g.edges.map(edgeKey));
      const nodeR = (n) => R + (n.final ? 5 : 0);
      const byId = new Map(g.nodes.map((n) => [n.id, n]));

      // ---- edges
      const edgeLayer = el('g', { 'data-layer': 'edges' }, svg);
      const labelLayer = el('g', { 'data-layer': 'labels' }, svg);
      g.edges.forEach((e, i) => {
        const a = pos.get(e.from), b = pos.get(e.to);
        const na = byId.get(e.from), nb = byId.get(e.to);
        const hot = hl.edges && hl.edges.has(edgeKey(e));
        const dim = edgeDim(e);
        const col = hot ? P.hot : P.edge;
        const grp = el('g', { class: 'gv-edge', 'data-key': edgeKey(e), opacity: dim ? 0.18 : 1 }, edgeLayer);
        let d, lx, ly;
        if (e.from === e.to) {
          const r = nodeR(na);
          d = `M ${a.x - 9} ${a.y - r} C ${a.x - 30} ${a.y - r - 46}, ${a.x + 30} ${a.y - r - 46}, ${a.x + 9} ${a.y - r - 1}`;
          lx = a.x; ly = a.y - r - 40;
        } else {
          const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
          const nx = -dy / len, ny = dx / len;
          const span = this.rank.get(e.to) - this.rank.get(e.from);
          const rev = has.has(e.to + '>' + e.from);
          let off = 0;
          if (this.back.has(edgeKey(e)) || span <= 0) off = 46 + 12 * Math.min(Math.abs(span), 8) + (rev ? 10 : 0);
          else if (span > 1) off = 16 + 9 * Math.min(span - 1, 8);
          else if (rev) off = 24;
          const mx = (a.x + b.x) / 2 + nx * off * 2, my = (a.y + b.y) / 2 + ny * off * 2;
          const u1 = norm(mx - a.x, my - a.y), u2 = norm(mx - b.x, my - b.y);
          const sx = a.x + u1[0] * nodeR(na), sy = a.y + u1[1] * nodeR(na);
          const ex = b.x + u2[0] * (nodeR(nb) + 2), ey = b.y + u2[1] * (nodeR(nb) + 2);
          d = `M ${sx} ${sy} Q ${mx} ${my} ${ex} ${ey}`;
          lx = 0.25 * sx + 0.5 * mx + 0.25 * ex; ly = 0.25 * sy + 0.5 * my + 0.25 * ey;
        }
        const path = el('path', { d, fill: 'none', stroke: col, 'stroke-width': hot ? 2.6 : 1.5, 'marker-end': `url(#${mid}-${hot ? 'h' : 'n'})` }, grp);
        path.setAttribute('data-n', hot ? 'h' : 'n');
        // label pill
        const lg = el('g', { opacity: dim ? 0.18 : 1, 'data-key': edgeKey(e) }, labelLayer);
        const w = Math.max(16, e.label.length * 7.2 + 10);
        el('rect', { x: lx - w / 2, y: ly - 9, width: w, height: 18, rx: 6, fill: P.pill, stroke: hot ? P.hot : 'none', 'stroke-width': 1 }, lg);
        const t = el('text', { x: lx, y: ly + 4.2, 'text-anchor': 'middle', 'font-size': 12.5, 'font-family': font, fill: hot ? P.hot : P.label, 'font-weight': 600 }, lg);
        t.textContent = e.label;
      });

      // ---- nodes
      const nodeLayer = el('g', { 'data-layer': 'nodes' }, svg);
      g.nodes.forEach((n) => {
        const p = pos.get(n.id);
        const grp = el('g', { class: 'gv-node', 'data-id': n.id, transform: `translate(${p.x},${p.y})`, opacity: nodeDim(n.id) ? NODE.dim : 1, style: forExport ? '' : 'cursor:grab' }, nodeLayer);
        const isActive = hl.active === n.id;
        const visited = hl.trail && hl.trail.has(n.id);
        let fill = NODE.fill;
        if (n.trap) fill = NODE.trap;
        else if (n.start) fill = NODE.start;
        else if (n.final) fill = NODE.final;
        if (visited && !n.start) fill = NODE.visited;
        if (isActive) {
          el('circle', { r: R + (n.final ? 5 : 0) + 9, fill: 'none', stroke: NODE.active, 'stroke-width': 3, opacity: 0.55 }, grp);
        }
        if (n.start && n.id !== hl.active) { /* arrow drawn below */ }
        el('circle', { r: R, fill: isActive ? NODE.active : fill, stroke: n.trap ? NODE.trapStroke : NODE.stroke, 'stroke-width': 1.8, 'stroke-dasharray': n.trap ? '4 3' : '' }, grp);
        if (n.final) el('circle', { r: R + 5, fill: 'none', stroke: NODE.ring, 'stroke-width': 2.2 }, grp);
        const label = el('text', { 'text-anchor': 'middle', y: 4.6, 'font-size': n.label.length > 3 ? 12 : 13.5, 'font-weight': 700, 'font-family': font, fill: NODE.text }, grp);
        label.textContent = n.label;
        if (n.start) {
          const sx = -(R + 46);
          el('path', { d: `M ${sx} 0 L ${-R - (n.final ? 7 : 2)} 0`, stroke: P.edge, 'stroke-width': 2, fill: 'none', 'marker-end': `url(#${mid}-n)` }, grp);
        }
        if (n.tip) { const tt = el('title', {}, grp); tt.textContent = n.tip; }
      });
      return svg;
    }

    _toolbar() {
      const bar = document.createElement('div');
      bar.className = 'gv-bar';
      const mk = (txt, title, fn) => {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'gv-btn'; b.title = title; b.setAttribute('aria-label', title);
        b.innerHTML = txt; b.addEventListener('click', fn); bar.appendChild(b); return b;
      };
      mk('+', 'Zoom in', () => this.zoom(1.3));
      mk('−', 'Zoom out', () => this.zoom(1 / 1.3));
      mk('Fit', 'Fit diagram to view', () => this.fit());
      mk('Re-layout', 'Reset node positions', () => this.relayout());
      this.fsBtn = mk('Full screen', 'Toggle full screen', () => {
        this.container.classList.toggle('gv-full');
        this.fsBtn.textContent = this.container.classList.contains('gv-full') ? 'Close' : 'Full screen';
        setTimeout(() => this.fit(), 30);
      });
      mk('SVG', 'Download as SVG', () => download(`${this.opts.title}.svg`, new Blob([this.toSVG(themeColors(this.container))], { type: 'image/svg+xml' })));
      mk('PNG', 'Download as PNG', async () => download(`${this.opts.title}.png`, await this.toPNG()));
      this.container.appendChild(bar);
      const legend = document.createElement('div');
      legend.className = 'gv-legend';
      legend.innerHTML = '<span><i class="lg start"></i>start</span><span><i class="lg final"></i>final (double circle)</span><span><i class="lg normal"></i>normal</span>';
      this.container.appendChild(legend);
    }

    _bind() {
      const svg = this.svg;
      let drag = null;
      const toWorld = (ev) => {
        const r = svg.getBoundingClientRect();
        const v = this.vb;
        const s = Math.max(v.w / r.width, v.h / r.height);       // preserveAspectRatio: meet
        const ox = (r.width - v.w / s) / 2, oy = (r.height - v.h / s) / 2;
        return { x: v.x + (ev.clientX - r.left - ox) * s, y: v.y + (ev.clientY - r.top - oy) * s, s };
      };
      svg.addEventListener('pointerdown', (ev) => {
        const nodeEl = ev.target.closest && ev.target.closest('.gv-node');
        const w = toWorld(ev);
        if (nodeEl) {
          const id = nodeEl.getAttribute('data-id');
          const p = this.pos.get(id);
          drag = { type: 'node', id, dx: w.x - p.x, dy: w.y - p.y };
        } else {
          drag = { type: 'pan', sx: ev.clientX, sy: ev.clientY, vb: Object.assign({}, this.vb), s: w.s };
        }
        svg.setPointerCapture(ev.pointerId);
      });
      svg.addEventListener('pointermove', (ev) => {
        if (!drag) return;
        if (drag.type === 'node') {
          const w = toWorld(ev);
          this.pos.set(drag.id, { x: w.x - drag.dx, y: w.y - drag.dy });
        } else {
          this.vb = { x: drag.vb.x - (ev.clientX - drag.sx) * drag.s, y: drag.vb.y - (ev.clientY - drag.sy) * drag.s, w: drag.vb.w, h: drag.vb.h };
          this._applyVB();
          return;
        }
        if (!this._raf) this._raf = requestAnimationFrame(() => { this._raf = 0; this.render(); });
      });
      const end = () => { drag = null; };
      svg.addEventListener('pointerup', end);
      svg.addEventListener('pointercancel', end);
      svg.addEventListener('wheel', (ev) => {
        ev.preventDefault();
        const w = toWorld(ev);
        this.zoom(ev.deltaY < 0 ? 1.15 : 1 / 1.15, w.x, w.y);
      }, { passive: false });
      svg.addEventListener('dblclick', () => this.fit());
      window.addEventListener('resize', () => { if (this.container.isConnected) this.fit(); });
    }
  }

  function norm(x, y) { const l = Math.hypot(x, y) || 1; return [x / l, y / l]; }
  function download(name, blob) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }

  global.GraphView = GraphView;
  global.GV_LIGHT = LIGHT;
  global.gvDownload = download;
})(window);
