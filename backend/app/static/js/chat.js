/* Tara: fine jewellery concierge (front end)
   Backend contract: POST {API_URL}/api/chat with { message, history, context }, where history
   holds the earlier customer messages of this chat and context what the chat shows (see
   state.chatContext); streamed back as server-sent events of type "recommendations", "focus",
   "status", "token", "error" or "done". */

import { API_URL, HISTORY_LIMIT, remember, state } from './state.js';
import { el, iconButton, welcome } from './dom.js';
import { renderRich } from './format.js';
import { addMessage, buildThinking, scrollToBottom, scrollToMessage, setBusy, showError } from './messages.js';
import { showProducts } from './cards.js';
import { fetchJson, showMatchingSetSection } from './matching-set.js';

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
  const sent = state.conversation.lastIndexOf(query);
  if (sent >= 0) state.conversation.splice(sent, 1);
  sendMessage(query, { interrupt: true });
}

function parseEvent(chunk) {
  const data = chunk.split('\n').filter(l => l.startsWith('data:')).map(l => l.slice(5).trimStart()).join('\n');
  if (!data || data === '[DONE]') return null;
  try { return JSON.parse(data); } catch { return null; }
}

export async function sendMessage(value, opts = {}) {
  const query = value.trim();
  if (!query) return;
  if (state.busy) {
    if (!opts.interrupt) return;
    state.controller?.abort();
  }

  const id = ++state.requestId;
  state.controller = new AbortController();
  const history = state.conversation.slice(-HISTORY_LIMIT);
  state.conversation.push(query);
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const userRow = addMessage('user', opts.display || query);
  const reply = addMessage('assistant');
  const thinking = buildThinking();
  const copy = el('div', 'assistant-copy');
  reply.content.append(thinking, copy);

  setBusy(true);
  state.pinned = true;
  scrollToMessage(userRow);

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
        shown += showProducts(reply, products, event.filters || {}, null, { title, query: event.query, allowMore: mode !== 'similar' });
        if (products.length) remember(products, { filters: event.filters || {}, query: event.query ?? null, append: mode === 'more' });
      }
      if (!matchingSetMode) reply.content.classList.add('has-results');
      if (text) thinking.remove();
      else {
        // Wait inside the reply's reserved lines, so the cards don't move when it arrives
        thinking.lastChild.textContent = 'Writing a reply…';
        copy.append(thinking);
      }
      if (shown) scrollToMessage(userRow);
    } else if (event.type === 'focus') {
      state.chatContext.focus_id = event.product_id;
    } else if (event.type === 'token') {
      thinking.remove(); received = true;
      text += event.content ?? '';
      if (!shown) state.anchored = false;  // a text-only reply is followed as it grows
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
      body: JSON.stringify({ message: query, history, context: state.chatContext }),
      signal: state.controller.signal,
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

    if (id !== state.requestId) return;
    if (!text && !shown) {
      copy.textContent = 'I couldn’t find a match for that. Try naming a gemstone, a metal or a budget.';
    } else if (shown && !matchingSetMode) {
      addFollowups(reply);
    }
  } catch (error) {
    if (error.name === 'AbortError') {
      if (id === state.requestId && !received) { copy.textContent = 'Stopped before a reply arrived.'; copy.classList.add('muted'); }
      return;
    }
    if (id !== state.requestId) return;
    showError(reply, userRow, error, { retryWith: () => retryMessage(query) });
  } finally {
    thinking.remove();
    if (id === state.requestId) { state.controller = null; setBusy(false); }
  }
}
