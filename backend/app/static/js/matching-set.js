// Matching sets for a piece or a photo

import { API_URL, state } from './state.js';
import { el, icon, reduceMotion, welcome } from './dom.js';
import { clean, titleCase } from './format.js';
import { addMessage, buildThinking, scrollToBottom, scrollToMessage, setBusy, showError } from './messages.js';
import { renderProduct } from './cards.js';
import { buildImageBubble, pickPhoto, prepareImage } from './photo.js';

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

export async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

export function showMatchingSetSection(container, response, fetchFn) {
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

export async function showMatchingSet(product) {
  if (!product.product_id) return;
  if (state.busy) state.controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const name = clean(product.name);
  const userRow = addMessage('user', name ? `Matching set for the ${name}` : 'Matching set for this piece');
  const reply = addMessage('assistant');
  const id = ++state.requestId;
  state.controller = new AbortController();
  const thinking = buildThinking('Finding pieces to complete the set…');
  reply.content.append(thinking);
  state.pinned = true;
  scrollToMessage(userRow);
  setBusy(true);

  try {
    const url = `${API_URL}/api/search/matching-set/${encodeURIComponent(product.product_id)}`;
    const r1 = await fetch(url, { signal: state.controller.signal });
    const meta = await r1.json().catch(() => ({}));
    if (!r1.ok) throw new Error(typeof meta.detail === 'string' ? meta.detail : `Could not load matching set (${r1.status}).`);
    if (id !== state.requestId) return;

    const defaultCats = (meta.available_categories || []).slice(0, 2);
    let initial = meta;
    if (defaultCats.length) {
      const r2 = await fetch(`${url}?categories=${encodeURIComponent(defaultCats.join(','))}&limit=6`, { signal: state.controller.signal });
      initial = await r2.json().catch(() => meta);
      if (id !== state.requestId) return;
    }

    thinking.remove();
    state.chatContext.focus_id = String(product.product_id);
    const fetchFn = cats => fetchJson(`${url}?categories=${encodeURIComponent(cats.join(','))}&limit=6`);
    showMatchingSetSection(reply.content, initial, fetchFn);
    if (initial.groups?.length) scrollToMessage(userRow);

    if (!initial.groups?.length && !initial.available_categories?.length) {
      reply.content.append(el('div', 'assistant-copy', 'I couldn’t find complementary pieces for that one.'));
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== state.requestId) return;
    thinking.remove();
    reply.content.append(el('div', 'assistant-copy', 'I couldn’t load the matching set just now. Please try again.'));
  } finally {
    thinking.remove();
    if (id === state.requestId) { state.controller = null; setBusy(false); }
  }
}

export async function showMatchingSetFromImage(photo) {
  if (!photo) return;
  if (state.busy) state.controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const userRow = addMessage('user');
  const showThumb = buildImageBubble(userRow, 'Find a matching set');
  const reply = addMessage('assistant');
  state.pinned = true;
  scrollToMessage(userRow);

  let file;
  try {
    file = await prepareImage(photo);
  } catch (error) {
    showError(reply, userRow, error, {
      retryWith: () => pickPhoto('set'),
      title: 'I couldn’t open that photo.',
      retryLabel: 'Choose another photo',
    });
    return;
  }
  showThumb(file);

  const id = ++state.requestId;
  state.controller = new AbortController();
  const thinking = buildThinking('Finding pieces that match your photo…');
  reply.content.append(thinking);
  scrollToBottom();
  setBusy(true);

  try {
    const f1 = new FormData();
    f1.append('image', file);
    const r1 = await fetch(`${API_URL}/api/search/matching-set/from-image`, { method: 'POST', body: f1, signal: state.controller.signal });
    const meta = await r1.json().catch(() => ({}));
    if (!r1.ok) throw new Error(typeof meta.detail === 'string' ? meta.detail : `Could not load matching set (${r1.status}).`);
    if (id !== state.requestId) return;

    const defaultCats = (meta.available_categories || []).slice(0, 2);
    let initial = meta;
    if (defaultCats.length) {
      const f2 = new FormData();
      f2.append('image', file);
      f2.append('categories', defaultCats.join(','));
      const r2 = await fetch(`${API_URL}/api/search/matching-set/from-image`, { method: 'POST', body: f2, signal: state.controller.signal });
      initial = await r2.json().catch(() => meta);
      if (id !== state.requestId) return;
    }

    thinking.remove();
    const fetchFn = cats => {
      const form = new FormData();
      form.append('image', file);
      form.append('categories', cats.join(','));
      return fetchJson(`${API_URL}/api/search/matching-set/from-image`, { method: 'POST', body: form });
    };
    showMatchingSetSection(reply.content, initial, fetchFn);
    if (initial.groups?.length) scrollToMessage(userRow);

    if (!initial.groups?.length && !initial.available_categories?.length) {
      reply.content.append(el('div', 'assistant-copy', 'I couldn’t find complementary pieces for this photo.'));
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== state.requestId) return;
    thinking.remove();
    reply.content.append(el('div', 'assistant-copy', 'I couldn’t load matching pieces just now. Please try again.'));
  } finally {
    thinking.remove();
    if (id === state.requestId) { state.controller = null; setBusy(false); }
  }
}
