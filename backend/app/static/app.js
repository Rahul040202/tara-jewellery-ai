/* Tara: fine jewellery concierge (front end)
   Backend contract: POST {API_URL}/api/chat with { message, history, context }, where history
   holds the earlier customer messages of this chat and context what the chat shows (see
   chatContext); streamed back as server-sent events of type "recommendations", "focus",
   "status", "token", "error" or "done". */

const API_URL = window.TARA_API_URL || window.location.origin;
const STORE_KEY = 'tara.saved.v1';

const $ = (selector, root = document) => root.querySelector(selector);

const stage = $('#stage');
const messagesEl = $('#messages');
const welcome = $('#welcome');
const form = $('#composer');
const input = $('#prompt');
const sendButton = $('#send');
const imageInput = $('#image-input');
const sheet = $('#sheet');
const sheetTitle = $('#sheet-title');
const sheetBody = $('#sheet-body');
const sheetBack = $('#sheet-back');
const savedCount = $('#saved-count');
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

let busy = false;
let controller = null;
let requestId = 0;
let pinned = true;          // is the reader at the bottom of the conversation?
// What the chat shows, sent with each message so "the second one" or "show more" make sense
let chatContext = emptyContext();
let conversation = [];      // customer messages sent in this chat, oldest first
const HISTORY_LIMIT = 6;
let sheetState = null;      // { type: 'saved' } | { type: 'detail', product, back }

const saved = loadSaved();

/* ---------- Small helpers ---------- */

function emptyContext() {
  return { shown_ids: [], filters: {}, query: null, focus_id: null };
}

/* Remember the pieces on screen: a new result set, or more appended to the last one. */
function remember(products, { filters = {}, query = null, append = false } = {}) {
  const ids = products.map(product => String(product.product_id ?? '')).filter(Boolean);
  if (append) {
    chatContext.shown_ids = [...new Set([...chatContext.shown_ids, ...ids])];
  } else {
    chatContext = { ...chatContext, shown_ids: ids, filters, query };
  }
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

const SVG_NS = 'http://www.w3.org/2000/svg';
function icon(name, className = 'icon') {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', className);
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(SVG_NS, 'use');
  use.setAttribute('href', `#${name}`);
  svg.append(use);
  return svg;
}

function iconButton(className, iconName, label) {
  const btn = el('button', className);
  btn.type = 'button';
  btn.append(icon(iconName), el('span', '', label));
  return btn;
}

const titleCase = s => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '');
const clean = s => String(s || '').replace(/\s+/g, ' ').trim();
const productKey = p => String(p.product_id ?? p.name ?? '');
const metalColours = p => (p.metal_colours || []).map(titleCase).join(' & ');
const metalLine = p => [p.metal_purity, metalColours(p), p.metal].filter(Boolean).join(' ') || titleCase(p.category) || 'Fine jewellery';

