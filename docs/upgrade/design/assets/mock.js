/* Shared by all mockups. The figures are computed from DATA, which is real backend output. */
const params = new URLSearchParams(location.search);
const root = document.documentElement;
root.dataset.theme = params.get("theme") ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

const $ = (selector, within = document) => within.querySelector(selector);
const $$ = (selector, within = document) => [...within.querySelectorAll(selector)];
const make = (name, attributes = {}, ...children) => {
  const svg = ["svg", "g", "path", "circle", "text", "line", "title"].includes(name);
  const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", name) : document.createElement(name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
};

const STAGES = DATA.stages;
const COLOR = { dense: "var(--dense)", bm25: "var(--bm25)", fused: "var(--hybrid)", reranked: "var(--rerank)" };
const place = (key) => {
  const p = DATA.passages[key];
  return p.page ? `${p.file}, page ${p.page}` : p.file;
};

/** The same formula as backend/app/retrieval/fusion.py, so tuning needs no request. */
function fuse(dense, bm25, { k = 60, denseWeight = 1, bm25Weight = 1 } = {}) {
  const score = new Map(), best = new Map();
  for (const [ranking, weight] of [[dense, denseWeight], [bm25, bm25Weight]]) {
    if (!weight) continue;
    ranking.forEach((key, i) => {
      score.set(key, (score.get(key) ?? 0) + weight / (k + i + 1));
      best.set(key, Math.min(best.get(key) ?? Infinity, i + 1));
    });
  }
  return [...score.keys()].sort((a, b) => score.get(b) - score.get(a) || best.get(a) - best.get(b));
}
/** Reranker scores are known for every passage in DATA, so this is a sort. */
const rerank = (fused, candidates) =>
  fused.slice(0, candidates).sort((a, b) => DATA.passages[b].rerank - DATA.passages[a].rerank);

const curve = (a, b) => `M${a.x} ${a.y}C${(a.x + b.x) / 2} ${a.y} ${(a.x + b.x) / 2} ${b.y} ${b.x} ${b.y}`;

/**
 * Draws rankings as columns of dots and connects each passage across them.
 * columns: {name, color, ranking, x, top, visible}; links: pairs of column indexes.
 */
function ladders(target, { columns, links, keys, row = 15, width, height, active, onPick, labels, neutral, before }) {
  const svg = make("svg", { viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": "Ranks of each passage per stage" });
  const at = (column, key) => {
    const rank = column.ranking.indexOf(key) + 1;
    if (!rank) return null;
    const slot = Math.min(rank, column.visible + 1);
    return { x: column.x, y: column.top + 24 + (slot - 0.5) * (column.row ?? row), rank, beyond: rank > column.visible };
  };
  for (const c of columns) {
    svg.append(make("text", { x: c.x, y: c.top + 11, "text-anchor": c.anchor ?? "middle", class: "col" }, c.name));
    const shown = Math.min(c.visible, c.ranking.length);
    for (let i = 0; i < shown; i++)
      svg.append(make("circle", { cx: c.x, cy: c.top + 24 + (i + 0.5) * (c.row ?? row), r: 1.6, class: "ghost" }));
    if (keys.some((key) => at(c, key)?.beyond))
      svg.append(make("text", { x: c.x - 11, y: c.top + 24 + (c.visible + 0.5) * row + 4, "text-anchor": "end", class: "tick" }, `after ${c.visible}`));
  }
  const last = columns.length - 1;
  for (const key of [...keys].reverse()) {
    const on = active === key;
    const g = make("g", { class: `trace${on ? " on" : ""}${active && !on ? " off" : ""}`, tabindex: 0, role: "button", "aria-label": `${place(key)}, ${DATA.passages[key].section}` });
    for (const [from, to] of links) {
      const a = at(columns[from], key), b = at(columns[to], key);
      if (a && b) g.append(make("path", { d: curve(a, b), stroke: neutral ? "var(--ink)" : columns[from === last - 1 ? last : from].color }));
    }
    for (const c of columns) {
      const p = at(c, key);
      if (p) g.append(make("circle", { cx: p.x, cy: p.y, r: on ? 5.5 : 4.2, fill: c.color, class: "dot" }));
    }
    const end = at(columns[last], key);
    if (end && labels) {
      const old = before?.indexOf(key) + 1 || null;
      const move = before && old !== end.rank ? (old ? ` (was ${old})` : " (new)") : "";
      g.append(make("text", { x: end.x + 14, y: end.y + 4.5, class: "label" }, `${end.rank}  ${DATA.passages[key].section}${move}`));
    }
    g.append(make("title", {}, `${place(key)}: ${columns.map((c) => `${c.name} ${at(c, key)?.rank ?? "not found"}`).join(", ")}`));
    const pick = () => onPick?.(key);
    g.addEventListener("click", pick);
    g.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), pick()));
    svg.append(g);
  }
  target.replaceChildren(svg);
}

/** Dense and BM25 above each other, then fused, then reranked: the path of the search. */
function flow(target, { row = 11, visible = 8, fusedVisible = 16, width = 620, labels = true, end = 21, ...rest }) {
  const block = 24 + (visible + 1) * row, height = 2 * block + 14;
  const center = (n, size = row) => Math.max(0, (height - 24 - n * size) / 2);
  const x = labels ? [70, width * 0.36, width * 0.62] : [70, width * 0.5, width - 24];
  ladders(target, {
    width, height, row, labels, links: [[0, 2], [1, 2], [2, 3]], keys: DATA.final,
    columns: [
      { name: "Dense", color: COLOR.dense, ranking: STAGES.dense.ranking, x: x[0], top: 0, visible },
      { name: "BM25", color: COLOR.bm25, ranking: STAGES.bm25.ranking, x: x[0], top: block + 14, visible },
      { name: "Fused", color: COLOR.fused, ranking: STAGES.fused.ranking, x: x[1], top: center(fusedVisible + 1), visible: fusedVisible },
      { name: "Reranked", color: COLOR.reranked, ranking: STAGES.reranked.ranking, x: x[2], top: center(DATA.final.length, end), visible: DATA.final.length, row: end },
    ],
    ...rest,
  });
}

/** Marks of a passage on its page, in per cent. */
function marks(sheet, key, className) {
  for (let [x0, y0, x1, y1] of DATA.passages[key].positions.rects) {
    // Line boxes overlap a little; without this the overlap would be marked twice.
    y0 += 0.0014; y1 -= 0.0014;
    const mark = make("i", { class: className, "data-key": key });
    Object.assign(mark.style, { left: `${x0 * 100}%`, top: `${y0 * 100}%`, width: `${(x1 - x0) * 100}%`, height: `${(y1 - y0) * 100}%` });
    sheet.append(mark);
  }
}

addEventListener("DOMContentLoaded", () => {
  for (const link of $$("a[data-keep]")) link.href += `?theme=${root.dataset.theme}`;
  for (const button of $$("[data-theme-button]")) {
    const label = () => (button.textContent = root.dataset.theme === "dark" ? "Light theme" : "Dark theme");
    label();
    button.addEventListener("click", () => {
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      label();
      dispatchEvent(new Event("resize"));
    });
  }
});
