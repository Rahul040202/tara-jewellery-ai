// Pieces that look like a chosen one

import { API_URL, remember, state } from './state.js';
import { el, welcome } from './dom.js';
import { clean } from './format.js';
import { addMessage, buildThinking, scrollToBottom, scrollToMessage, setBusy } from './messages.js';
import { showProducts } from './cards.js';

export async function showSimilar(product) {
  if (!product.product_id) return;
  if (state.busy) state.controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const name = clean(product.name);
  const userRow = addMessage('user', name ? `Similar to the ${name}` : 'Similar to this piece');
  const reply = addMessage('assistant');
  const id = ++state.requestId;
  state.controller = new AbortController();
  const thinking = buildThinking('Finding pieces that look like this…');
  reply.content.append(thinking);
  state.pinned = true;
  scrollToMessage(userRow);
  setBusy(true);

  try {
    const url = `${API_URL}/api/search/similar/${encodeURIComponent(product.product_id)}?limit=12`;
    const response = await fetch(url, { signal: state.controller.signal });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Similar search failed (${response.status}).`);
    if (id !== state.requestId) return;
    thinking.remove();
    remember(data.products || []);
    state.chatContext.focus_id = String(product.product_id);
    if (!showProducts(reply, data.products || [], {}, null, { title: 'that look like it', allowMore: false })) {
      reply.content.append(el('div', 'assistant-copy', 'I couldn’t find anything else that looks like this piece.'));
    } else {
      scrollToMessage(userRow);
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== state.requestId) return;
    thinking.remove();
    reply.content.append(el('div', 'assistant-copy', 'I couldn’t load similar pieces just now. Please try again.'));
  } finally {
    thinking.remove();
    if (id === state.requestId) { state.controller = null; setBusy(false); }
  }
}