function formatPrice(price) {
  return price == null ? null : `₹${Number(price).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

function imageFor(product) {
  const category = (product.category || '').toLowerCase();
  const imageId = product.image_id || product.product_id;
  const url = imageId && category
    ? `${API_URL}/images/${encodeURIComponent(category)}/${encodeURIComponent(imageId)}.jpg`
    : product.image_url || '';
  return url ? url.replace('http://localhost:8000', API_URL) : '';
}

const GEM_COLOURS = {
  sapphire: '#1F3F9E', ruby: '#B3122A', emerald: '#0E7A3E', diamond: '#BFD3E6',
  amethyst: '#7B4BB0', pearl: '#E6DFCF', topaz: '#E3A72F', garnet: '#7F1020',
  opal: '#B9D8E8', turquoise: '#3BB5A9', aquamarine: '#7FD1D6', tanzanite: '#4B4FB3',
};
function gemColour(name) {
  const n = String(name).toLowerCase();
  const hit = Object.keys(GEM_COLOURS).find(key => n.includes(key));
  return hit ? GEM_COLOURS[hit] : '#C29B2E';
}

function gemTag(name) {
  const tag = el('span', 'tag');
  const dot = el('i', 'gem-dot');
  dot.style.setProperty('--gem', gemColour(name));
  tag.append(dot, document.createTextNode(titleCase(String(name))));
  return tag;
}

/* ---------- Saved pieces (kept in this browser) ---------- */

const SNAPSHOT_FIELDS = ['product_id', 'name', 'category', 'metal', 'metal_purity', 'metal_colours', 'price', 'gemstones', 'stone_types', 'styles', 'description', 'image_url'];
function snapshot(product) {
  const out = {};
  SNAPSHOT_FIELDS.forEach(f => { if (product[f] != null) out[f] = product[f]; });
  return out;
}

function loadSaved() {
  try {
    const list = JSON.parse(localStorage.getItem(STORE_KEY) || '[]');
    return new Map(list.map(p => [productKey(p), p]));
  } catch { return new Map(); }
}
function persistSaved() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify([...saved.values()])); } catch { /* storage unavailable */ }
}

function toggleSaved(product) {
  const key = productKey(product);
  if (saved.has(key)) saved.delete(key); else saved.set(key, snapshot(product));
  persistSaved();
  syncSaved();
}

function syncSaved() {
  savedCount.textContent = saved.size;
  savedCount.hidden = saved.size === 0;
  document.querySelectorAll('[data-save-key]').forEach(btn => {
    const on = saved.has(btn.dataset.saveKey);
    btn.setAttribute('aria-pressed', String(on));
    const label = btn.querySelector('.save-label');
    if (label) label.textContent = on ? 'Saved' : 'Save';
  });
  if (sheet.open && sheetState?.type === 'saved') renderSaved();
}

function buildSaveButton(product) {
  const btn = el('button', 'save-btn');
  btn.type = 'button';
  btn.dataset.saveKey = productKey(product);
  btn.setAttribute('aria-pressed', String(saved.has(productKey(product))));
  btn.setAttribute('aria-label', `Save ${product.name || 'this piece'}`);
  btn.append(icon('i-heart', 'icon i-off'), icon('i-heart-fill', 'icon i-on'));
  btn.addEventListener('click', event => {
    event.stopPropagation();
    toggleSaved(product);
    btn.classList.remove('pop'); void btn.offsetWidth; btn.classList.add('pop');
  });
  return btn;
}

/* ---------- Scrolling ---------- */

stage.addEventListener('scroll', () => {
  pinned = stage.scrollHeight - stage.scrollTop - stage.clientHeight < 140;
}, { passive: true });

function scrollToBottom({ force = false, smooth = false } = {}) {
  if (!force && !pinned) return;
  stage.scrollTo({ top: stage.scrollHeight, behavior: smooth && !reduceMotion.matches ? 'smooth' : 'auto' });
}

/* ---------- Light, safe formatting for assistant text ---------- */

function inline(parent, text) {
  text.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g).forEach(part => {
    if (!part) return;
    if (part.length > 4 && part.startsWith('**') && part.endsWith('**')) parent.append(el('strong', '', part.slice(2, -2)));
    else if (part.length > 2 && part.startsWith('*') && part.endsWith('*')) parent.append(el('em', '', part.slice(1, -1)));
    else parent.append(document.createTextNode(part));
  });
}

function renderRich(target, text) {
  const frag = document.createDocumentFragment();
  text.replace(/\r/g, '').trim().split(/\n{2,}/).forEach(block => {
    const lines = block.split('\n').filter(l => l.trim());
    if (!lines.length) return;
    const bullet = /^\s*[-*•]\s+/;
    const numbered = /^\s*\d+[.)]\s+/;
    if (lines.every(l => bullet.test(l))) {
      const ul = el('ul');
      lines.forEach(l => { const li = el('li'); inline(li, l.replace(bullet, '')); ul.append(li); });
      frag.append(ul);
    } else if (lines.every(l => numbered.test(l))) {
      const ol = el('ol');
      lines.forEach(l => { const li = el('li'); inline(li, l.replace(numbered, '')); ol.append(li); });
      frag.append(ol);
    } else {
      const p = el('p');
      lines.forEach((l, i) => { if (i) p.append(document.createElement('br')); inline(p, l.replace(/^#{1,6}\s+/, '')); });
      frag.append(p);
    }
  });
  target.replaceChildren(frag);
}

/* ---------- Product cards ---------- */

function buildPhoto(product, extraClass = '') {
  const photo = el('div', `product-photo ${extraClass}`.trim());
  const fallback = el('div', 'photo-fallback');
  fallback.append(icon('i-gem', 'fallback-gem'));
  photo.append(fallback);
  const src = imageFor(product);
  if (src) {
    const img = document.createElement('img');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.addEventListener('load', () => photo.classList.add('loaded'));
    img.addEventListener('error', () => img.remove());
    img.src = src;
    photo.append(img);
  }
  return photo;
}

function buildPrice(product, className) {
  const price = formatPrice(product.price);
  const node = el('span', `${className}${price ? '' : ' request'}`, price || 'Price on request');
  return node;
}

function renderProduct(product, { featured = false, badge = false, index = 0 } = {}) {
  const card = el('article', `product-card${featured ? ' featured' : ''}`);
  card.dataset.productId = String(product.product_id ?? '');
  card.style.setProperty('--i', index);

  const photo = buildPhoto(product);
  if (badge) {
    const b = el('span', 'badge');
    b.append(icon('i-spark'), document.createTextNode('Best match'));
    photo.append(b);
  }
  photo.append(buildSaveButton(product));

  const info = el('div', 'product-info');
  info.append(el('p', 'metal', metalLine(product)));
  info.append(el('h3', '', product.name || 'A timeless piece'));
  if (featured && product.description) info.append(el('p', 'product-description', clean(product.description)));

  const tags = el('div', 'tag-row');
  const stones = product.stone_types?.length ? product.stone_types : product.gemstones || [];
  stones.slice(0, 2).forEach(g => tags.append(gemTag(g)));
  (product.styles || []).slice(0, 1).forEach(s => tags.append(el('span', 'tag', titleCase(String(s)))));
  if (tags.children.length) info.append(tags);

  const foot = el('div', 'product-foot');
  const name = product.name || 'this piece';
  const similar = iconButton('card-btn', 'i-similar', 'Similar');
  similar.setAttribute('aria-label', `Show pieces that look like ${name}`);
  similar.addEventListener('click', event => { event.stopPropagation(); showSimilar(product); });
  const setBtn = iconButton('card-btn set', 'i-set', 'Matching set');
  setBtn.setAttribute('aria-label', `Show a matching set for ${name}`);
  setBtn.addEventListener('click', event => { event.stopPropagation(); showMatchingSet(product); });
  // Details opens through the card's own click handler
  const details = iconButton('card-btn details', 'i-eye', 'Details');
  details.setAttribute('aria-label', `View details for ${name}`);
  const buttons = el('div', 'card-actions');
  buttons.append(similar, setBtn, details);
  foot.append(buildPrice(product, 'product-price'), buttons);
  info.append(foot);

  card.append(photo, info);
  card.addEventListener('click', () => openDetail(product));
  return card;
}

function showProducts(reply, products, filters = {}, before = null, { title = 'for you', allowMore = true, query = null } = {}) {
  if (!products.length) return 0;
  const block = el('section', 'recommendation-block');
  block.setAttribute('aria-label', 'Recommended pieces');

  const heading = el('div', 'results-heading');
  heading.append(el('p', 'results-title', `${products.length} ${products.length === 1 ? 'piece' : 'pieces'} ${title}`), el('span', 'rule'));

  const grid = el('div', 'product-grid');
  products.forEach((product, index) => grid.append(renderProduct(product, {
    featured: index === 0,
    badge: index === 0 && products.length > 1,
    index,
  })));

  block.append(heading, grid);
  if (allowMore && query && products.length >= 10) {
    const moreWrap = el('div', 'load-more-wrap');
    const more = el('button', 'load-more-btn', 'Load more pieces');
    more.type = 'button';
    const page = { filters, query };
    more.addEventListener('click', () => loadMoreProducts(more, grid, heading, page));
    moreWrap.append(more);
    block.append(moreWrap);
  }
  // Photos first: the cards sit above the reply text that streams in below them.
  if (before) reply.content.insertBefore(block, before);
  else reply.content.append(block);
  scrollToBottom();
  return products.length;
}

async function loadMoreProducts(button, grid, heading, page) {
  const currentCount = grid.children.length;
  const limit = 9;
  const onScreen = [...grid.children].map(card => card.dataset.productId).filter(Boolean);
  // The latest results may have grown through "show more" in the chat too
  const latest = page.query === chatContext.query;
  const exclude = [...new Set([...onScreen, ...(latest ? chatContext.shown_ids : [])])];
  button.disabled = true;
  button.textContent = 'Finding more pieces…';
  try {
    const response = await fetch(`${API_URL}/api/search/products`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ query: page.query, filters: page.filters || {}, exclude_ids: exclude, limit }),
    });
    if (!response.ok) throw new Error('Could not show more pieces. Please try again.');
    const payload = await response.json();
    const next = (payload.products || []).filter(product => !exclude.includes(String(product.product_id)));
    next.forEach((product, index) => grid.append(renderProduct(product, { index: currentCount + index })));
    if (latest) remember(next, { append: true });
    heading.querySelector('.results-title').textContent = `${grid.children.length} ${grid.children.length === 1 ? 'piece' : 'pieces'} for you`;
    if (next.length < limit || grid.children.length >= 200) {
      button.closest('.load-more-wrap').remove();
    } else {
      button.disabled = false;
      button.textContent = 'Load more pieces';
    }
    scrollToBottom();
  } catch (error) {
    button.disabled = false;
    button.textContent = error.message || 'Try loading more';
  }
}

/* ---------- Side panel: piece details and saved pieces ---------- */

function openSheet(state) {
  sheetState = state;
  renderSheet();
  if (!sheet.open) sheet.showModal();
  sheetBody.scrollTop = 0;
}

function renderSheet() {
  if (sheetState.type === 'saved') renderSaved();
  else renderDetail(sheetState.product, sheetState.back, sheetState);
}

async function openDetail(product, back = false) {
  const productId = product.product_id;
  if (productId) chatContext.focus_id = String(productId);
  const state = { type: 'detail', product, back, loading: Boolean(productId), error: null };
  openSheet(state);
  if (!productId) return;

  try {
    const response = await fetch(`${API_URL}/api/products/${encodeURIComponent(productId)}`);
    if (!response.ok) throw new Error(response.status === 404 ? 'This piece is no longer in the catalogue.' : 'Could not load full product details.');
    const details = await response.json();
    if (sheetState === state) {
      state.product = details;
      state.loading = false;
      renderSheet();
    }
  } catch (error) {
    if (sheetState === state) {
      state.loading = false;
      state.error = error.message;
      renderSheet();
    }
  }
}

function specRow(label, value) {
  const row = el('div', 'spec-row');
  const dd = el('dd');
  if (typeof value === 'string') dd.textContent = value; else dd.append(...value);
  row.append(el('dt', '', label), dd);
  return row;
}

function renderDetail(product, back, state = {}) {
  sheetTitle.textContent = 'Piece details';
  sheetBack.hidden = !back;

  const name = product.name || 'this piece';
  const frag = document.createDocumentFragment();
  frag.append(buildPhoto(product, 'detail-photo'));

  const text = el('div', 'detail-text');
  text.append(el('p', 'metal', metalLine(product)));
  text.append(el('h3', 'detail-name', product.name || 'A timeless piece'));
  text.append(buildPrice(product, 'detail-price'));
  if (product.description) text.append(el('p', 'detail-desc', clean(product.description)));

  const specs = el('dl', 'specs');
  const omitted = new Set(['_id', 'product_id', 'name', 'price', 'description', 'image_url', 'attribute_sources']);
  Object.entries(product).forEach(([key, value]) => {
    if (omitted.has(key) || value == null || value === '' || (Array.isArray(value) && !value.length)) return;
    const label = key.replace(/_/g, ' ').replace(/\b\w/g, char => char.toUpperCase());
    const formatted = Array.isArray(value)
      ? value.map(item => typeof item === 'object' ? JSON.stringify(item) : String(item)).join(', ')
      : typeof value === 'object' ? JSON.stringify(value) : String(value);
    specs.append(specRow(label, formatted));
  });
  if (specs.children.length) text.append(specs);
  frag.append(text);
  if (state.loading) frag.append(el('p', 'detail-status', 'Loading full product details…'));
  else if (state.error) frag.append(el('p', 'detail-status', state.error));

  const actions = el('div', 'sheet-actions');
  const ask = iconButton('btn btn-primary', 'i-chat', 'Ask Tara about this');
  ask.addEventListener('click', () => { sheet.close(); sendMessage(`Tell me more about the ${name}.`, { interrupt: true }); });

  const save = el('button', 'btn');
  save.type = 'button';
  save.dataset.saveKey = productKey(product);
  save.setAttribute('aria-pressed', String(saved.has(productKey(product))));
  save.append(icon('i-heart', 'icon i-off'), icon('i-heart-fill', 'icon i-on'), el('span', 'save-label', saved.has(productKey(product)) ? 'Saved' : 'Save'));
  save.addEventListener('click', () => toggleSaved(product));

  const similar = iconButton('btn', 'i-similar', 'Similar');
  similar.addEventListener('click', () => { sheet.close(); showSimilar(product); });

  const completeSet = iconButton('btn set', 'i-set', 'Matching set');
  completeSet.addEventListener('click', () => { sheet.close(); showMatchingSet(product); });

  actions.append(ask, save, similar, completeSet);
  frag.append(actions);
  sheetBody.replaceChildren(frag);
}

function renderSaved() {
  sheetTitle.textContent = 'Saved pieces';
  sheetBack.hidden = true;

  if (!saved.size) {
    const empty = el('div', 'empty');
    empty.append(icon('i-gem', 'icon'), el('h3', '', 'Nothing saved yet'), el('p', '', 'Tap the heart on any piece to keep it here while you keep looking.'));
    sheetBody.replaceChildren(empty);
    return;
  }

  const list = el('ul', 'saved-list');
  [...saved.values()].reverse().forEach(product => {
    const li = el('li', 'saved-item');
    li.append(buildPhoto(product));

    const meta = el('div', 'saved-meta');
    const open = el('button', 'open-btn');
    open.type = 'button';
    open.append(el('strong', '', product.name || 'A timeless piece'));
    meta.append(open, el('span', '', [metalLine(product), formatPrice(product.price)].filter(Boolean).join(', ')));
    li.append(meta);

    const remove = el('button', 'icon-btn remove-btn');
    remove.type = 'button';
    remove.setAttribute('aria-label', `Remove ${product.name || 'this piece'} from saved`);
    remove.append(icon('i-heart-fill'));
    remove.addEventListener('click', event => { event.stopPropagation(); toggleSaved(product); });
    li.append(remove);

    li.addEventListener('click', () => openDetail(product, true));
    list.append(li);
  });
  sheetBody.replaceChildren(list);
}

sheet.addEventListener('click', event => { if (event.target === sheet) sheet.close(); });
$('#sheet-close').addEventListener('click', () => sheet.close());
sheetBack.addEventListener('click', () => openSheet({ type: 'saved' }));
$('#open-saved').addEventListener('click', () => openSheet({ type: 'saved' }));

/* ---------- Conversation ---------- */

function addMessage(role, text = '') {
  const row = el('div', `message-row ${role}`);
  if (role === 'assistant') {
    const avatar = el('div', 'assistant-avatar');
    avatar.append(icon('i-gem', 'icon'));
    row.append(avatar);
  }
  const content = el('div', 'message-content');
  if (role === 'user') content.append(el('div', 'user-bubble', text));
  else content.append(el('div', 'assistant-name', 'Tara Jewellery'));
  row.append(content);
  messagesEl.append(row);
  return { row, content };
}

function buildThinking(label = 'Looking through the collection…') {
  const node = el('div', 'thinking');
  const dots = el('span', 'thinking-dots');
  dots.append(el('i'), el('i'), el('i'));
  node.append(dots, el('span', '', label));
  return node;
}

// The router reads these as a similar / matching-set request for the first card (chat_patterns)
const FEATURE_FOLLOWUPS = [
  ['i-similar', 'Similar to best match', 'Show me more like the first one'],
  ['i-set', 'Matching set for best match', 'What goes with the first one?'],
];
// Each phrase is read as a change to the pieces on screen (chat_patterns.REFINEMENTS)
const REFINEMENTS = [
  ['Lower price', 'Show me cheaper options'],
  ['Lighter', 'Show me lighter pieces'],
  ['Bigger', 'Show me bigger pieces'],
];

function addFollowups(reply) {
  document.querySelectorAll('.followups').forEach(n => n.remove());
  const wrap = el('div', 'followups');
  wrap.setAttribute('role', 'group');
  wrap.setAttribute('aria-label', 'Next steps for these results');
  wrap.append(el('span', 'followups-label', 'Try'));
  FEATURE_FOLLOWUPS.forEach(([iconName, label, phrase]) => {
    const chip = iconButton('chip chip-sm chip-feature', iconName, label);
    chip.addEventListener('click', () => sendMessage(phrase, { display: label, interrupt: true }));
    wrap.append(chip);
  });
  REFINEMENTS.forEach(([label, phrase]) => {
    const chip = el('button', 'chip chip-sm', label);
    chip.type = 'button';
    chip.addEventListener('click', () => sendMessage(phrase, { display: label, interrupt: true }));
    wrap.append(chip);
  });
  reply.content.append(wrap);
  scrollToBottom();
}

function retryMessage(query) {
  const sent = conversation.lastIndexOf(query);
  if (sent >= 0) conversation.splice(sent, 1);
  sendMessage(query, { interrupt: true });
}

function showError(reply, userRow, query, error, {
  retryWith = () => retryMessage(query),
  title = 'The concierge didn’t reply.',
  retryLabel = 'Try again',
} = {}) {
  const note = el('div', 'error-note');
  note.setAttribute('role', 'alert');
  const text = el('div', 'error-text');
  text.append(el('strong', '', title), el('span', '', error.message || 'Check your connection and try again.'));
  const retry = el('button', 'retry-btn');
  retry.type = 'button';
  retry.append(icon('i-retry'), document.createTextNode(retryLabel));
  retry.addEventListener('click', () => {
    userRow.row.remove(); reply.row.remove();
    retryWith();
  });
  note.append(text, retry);
  reply.content.append(note);
}

function setBusy(state) {
  busy = state;
  messagesEl.setAttribute('aria-busy', String(state));
  sendButton.dataset.mode = state ? 'stop' : 'send';
  sendButton.setAttribute('aria-label', state ? 'Stop reply' : 'Send message');
  sendButton.replaceChildren(icon(state ? 'i-stop' : 'i-arrow-up'));
  updateSend();
}

function updateSend() { sendButton.disabled = !busy && !input.value.trim(); }

function parseEvent(chunk) {
  const data = chunk.split('\n').filter(l => l.startsWith('data:')).map(l => l.slice(5).trimStart()).join('\n');
  if (!data || data === '[DONE]') return null;
  try { return JSON.parse(data); } catch { return null; }
}

async function sendMessage(value, opts = {}) {
  const query = value.trim();
  if (!query) return;
  if (busy) {
    if (!opts.interrupt) return;
    controller?.abort();
  }

  const id = ++requestId;
  controller = new AbortController();
  const history = conversation.slice(-HISTORY_LIMIT);
  conversation.push(query);
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const userRow = addMessage('user', opts.display || query);
  const reply = addMessage('assistant');
  const thinking = buildThinking();
  const copy = el('div', 'assistant-copy');
  reply.content.append(thinking, copy);

  setBusy(true);
  pinned = true;
  scrollToBottom({ force: true, smooth: true });

  let text = '';
  let shown = 0;
  let received = false;
  let matchingSetMode = false;

  const handle = event => {
    if (!event) return;
    if (event.type === 'recommendations') {
      received = true;
      const products = event.products || [];
      const mode = event.mode || 'new';
      if (mode === 'matching_set') {
        matchingSetMode = true;
        let meta = {};
        try { meta = JSON.parse(event.query || '{}'); } catch {}
        const productId = meta.product_id;
        const matchResp = { product_id: productId, available_categories: meta.available_categories || [], groups: event.groups || [] };
        const fetchFn = cats => {
          const u = `${API_URL}/api/search/matching-set/${encodeURIComponent(productId || '')}`;
          return fetchJson(`${u}?categories=${encodeURIComponent(cats.join(','))}&limit=6`);
        };
        shown += matchResp.groups.reduce((s, g) => s + (g.products || []).length, 0);
        showMatchingSetSection(reply.content, matchResp, fetchFn);
      } else {
        const title = { more: 'more for you', similar: 'with a similar look' }[mode] || 'for you';
        shown += showProducts(reply, products, event.filters || {}, copy, { title, query: event.query, allowMore: mode !== 'similar' });
        if (products.length) remember(products, { filters: event.filters || {}, query: event.query ?? null, append: mode === 'more' });
      }
      if (text) thinking.remove();
      else {
        // Keep an indicator under the cards until the reply's first words arrive.
        thinking.lastChild.textContent = 'Writing a reply…';
        reply.content.insertBefore(thinking, copy);
      }
    } else if (event.type === 'focus') {
      chatContext.focus_id = event.product_id;
    } else if (event.type === 'token') {
      thinking.remove(); received = true;
      text += event.content ?? '';
      renderRich(copy, text);
      scrollToBottom();
    } else if (event.type === 'error') {
      throw new Error(event.message || 'Chat processing failed.');
    }
  };

  try {
    const response = await fetch(`${API_URL}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ message: query, history, context: chatContext }),
      signal: controller.signal,
    });
    if (!response.ok || !response.body) throw new Error(`Chat could not connect (${response.status}). Check that the Tara API is running.`);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value: bytes, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(bytes, { stream: true }).replace(/\r\n/g, '\n');
      const chunks = buffer.split('\n\n');
      buffer = chunks.pop() || '';
      chunks.forEach(chunk => handle(parseEvent(chunk)));
    }
    if (buffer.trim()) handle(parseEvent(buffer));

    if (id !== requestId) return;
    if (!text && !shown) {
      copy.textContent = 'I couldn’t find a match for that. Try naming a gemstone, a metal or a budget.';
    } else if (shown && !matchingSetMode) {
      addFollowups(reply);
    }
  } catch (error) {
    if (error.name === 'AbortError') {
      if (id === requestId && !received) { copy.textContent = 'Stopped before a reply arrived.'; copy.classList.add('muted'); }
      return;
    }
    if (id !== requestId) return;
    showError(reply, userRow, query, error);
  } finally {
    thinking.remove();
    if (id === requestId) { controller = null; setBusy(false); }
  }
}

