// Entry point: composer, new chat and start-up

import { emptyContext, state } from './state.js';
import { $, form, input, messagesEl, stage, welcome } from './dom.js';
import { syncSaved } from './saved.js';
import { setBusy, updateSend } from './messages.js';
import { sendMessage } from './chat.js';
import { pickPhoto } from './photo.js';

function resetChat() {
  state.requestId += 1;
  state.controller?.abort();
  state.controller = null;
  setBusy(false);
  messagesEl.replaceChildren();
  state.conversation = [];
  state.chatContext = emptyContext();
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
    if (!state.busy) form.requestSubmit();
  }
});

form.addEventListener('submit', event => {
  event.preventDefault();
  if (state.busy) { state.controller?.abort(); return; }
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

$('#new-chat').addEventListener('click', resetChat);

const contact = $('#contact');
if (window.TARA_CONTACT_URL) { contact.href = window.TARA_CONTACT_URL; contact.hidden = false; }

/* ---------- Start ---------- */

setBusy(false);
syncSaved();
autosize();
