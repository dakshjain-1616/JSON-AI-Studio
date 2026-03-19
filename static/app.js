/**
 * JSON AI Studio — Frontend Logic
 * Connects to FastAPI backend endpoints, manages state, chat history,
 * format auto-detection display, graph rendering, and diff views.
 */

'use strict';

// ─────────────────────────────────────────────
// Constants
// ─────────────────────────────────────────────
const API_BASE = '';   // same origin
const ENDPOINTS = {
  visualize : `${API_BASE}/api/visualize`,
  chat      : `${API_BASE}/api/chat`,
  transform : `${API_BASE}/api/transform`,
  schema    : `${API_BASE}/api/schema`,
  fix       : `${API_BASE}/api/fix`,
  health    : `${API_BASE}/api/health`,
};

// ─────────────────────────────────────────────
// State
// ─────────────────────────────────────────────
const state = {
  chatHistory    : [],   // [{role, content}, …]
  currentTab     : 'visualizer',
  transformedJSON: '',
  schemaJSON     : '',
  fixedJSON      : '',
};

// ─────────────────────────────────────────────
// Utility helpers
// ─────────────────────────────────────────────

/**
 * Show a brief toast notification.
 * @param {string} msg   - Message text.
 * @param {'ok'|'err'|'info'} type - Visual style.
 */
function showToast(msg, type = 'info') {
  const toast   = document.getElementById('toast');
  const iconEl  = document.getElementById('toast-icon');
  const msgEl   = document.getElementById('toast-msg');

  const icons = {
    ok  : '✅',
    err : '❌',
    info: 'ℹ️',
  };
  iconEl.textContent = icons[type] || icons.info;
  msgEl.textContent  = msg;
  toast.classList.remove('hidden');

  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => toast.classList.add('hidden'), 3500);
}

/**
 * Set loading state on a button.
 * @param {string} btnId  - Button element ID.
 * @param {boolean} loading
 * @param {string} [label] - Original label text to restore.
 */
function setLoading(btnId, loading, label = '') {
  const btn = document.getElementById(btnId);
  if (!btn) return;
  if (loading) {
    btn._origHTML = btn.innerHTML;
    btn.innerHTML = `<svg class="spinner w-4 h-4" fill="none" viewBox="0 0 24 24">
      <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
      <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
    </svg><span>Working…</span>`;
    btn.disabled = true;
    btn.classList.add('opacity-70', 'cursor-not-allowed');
  } else {
    if (btn._origHTML) btn.innerHTML = btn._origHTML;
    btn.disabled = false;
    btn.classList.remove('opacity-70', 'cursor-not-allowed');
  }
}

/**
 * POST JSON to an API endpoint and return parsed response.
 * @param {string} url
 * @param {object} body
 * @returns {Promise<object>}
 */