/* ---------- Search by photo ---------- */

const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const MAX_IMAGE_SIDE = 1024;
const CATEGORIES = ['rings', 'earrings', 'necklaces', 'pendants', 'bangles', 'bracelets'];
const CATEGORY_PHRASE = {
  rings: 'a ring', earrings: 'a pair of earrings', necklaces: 'a necklace',
  pendants: 'a pendant', bangles: 'a bangle', bracelets: 'a bracelet',
};

const isImageFile = file => file && (file.type.startsWith('image/') || /\.(heic|heif)$/i.test(file.name));

/* Re-encode as a downscaled JPEG so HEIC, AVIF and large phone photos upload reliably. */
async function prepareImage(file) {
  if (!isImageFile(file)) throw new Error('That file isn’t a photo. Choose a JPG, PNG, HEIC or WebP image.');
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.9));
    if (blob) return new File([blob], 'photo.jpg', { type: 'image/jpeg' });
  } catch {
    // The browser can't decode it (e.g. HEIC in Chrome); the server will try
  }
  if (file.size > MAX_IMAGE_BYTES) throw new Error('That photo is larger than 8 MB. Try a smaller one.');
  return file;
}

function buildImageBubble(row, label = 'Find similar') {
  const bubble = $('.user-bubble', row.content);
  bubble.classList.add('image-bubble');
  const frame = el('div', 'image-placeholder');
  frame.append(icon('i-image'));
  const caption = el('span', 'image-caption');
  caption.append(icon('i-camera'), document.createTextNode(label));
  bubble.append(frame, caption);
  return src => {
    const thumb = document.createElement('img');
    thumb.alt = 'Your photo';
    thumb.addEventListener('load', () => { URL.revokeObjectURL(thumb.src); frame.replaceWith(thumb); }, { once: true });
    thumb.src = URL.createObjectURL(src);
  };
}

