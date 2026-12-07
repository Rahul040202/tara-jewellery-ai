// Conversation rows, scrolling and the busy state

import { state } from './state.js';
import { el, icon, input, messagesEl, reduceMotion, sendButton, stage } from './dom.js';

/* ---------- Scrolling ---------- */

stage.addEventListener('scroll', () => {
  state.pinned = stage.scrollHeight - stage.scrollTop - stage.clientHeight < 140;
}, { passive: true });

export function scrollToBottom({ force = false, smooth = false } = {}) {
  if (!force && (state.anchored || !state.pinned)) return;
  state.anchored = false;
  stage.scrollTo({ top: stage.scrollHeight, behavior: smooth && !reduceMotion.matches ? 'smooth' : 'auto' });
}

/* Puts the question at the top, so its results are in view and the reply doesn't pull the page down. */
export function scrollToMessage({ row }) {
  state.anchored = true;
  const top = row.getBoundingClientRect().top - stage.getBoundingClientRect().top;
  stage.scrollTo({ top: stage.scrollTop + top - 16, behavior: reduceMotion.matches ? 'auto' : 'smooth' });
}

/* ---------- Conversation ---------- */

export function addMessage(role, text = '') {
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

export function buildThinking(label = 'Looking through the collection…') {
  const node = el('div', 'thinking');
  const dots = el('span', 'thinking-dots');
  dots.append(el('i'), el('i'), el('i'));
  node.append(dots, el('span', '', label));
  return node;
}

export function showError(reply, userRow, error, {
  retryWith,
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

export function setBusy(on) {
  state.busy = on;
  messagesEl.setAttribute('aria-busy', String(on));
  sendButton.dataset.mode = on ? 'stop' : 'send';
  sendButton.setAttribute('aria-label', on ? 'Stop reply' : 'Send message');
  sendButton.replaceChildren(icon(on ? 'i-stop' : 'i-arrow-up'));
  updateSend();
}

export function updateSend() { sendButton.disabled = !state.busy && !input.value.trim(); }