async function apiPost(url, body) {
  const res = await fetch(url, {
    method : 'POST',
    headers: { 'Content-Type': 'application/json' },
    body   : JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

/**
 * Auto-detect format from raw text (client-side hint only).
 * @param {string} raw
 * @returns {'JSON'|'YAML'|'CSV'|'Unknown'}
 */
function detectFormat(raw) {
  const t = raw.trim();
  if (!t) return 'Unknown';
  try { JSON.parse(t); return 'JSON'; } catch (_) {}
  if (t.includes(':') && !t.includes('{')) return 'YAML';
  if (t.includes(',') && t.split('\n')[0].split(',').length > 1) return 'CSV';
  return 'Unknown';
}

/**
 * Render markdown-like text to safe HTML (minimal subset).
 * Handles bold, inline code, code blocks, lists, headings.
 * @param {string} text
 * @returns {string}
 */
function renderMarkdown(text) {
  if (!text) return '';
  let html = text
    // Escape HTML entities first
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

  // Code blocks (``` ... ```)
  html = html.replace(/```[\w]*\n?([\s\S]*?)```/g, (_, code) =>
    `<pre><code>${code.trim()}</code></pre>`);

  // Inline code
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

  // Bold
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');

  // Italic
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');

  // Headings
  html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
  html = html.replace(/^## (.+)$/gm,  '<h2>$1</h2>');
  html = html.replace(/^# (.+)$/gm,   '<h1>$1</h1>');

  // Unordered lists — convert lines then wrap consecutive <li> runs in <ul>
  html = html.replace(/^[*\-] (.+)$/gm, '<li>$1</li>');
  html = html.replace(/(<li>.*?<\/li>\n?)+/g, match => `<ul>${match}</ul>`);

  // Ordered lists — same wrap strategy
  html = html.replace(/^\d+\. (.+)$/gm, '<li>$1</li>');

  // Blockquotes
  html = html.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>');

  // Paragraphs (double newline)
  html = html.replace(/\n\n+/g, '</p><p>');
  html = `<p>${html}</p>`;

  // Single newlines inside paragraphs
  html = html.replace(/\n/g, '<br>');

  return html;
}

// ─────────────────────────────────────────────
// Tab switching
// ─────────────────────────────────────────────

/**
 * Switch the active tab.
 * @param {string} tabName
 */
function switchTab(tabName) {
  state.currentTab = tabName;

  // Update sidebar buttons
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === tabName);
    if (btn.dataset.tab === tabName) {
      btn.classList.add('text-slate-300');
      btn.classList.remove('text-slate-400');
    } else {
      btn.classList.remove('text-slate-300');
      btn.classList.add('text-slate-400');
    }
  });

  // Show/hide panels
  document.querySelectorAll('.tab-panel').forEach(panel => {
    panel.classList.toggle('active', panel.id === `tab-${tabName}`);
  });
}

// ─────────────────────────────────────────────
// Tab 1: Visualizer
// ─────────────────────────────────────────────

/**
 * Run the visualizer: POST to /api/visualize and render the Pyvis HTML in an iframe.
 */
async function runVisualize() {
  const raw = document.getElementById('viz-input').value;
  if (!raw.trim()) { showToast('Please enter some data first.', 'err'); return; }

  const placeholder = document.getElementById('viz-placeholder');
  const loading     = document.getElementById('viz-loading');
  const frame       = document.getElementById('graph-frame');
  const statsCard   = document.getElementById('viz-stats');
  const badge       = document.getElementById('viz-format-badge');

  placeholder.classList.add('hidden');
  loading.classList.remove('hidden');
  frame.classList.add('hidden');

  try {
    const data = await apiPost(ENDPOINTS.visualize, { data: raw });

    // Render graph HTML in iframe via blob URL
    const blob   = new Blob([data.html], { type: 'text/html' });
    const blobURL = URL.createObjectURL(blob);
    frame.src = blobURL;
    frame.onload = () => URL.revokeObjectURL(blobURL);
    frame.classList.remove('hidden');

    // Format badge
    badge.textContent = data.format;
    badge.classList.remove('hidden');

    // Stats
    const s = data.stats;
    document.getElementById('stat-format').textContent = data.format;
    document.getElementById('stat-depth').textContent  = s.max_depth;
    document.getElementById('stat-keys').textContent   = s.total_keys;
    document.getElementById('stat-values').textContent = s.total_values;
    const typesStr = Object.entries(s.types || {})
      .map(([k, v]) => `${k} ×${v}`)
      .join('  ·  ');
    document.getElementById('stat-types').textContent = typesStr || '—';
    statsCard.classList.remove('hidden');

    if (data.truncated) {
      showToast(`Graph capped at ${data.node_count} nodes — dataset is too large for full render.`, 'info');
    } else {
      showToast('Graph rendered successfully.', 'ok');
    }
  } catch (err) {
    loading.classList.add('hidden');
    placeholder.classList.remove('hidden');
    placeholder.innerHTML = `<p class="text-red-400 text-sm px-6 text-center">⚠️ ${err.message}</p>`;
    showToast(err.message, 'err');
    return;
  }

  loading.classList.add('hidden');
}

// ─────────────────────────────────────────────
// Tab 2: AI Chat
// ─────────────────────────────────────────────

/**
 * Append a message bubble to the chat window.
 * @param {'user'|'assistant'} role
 * @param {string} content
 */
function appendChatBubble(role, content) {
  const container = document.getElementById('chat-messages');

  // Remove empty-state placeholder if present
  const placeholder = container.querySelector('.flex.flex-col.items-center');
  if (placeholder) placeholder.remove();

  const wrapper = document.createElement('div');
  wrapper.className = role === 'user'
    ? 'flex justify-end'
    : 'flex justify-start';

  const bubble = document.createElement('div');
  bubble.className = `max-w-[80%] px-4 py-3 text-sm leading-relaxed prose-dark ${
    role === 'user' ? 'bubble-user text-slate-200' : 'bubble-ai text-slate-300'
  }`;

  if (role === 'assistant') {
    bubble.innerHTML = renderMarkdown(content);
  } else {
    bubble.textContent = content;
  }

  wrapper.appendChild(bubble);
  container.appendChild(wrapper);
  container.scrollTop = container.scrollHeight;
}

/**
 * Send a chat message to /api/chat.
 */
async function sendChat() {
  const dataEl = document.getElementById('chat-data');
  const qEl    = document.getElementById('chat-question');
  const raw    = dataEl.value.trim();
  const q      = qEl.value.trim();

  if (!raw) { showToast('Please paste data in the left panel.', 'err'); return; }
  if (!q)   { showToast('Please enter a question.', 'err'); return; }

  // Append user bubble
  appendChatBubble('user', q);
  state.chatHistory.push({ role: 'user', content: q });
  qEl.value = '';

  // Typing indicator
  const container = document.getElementById('chat-messages');
  const typingEl  = document.createElement('div');
  typingEl.id = 'typing-indicator';
  typingEl.className = 'flex justify-start';
  typingEl.innerHTML = `<div class="bubble-ai px-4 py-3 text-sm text-slate-500 italic flex items-center gap-2">
    <svg class="spinner w-3.5 h-3.5 text-brand-400" fill="none" viewBox="0 0 24 24">
      <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
      <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
    </svg>
    Thinking…
  </div>`;
  container.appendChild(typingEl);
  container.scrollTop = container.scrollHeight;

  const sendBtn = document.getElementById('chat-send-btn');
  sendBtn.disabled = true;

  try {
    // Build history excluding the last user message (already added)
    const historyToSend = state.chatHistory.slice(0, -1);
    const data = await apiPost(ENDPOINTS.chat, {
      data    : raw,
      question: q,
      history : historyToSend,
    });

    typingEl.remove();
    appendChatBubble('assistant', data.answer);
    state.chatHistory.push({ role: 'assistant', content: data.answer });
  } catch (err) {
    typingEl.remove();
    appendChatBubble('assistant', `⚠️ Error: ${err.message}`);
    showToast(err.message, 'err');
  } finally {
    sendBtn.disabled = false;
  }
}

/**
 * Clear chat history and reset the chat panel.
 */
function clearChat() {
  state.chatHistory = [];
  const container = document.getElementById('chat-messages');
  container.innerHTML = `
    <div class="flex flex-col items-center justify-center h-full text-slate-600 gap-3">
      <svg class="w-10 h-10 opacity-30" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5"
          d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z"/>
      </svg>
      <span class="text-sm">Paste data on the left, then ask a question</span>
    </div>`;
  showToast('Chat cleared.', 'info');
}

// ─────────────────────────────────────────────
// Tab 3: Transformer
// ─────────────────────────────────────────────

/**
 * Render a unified diff array into styled HTML.
 * @param {string[]} lines
 * @returns {string}
 */
function renderDiff(lines) {
  if (!lines || lines.length === 0) {
    return '<span class="text-slate-500 italic">No changes detected.</span>';
  }
  return lines.map(line => {
    const escaped = line
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
    let cls = 'diff-line';
    if (line.startsWith('+') && !line.startsWith('+++')) cls += ' diff-add';
    else if (line.startsWith('-') && !line.startsWith('---')) cls += ' diff-del';
    else if (line.startsWith('@@')) cls += ' diff-info';
    return `<div class="${cls}">${escaped}</div>`;
  }).join('');
}

/**
 * Run the transformer: POST to /api/transform and show side-by-side + diff.
 */
async function runTransform() {
  const raw         = document.getElementById('transform-input').value;
  const instruction = document.getElementById('transform-instruction').value;

  if (!raw.trim())         { showToast('Please enter input data.', 'err'); return; }
  if (!instruction.trim()) { showToast('Please enter a transformation instruction.', 'err'); return; }

  setLoading('btn-transform', true);

  try {
    const data = await apiPost(ENDPOINTS.transform, { data: raw, instruction });

    document.getElementById('transform-output').value = data.transformed;
    state.transformedJSON = data.transformed;

    const diffEl = document.getElementById('transform-diff');
    diffEl.innerHTML = renderDiff(data.diff_lines);

    if (!data.valid_json) {
      showToast('AI returned non-JSON — showing raw response.', 'info');
    } else {
      showToast('Transformation complete.', 'ok');
    }
  } catch (err) {
    showToast(err.message, 'err');
  } finally {
    setLoading('btn-transform', false);
  }
}

/** Copy transformed JSON to clipboard. */
function copyTransformed() {
  const val = document.getElementById('transform-output').value;
  if (!val) { showToast('Nothing to copy.', 'info'); return; }
  navigator.clipboard.writeText(val).then(() => showToast('Copied!', 'ok'));
}

// ─────────────────────────────────────────────
// Tab 4: Schema Generator
// ─────────────────────────────────────────────

/**
 * Run schema generation: POST to /api/schema.
 */
async function runSchema() {
  const raw     = document.getElementById('schema-input').value;
  const explain = document.getElementById('schema-explain').checked;

  if (!raw.trim()) { showToast('Please enter input data.', 'err'); return; }

  setLoading('btn-schema', true);

  try {
    const data = await apiPost(ENDPOINTS.schema, { data: raw, explain });

    document.getElementById('schema-output').value = data.schema_str;
    state.schemaJSON = data.schema_str;

    const explEl = document.getElementById('schema-explanation');
    if (data.explanation) {
      explEl.innerHTML = renderMarkdown(data.explanation);
      explEl.classList.remove('italic', 'text-slate-400');
      explEl.classList.add('text-slate-300');
    } else {
      explEl.textContent = '(AI explanation disabled)';
      explEl.classList.add('italic', 'text-slate-400');
    }

    showToast('Schema generated.', 'ok');
  } catch (err) {
    showToast(err.message, 'err');
  } finally {
    setLoading('btn-schema', false);
  }
}

/** Copy schema JSON to clipboard. */
function copySchema() {
  const val = document.getElementById('schema-output').value;
  if (!val) { showToast('Nothing to copy.', 'info'); return; }
  navigator.clipboard.writeText(val).then(() => showToast('Copied!', 'ok'));
}

// ─────────────────────────────────────────────
// Tab 5: Fixer
// ─────────────────────────────────────────────

/** Method badge styles. */
const METHOD_STYLES = {
  already_valid: 'bg-green-900/50 text-green-400',
  demjson3     : 'bg-blue-900/50 text-blue-400',
  ai_fallback  : 'bg-purple-900/50 text-purple-400',
};

const METHOD_LABELS = {
  already_valid: '✓ Already Valid',
  demjson3     : '⚙ demjson3',
  ai_fallback  : '✨ AI Fixed',
};

/**
 * Run the JSON fixer: POST to /api/fix.
 */
async function runFix() {
  const raw = document.getElementById('fixer-input').value;
  if (!raw.trim()) { showToast('Please enter some JSON to fix.', 'err'); return; }

  setLoading('btn-fix', true);

  const statusEl = document.getElementById('fixer-status');
  const badgeEl  = document.getElementById('fixer-method-badge');

  try {
    const data = await apiPost(ENDPOINTS.fix, { data: raw });

    document.getElementById('fixer-output').value = data.fixed;
    state.fixedJSON = data.fixed;

    // Method badge
    const method = data.method || 'already_valid';
    badgeEl.textContent  = METHOD_LABELS[method] || method;
    badgeEl.className    = `badge ${METHOD_STYLES[method] || 'bg-slate-700 text-slate-300'}`;
    badgeEl.classList.remove('hidden');

    // Status bar
    statusEl.textContent = data.status;
    statusEl.className   = 'flex-shrink-0 bg-surface-800 border border-white/8 rounded-xl px-4 py-3 text-sm text-green-400';
    statusEl.classList.remove('hidden');

    showToast('JSON fixed successfully.', 'ok');
  } catch (err) {
    statusEl.textContent = `⚠️ ${err.message}`;
    statusEl.className   = 'flex-shrink-0 bg-surface-800 border border-white/8 rounded-xl px-4 py-3 text-sm text-red-400';
    statusEl.classList.remove('hidden');
    showToast(err.message, 'err');
  } finally {
    setLoading('btn-fix', false);
  }
}

/** Copy fixed JSON to clipboard. */
function copyFixed() {
  const val = document.getElementById('fixer-output').value;
  if (!val) { showToast('Nothing to copy.', 'info'); return; }
  navigator.clipboard.writeText(val).then(() => showToast('Copied!', 'ok'));
}

// ─────────────────────────────────────────────
// Health check
// ─────────────────────────────────────────────

/**
 * Ping /api/health and update the sidebar status dot.
 */
async function checkHealth() {
  const dot = document.getElementById('health-dot');
  try {
    const res = await fetch(ENDPOINTS.health);
    if (res.ok) {
      dot.className = 'w-2 h-2 rounded-full bg-green-500';
    } else {
      dot.className = 'w-2 h-2 rounded-full bg-red-500';
    }
  } catch (_) {
    dot.className = 'w-2 h-2 rounded-full bg-red-500';
  }
}

// ─────────────────────────────────────────────
// Live format detection on viz input
// ─────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  checkHealth();

  const vizInput = document.getElementById('viz-input');
  const badge    = document.getElementById('viz-format-badge');

  vizInput.addEventListener('input', () => {
    const fmt = detectFormat(vizInput.value);
    if (fmt !== 'Unknown' && vizInput.value.trim()) {
      badge.textContent = fmt;
      badge.classList.remove('hidden');
    } else {
      badge.classList.add('hidden');
    }
  });

  // Allow Enter to submit chat
  document.getElementById('chat-question').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendChat();
    }
  });
});