function describeLook(attributes = {}) {
  const look = (attributes.look || [])[0];
  const metal = (attributes.metal_colours || [])[0];
  const stones = (attributes.stone_colours || [])[0];
  const words = [look, metal && `${metal}-gold`].filter(Boolean).join(' ');
  return { words, stones: stones ? ` with ${stones} stones` : '' };
}

function imageSummary(applied, detected, attributes, chosen) {
  const { words, stones } = describeLook(attributes);
  const piece = detected ? CATEGORY_PHRASE[detected].replace(/^an? /, '') : 'piece';
  const seen = words || stones ? `Looks like a ${words ? `${words} ` : ''}${piece}${stones} to me. ` : detected ? `Looks like ${CATEGORY_PHRASE[detected]} to me. ` : '';
  if (chosen && applied) return `${seen}Showing only ${applied} that look like your photo.`;
  if (applied) return `${seen}Here are the closest ${applied} in the collection.`;
  return `${seen}Here are the closest pieces in the collection.`;
}

async function searchByImage(file, category = null) {
  if (!file) return;
  if (busy) controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const userRow = addMessage('user');
  const showThumb = buildImageBubble(userRow);
  const reply = addMessage('assistant');
  const results = el('div', 'image-results');
  reply.content.append(results);
  pinned = true;
  scrollToBottom({ force: true, smooth: true });

  let upload;
  try {
    upload = await prepareImage(file);
  } catch (error) {
    showError(reply, userRow, '', error, {
      retryWith: () => pickPhoto('similar'),
      title: 'I couldn’t open that photo.',
      retryLabel: 'Choose another photo',
    });
    return;
  }
  showThumb(upload);
  await runImageSearch(upload, { userRow, reply, results }, category);
}

function buildCategoryFilter(file, view, applied, detected) {
  const active = applied || 'all';
  const row = el('div', 'image-filters');
  row.setAttribute('role', 'group');
  row.setAttribute('aria-label', 'Show only one type of piece');
  row.append(el('span', 'followups-label', 'Show only'));

  const addChip = (label, category, suggested = false) => {
    const chip = el('button', `chip chip-sm${category === active ? ' active' : ''}${suggested ? ' suggested' : ''}`);
    chip.type = 'button';
    chip.setAttribute('aria-pressed', String(category === active));
    if (suggested) {
      chip.title = `Your photo looks like ${label.toLowerCase()}`;
      chip.append(el('span', 'dot'));
    }
    chip.append(document.createTextNode(label));
    chip.addEventListener('click', () => { if (category !== active) runImageSearch(file, view, category); });
    row.append(chip);
  };

  addChip('All types', 'all');
  const ordered = detected ? [detected, ...CATEGORIES.filter(c => c !== detected)] : CATEGORIES;
  ordered.forEach(category => addChip(titleCase(category), category, category === detected));
  return row;
}

async function runImageSearch(file, view, category = null) {
  if (busy) controller?.abort();
  const id = ++requestId;
  controller = new AbortController();
  const thinking = buildThinking(category ? `Looking for ${category} like your photo…` : 'Looking for pieces like your photo…');
  view.results.replaceChildren(thinking);
  setBusy(true);

  try {
    const body = new FormData();
    body.append('image', file);
    if (category) body.append('category', category);
    const response = await fetch(`${API_URL}/api/search/image`, { method: 'POST', body, signal: controller.signal });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Image search failed (${response.status}).`);
    if (id !== requestId) return;

    thinking.remove();
    if (data.is_jewellery === false) {
      view.results.append(el('div', 'assistant-copy', 'That doesn’t look like jewellery to me. Try a close photo of a ring, necklace, earrings, pendant, bangle or bracelet.'));
      return;
    }
    const applied = data.applied_category;
    view.results.append(
      el('div', 'assistant-copy image-summary', imageSummary(applied, data.detected_category, data.attributes, Boolean(category))),
      buildCategoryFilter(file, view, applied, data.detected_category),
    );
    const title = applied ? `like yours in ${applied}` : 'like yours';
    remember(data.products || []);
    if (!showProducts({ content: view.results }, data.products || [], {}, null, { title, allowMore: false })) {
      const message = applied
        ? `I couldn’t find any ${applied} that look like this. Try another type above.`
        : 'I couldn’t find anything in the collection that looks like this. Try a clearer, closer photo of the piece.';
      view.results.append(el('div', 'assistant-copy', message));
    }
    (data.groups || []).forEach(group => {
      showProducts({ content: view.results }, group.products, {}, null, { title: `${group.category} to match`, allowMore: false });
    });
    if (data.is_jewellery !== false && (data.products || []).length > 0) {
      const ctaWrap = el('div', 'image-set-cta');
      const ctaBtn = iconButton('btn btn-set-cta', 'i-set', 'Find a matching set');
      ctaBtn.addEventListener('click', () => showMatchingSetFromImage(file));
      ctaWrap.append(ctaBtn);
      view.results.append(ctaWrap);
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== requestId) return;
    showError({ ...view.reply, content: view.results }, view.userRow, '', error, {
      retryWith: () => searchByImage(file, category),
      title: 'The photo search didn’t finish.',
    });
  } finally {
    thinking.remove();
    if (id === requestId) { controller = null; setBusy(false); }
  }
}

async function showSimilar(product) {
  if (!product.product_id) return;
  if (busy) controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const name = clean(product.name);
  addMessage('user', name ? `Similar to the ${name}` : 'Similar to this piece');
  const reply = addMessage('assistant');
  const id = ++requestId;
  controller = new AbortController();
  const thinking = buildThinking('Finding pieces that look like this…');
  reply.content.append(thinking);
  pinned = true;
  scrollToBottom({ force: true, smooth: true });
  setBusy(true);

  try {
    const url = `${API_URL}/api/search/similar/${encodeURIComponent(product.product_id)}?limit=12`;
    const response = await fetch(url, { signal: controller.signal });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Similar search failed (${response.status}).`);
    if (id !== requestId) return;
    thinking.remove();
    remember(data.products || []);
    chatContext.focus_id = String(product.product_id);
    if (!showProducts(reply, data.products || [], {}, null, { title: 'that look like it', allowMore: false })) {
      reply.content.append(el('div', 'assistant-copy', 'I couldn’t find anything else that looks like this piece.'));
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== requestId) return;
    thinking.remove();
    reply.content.append(el('div', 'assistant-copy', 'I couldn’t load similar pieces just now. Please try again.'));
  } finally {
    thinking.remove();
    if (id === requestId) { controller = null; setBusy(false); }
  }
}

/* ---------- Matching set ---------- */

/* Arrows that show a row scrolls sideways; each hides at its end of the row. */
function withScrollArrows(row) {
  const wrap = el('div', 'set-scroller');
  const prev = el('button', 'scroll-btn prev');
  const next = el('button', 'scroll-btn next');
  prev.type = next.type = 'button';
  prev.setAttribute('aria-label', 'Show previous pieces');
  next.setAttribute('aria-label', 'Show more pieces');
  prev.append(icon('i-back'));
  next.append(icon('i-next'));
  const page = direction => row.scrollBy({ left: direction * row.clientWidth, behavior: reduceMotion.matches ? 'auto' : 'smooth' });
  prev.addEventListener('click', () => page(-1));
  next.addEventListener('click', () => page(1));
  const update = () => {
    prev.hidden = row.scrollLeft <= 4;
    next.hidden = row.scrollLeft + row.clientWidth >= row.scrollWidth - 4;
  };
  row.addEventListener('scroll', update, { passive: true });
  new ResizeObserver(update).observe(row);
  wrap.append(row, prev, next);
  return wrap;
}

function renderMatchingSetGroups(container, groups) {
  container.replaceChildren();
  groups.forEach(group => {
    const groupEl = el('div', 'matching-set-group');
    groupEl.append(el('h5', 'matching-set-group-label', titleCase(group.category) + ' to match'));
    const row = el('div', 'matching-set-row');
    (group.products || []).forEach((product, index) => row.append(renderProduct(product, { index })));
    groupEl.append(withScrollArrows(row));
    container.append(groupEl);
  });
}

/* Names the requested categories that found nothing, so an empty pick is never silent. */
function noteMissing(container, groups, requested) {
  const found = new Set(groups.map(group => group.category.toLowerCase()));
  const missing = requested.map(category => category.toLowerCase()).filter(category => !found.has(category));
  if (!missing.length) return;
  const names = missing.length > 1 ? `${missing.slice(0, -1).join(', ')} or ${missing.at(-1)}` : missing[0];
  const hint = groups.length ? '' : ' Try another type above.';
  container.prepend(el('p', 'matching-set-empty', `I couldn’t find ${names} to match this piece.${hint}`));
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

function showMatchingSetSection(container, response, fetchFn) {
  const section = el('div', 'matching-set-section');
  if (!response.available_categories?.length && !response.groups?.length) {
    container.append(section);
    return section;
  }
  const selected = new Set((response.available_categories || []).slice(0, 2));
  let latest = 0;  // only the newest chip click may draw, however the responses arrive
  const groups = el('div', 'matching-set-groups');
  renderMatchingSetGroups(groups, response.groups || []);
  noteMissing(groups, response.groups || [], [...selected]);

  const chipRow = el('div', 'matching-set-chips');
  chipRow.setAttribute('role', 'group');
  chipRow.setAttribute('aria-label', 'Choose which pieces to show');

  (response.available_categories || []).forEach(cat => {
    const active = selected.has(cat);
    const chip = el('button', `chip chip-sm${active ? ' active' : ''}`, titleCase(cat));
    chip.type = 'button';
    chip.setAttribute('aria-pressed', String(active));
    chip.addEventListener('click', async () => {
      if (selected.has(cat)) selected.delete(cat); else selected.add(cat);
      chip.setAttribute('aria-pressed', String(selected.has(cat)));
      chip.classList.toggle('active', selected.has(cat));
      const call = ++latest;
      if (selected.size === 0) {
        groups.replaceChildren(el('p', 'matching-set-empty', 'Choose a type above to see matching pieces.'));
        return;
      }
      const cats = [...selected];
      const thinking = buildThinking('Finding matching pieces…');
      groups.replaceChildren(thinking);
      try {
        const updated = await fetchFn(cats);
        if (call !== latest) return;
        thinking.remove();
        renderMatchingSetGroups(groups, updated.groups || []);
        noteMissing(groups, updated.groups || [], cats);
        scrollToBottom();
      } catch {
        if (call !== latest) return;
        thinking.remove();
        groups.append(el('div', 'assistant-copy', 'Could not load matching pieces. Try again.'));
      }
    });
    chipRow.append(chip);
  });

  section.append(el('h4', 'matching-set-title', 'Matching set'));
  if (chipRow.children.length) section.append(el('p', 'matching-set-hint', 'Choose what to see:'), chipRow);
  section.append(groups);
  container.append(section);
  scrollToBottom();
  return section;
}

async function showMatchingSet(product) {
  if (!product.product_id) return;
  if (busy) controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const name = clean(product.name);
  addMessage('user', name ? `Matching set for the ${name}` : 'Matching set for this piece');
  const reply = addMessage('assistant');
  const id = ++requestId;
  controller = new AbortController();
  const thinking = buildThinking('Finding pieces to complete the set…');
  reply.content.append(thinking);
  pinned = true;
  scrollToBottom({ force: true, smooth: true });
  setBusy(true);

  try {
    const url = `${API_URL}/api/search/matching-set/${encodeURIComponent(product.product_id)}`;
    const r1 = await fetch(url, { signal: controller.signal });
    const meta = await r1.json().catch(() => ({}));
    if (!r1.ok) throw new Error(typeof meta.detail === 'string' ? meta.detail : `Could not load matching set (${r1.status}).`);
    if (id !== requestId) return;

    const defaultCats = (meta.available_categories || []).slice(0, 2);
    let initial = meta;
    if (defaultCats.length) {
      const r2 = await fetch(`${url}?categories=${encodeURIComponent(defaultCats.join(','))}&limit=6`, { signal: controller.signal });
      initial = await r2.json().catch(() => meta);
      if (id !== requestId) return;
    }

    thinking.remove();
    chatContext.focus_id = String(product.product_id);
    const fetchFn = cats => fetchJson(`${url}?categories=${encodeURIComponent(cats.join(','))}&limit=6`);
    showMatchingSetSection(reply.content, initial, fetchFn);

    if (!initial.groups?.length && !initial.available_categories?.length) {
      reply.content.append(el('div', 'assistant-copy', 'I couldn’t find complementary pieces for that one.'));
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== requestId) return;
    thinking.remove();
    reply.content.append(el('div', 'assistant-copy', 'I couldn’t load the matching set just now. Please try again.'));
  } finally {
    thinking.remove();
    if (id === requestId) { controller = null; setBusy(false); }
  }
}

async function showMatchingSetFromImage(photo) {
  if (!photo) return;
  if (busy) controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const userRow = addMessage('user');
  const showThumb = buildImageBubble(userRow, 'Find a matching set');
  const reply = addMessage('assistant');
  pinned = true;
  scrollToBottom({ force: true, smooth: true });

  let file;
  try {
    file = await prepareImage(photo);
  } catch (error) {
    showError(reply, userRow, '', error, {
      retryWith: () => pickPhoto('set'),
      title: 'I couldn’t open that photo.',
      retryLabel: 'Choose another photo',
    });
    return;
  }
  showThumb(file);

  const id = ++requestId;
  controller = new AbortController();
  const thinking = buildThinking('Finding pieces that match your photo…');
  reply.content.append(thinking);
  scrollToBottom();
  setBusy(true);

  try {
    const f1 = new FormData();
    f1.append('image', file);
    const r1 = await fetch(`${API_URL}/api/search/matching-set/from-image`, { method: 'POST', body: f1, signal: controller.signal });
    const meta = await r1.json().catch(() => ({}));
    if (!r1.ok) throw new Error(typeof meta.detail === 'string' ? meta.detail : `Could not load matching set (${r1.status}).`);
    if (id !== requestId) return;

    const defaultCats = (meta.available_categories || []).slice(0, 2);
    let initial = meta;
    if (defaultCats.length) {
      const f2 = new FormData();
      f2.append('image', file);
      f2.append('categories', defaultCats.join(','));
      const r2 = await fetch(`${API_URL}/api/search/matching-set/from-image`, { method: 'POST', body: f2, signal: controller.signal });
      initial = await r2.json().catch(() => meta);
      if (id !== requestId) return;
    }

    thinking.remove();
    const fetchFn = cats => {
      const form = new FormData();
      form.append('image', file);
      form.append('categories', cats.join(','));
      return fetchJson(`${API_URL}/api/search/matching-set/from-image`, { method: 'POST', body: form });
    };
    showMatchingSetSection(reply.content, initial, fetchFn);

    if (!initial.groups?.length && !initial.available_categories?.length) {
      reply.content.append(el('div', 'assistant-copy', 'I couldn’t find complementary pieces for this photo.'));
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== requestId) return;
    thinking.remove();
    reply.content.append(el('div', 'assistant-copy', 'I couldn’t load matching pieces just now. Please try again.'));
  } finally {
    thinking.remove();
    if (id === requestId) { controller = null; setBusy(false); }
  }
}

function resetChat() {
  requestId += 1;
  controller?.abort();
  controller = null;
  setBusy(false);
  messagesEl.replaceChildren();
  conversation = [];
  chatContext = emptyContext();
  welcome.hidden = false;
  document.body.classList.remove('has-chat');
  input.value = '';
  autosize();
  updateSend();
  stage.scrollTo({ top: 0 });
  input.focus();
}

/* ---------- Composer ---------- */

function autosize() {
  input.style.height = 'auto';
  input.style.height = `${Math.min(input.scrollHeight, 148)}px`;
}

input.addEventListener('input', () => { autosize(); updateSend(); });
input.addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!busy) form.requestSubmit();
  }
});

form.addEventListener('submit', event => {
  event.preventDefault();
  if (busy) { controller?.abort(); return; }
  const query = input.value;
  if (!query.trim()) return;
  input.value = '';
  autosize();
  updateSend();
  sendMessage(query);
});

document.addEventListener('click', event => {
  const chip = event.target.closest('[data-prompt]');
  if (chip) sendMessage(chip.dataset.prompt, { interrupt: true });
  const photo = event.target.closest('[data-photo]');
  if (photo) pickPhoto(photo.dataset.photo);
  if (event.target.closest('[data-focus-prompt]')) input.focus();
});

// The same file input serves "Find similar" and "Matching set"
let photoMode = 'similar';
function pickPhoto(mode) {
  photoMode = mode;
  imageInput.click();
}
// The composer camera always means "Find similar", even after a cancelled "Matching set" pick
$('.photo-btn').addEventListener('click', () => { photoMode = 'similar'; });

imageInput.addEventListener('change', () => {
  const file = imageInput.files[0];
  imageInput.value = '';  // picking the same photo again still fires change
  const mode = photoMode;
  photoMode = 'similar';
  if (mode === 'set') showMatchingSetFromImage(file);
  else searchByImage(file);
});

$('#new-chat').addEventListener('click', resetChat);

const contact = $('#contact');
if (window.TARA_CONTACT_URL) { contact.href = window.TARA_CONTACT_URL; contact.hidden = false; }

/* ---------- Start ---------- */

setBusy(false);
syncSaved();
autosize();
