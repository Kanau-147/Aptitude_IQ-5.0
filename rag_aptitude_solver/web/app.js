const state = {
  studentId: 'demo-student',
  bootstrap: null,
  practiceExclude: [],
  currentPracticeQ: null,
  practiceStartedAt: 0,
  practiceHintUsed: 0,
  exam: null,
  examTimerHandle: null,
  activeNoteFile: null,
  llmProviders: [],
  activeProvider: 'groq',
  activeModel: '',
  autoFailover: true,
  lastWork: null,
  pendingPhoto: null,
  chats: [],
  activeChatId: null,
  sessionToken: (function () {
    try { return localStorage.getItem('aiq_session_token') || ''; } catch (_) { return ''; }
  })(),
  activeAccount: null,
};

const el = (id) => document.getElementById(id);

function esc(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML;
}

function extractBraceGroup(str, openIdx) {
  if (str[openIdx] !== '{') return null;
  let depth = 0;
  for (let i = openIdx; i < str.length; i += 1) {
    if (str[i] === '{' && str[i - 1] !== '\\') depth += 1;
    else if (str[i] === '}' && str[i - 1] !== '\\') {
      depth -= 1;
      if (depth === 0) return { content: str.slice(openIdx + 1, i), endIdx: i };
    }
  }
  return null;
}

function replaceLatexTwoArgCmd(str, cmd, replacer) {
  let out = str;
  let safety = 0;
  while (safety++ < 24) {
    const idx = out.indexOf(cmd + '{');
    if (idx === -1) break;
    const g1 = extractBraceGroup(out, idx + cmd.length);
    if (!g1) break;
    let nextPos = g1.endIdx + 1;
    while (out[nextPos] === ' ') nextPos += 1;
    const g2 = extractBraceGroup(out, nextPos);
    if (!g2) break;
    out = out.slice(0, idx) + replacer(g1.content, g2.content) + out.slice(g2.endIdx + 1);
  }
  return out;
}

function replaceLatexOneArgCmd(str, cmd, replacer) {
  let out = str;
  let safety = 0;
  while (safety++ < 24) {
    const idx = out.indexOf(cmd + '{');
    if (idx === -1) break;
    const g1 = extractBraceGroup(out, idx + cmd.length);
    if (!g1) break;
    out = out.slice(0, idx) + replacer(g1.content) + out.slice(g1.endIdx + 1);
  }
  return out;
}

function latexToCleanHtml(rawExpr, displayMode) {
  let s = esc(String(rawExpr || '').trim());
  const tok = [];
  const stash = (html) => {
    const id = `\x00MF${tok.length}\x00`;
    tok.push(html);
    return id;
  };

  s = s.replace(/\\\\/g, ' ');
  s = s.replace(/\\(?:left|right|big|Big|bigg|Bigg)\b/g, '');
  s = s.replace(/\\(?:qquad|quad)/g, ' ');
  s = s.replace(/\\[,;:! ]/g, ' ');
  s = replaceLatexOneArgCmd(s, '\\text', (inner) => inner);
  s = replaceLatexOneArgCmd(s, '\\mathrm', (inner) => inner);
  s = replaceLatexOneArgCmd(s, '\\mathbf', (inner) => `<strong>${inner}</strong>`);
  s = replaceLatexOneArgCmd(s, '\\textbf', (inner) => `<strong>${inner}</strong>`);
  s = replaceLatexOneArgCmd(s, '\\boxed', (inner) => `<strong>${inner}</strong>`);

  const symbolMap = [
    [/\\times\b/g, '×'],
    [/\\cdot\b/g, '·'],
    [/\\div\b/g, '÷'],
    [/\\pm\b/g, '±'],
    [/\\mp\b/g, '∓'],
    [/\\leq?\b/g, '≤'],
    [/\\geq?\b/g, '≥'],
    [/\\neq?\b/g, '≠'],
    [/\\approx\b/g, '≈'],
    [/\\equiv\b/g, '≡'],
    [/\\infty\b/g, '∞'],
    [/\\degree\b/g, '°'],
    [/\\circ\b/g, '°'],
    [/\\pi\b/g, 'π'],
    [/\\theta\b/g, 'θ'],
    [/\\alpha\b/g, 'α'],
    [/\\beta\b/g, 'β'],
    [/\\gamma\b/g, 'γ'],
    [/\\Delta\b/g, 'Δ'],
    [/\\delta\b/g, 'δ'],
    [/\\lambda\b/g, 'λ'],
    [/\\sigma\b/g, 'σ'],
    [/\\sum\b/g, '∑'],
    [/\\prod\b/g, '∏'],
    [/\\int\b/g, '∫'],
    [/\\Rightarrow\b/g, '⇒'],
    [/\\rightarrow\b|\\to\b/g, '→'],
    [/\\leftarrow\b/g, '←'],
    [/\\%/g, '%'],
  ];
  for (const [re, sym] of symbolMap) s = s.replace(re, sym);

  s = replaceLatexOneArgCmd(s, '\\sqrt', (inner) =>
    stash(`<span class="math-sqrt">&radic;<span class="math-radicand">${inner}</span></span>`)
  );
  s = replaceLatexTwoArgCmd(s, '\\frac', (num, den) =>
    stash(`<span class="math-frac"><span class="math-num">${num}</span><span class="math-den">${den}</span></span>`)
  );
  s = replaceLatexTwoArgCmd(s, '\\dfrac', (num, den) =>
    stash(`<span class="math-frac"><span class="math-num">${num}</span><span class="math-den">${den}</span></span>`)
  );

  s = s.replace(/\^\{([^{}]+)\}/g, '<sup>$1</sup>');
  s = s.replace(/\^([A-Za-z0-9\-+])/g, '<sup>$1</sup>');
  s = s.replace(/_\{([^{}]+)\}/g, '<sub>$1</sub>');
  s = s.replace(/_([A-Za-z0-9])/g, '<sub>$1</sub>');
  s = s.replace(/\\([A-Za-z]+)/g, '$1');

  for (let i = tok.length - 1; i >= 0; i -= 1) {
    s = s.split(`\x00MF${i}\x00`).join(tok[i]);
  }
  s = s.replace(/\s{2,}/g, ' ').trim();
  return displayMode
    ? `<div class="math-display-fallback">${s}</div>`
    : `<span class="math-inline-fallback">${s}</span>`;
}

function renderLatexExpr(expr, displayMode = false) {
  const cleaned = String(expr || '').trim();
  if (!cleaned) return '';
  if (window.katex && typeof window.katex.renderToString === 'function') {
    try {
      return window.katex.renderToString(cleaned, {
        displayMode: Boolean(displayMode),
        throwOnError: false,
        strict: 'ignore',
      });
    } catch (_) {
      // fall through to offline renderer
    }
  }
  return latexToCleanHtml(cleaned, displayMode);
}

function normalizeClientLatex(rawText) {
  let s = String(rawText || '');
  // Convert \[...\] and \(...\) into $$...$$ and $...$
  s = s.replace(/\\\[([\s\S]+?)\\\]/g, (_, inner) => `\n$$\n${inner.trim()}\n$$\n`);
  s = s.replace(/\\\(([\s\S]+?)\\\)/g, (_, inner) => `$${inner.replace(/\s*\n\s*/g, ' ').trim()}$`);

  // Protect $$...$$ blocks before fixing wrapped single-line $...$
  const blockHolder = [];
  s = s.replace(/\$\$([\s\S]+?)\$\$/g, (m) => {
    blockHolder.push(m);
    return `\x00BLK${blockHolder.length - 1}\x00`;
  });

  // Collapse soft line breaks inside single $...$ spans containing LaTeX tokens
  s = s.replace(/(?<!\$)\$(?!\$)([^\n$]*(?:\n[^\n$]+)*?)\$(?!\$)/g, (m, inner) => {
    if (!inner.includes('\n')) return m;
    if (/[\\=^_{}]/.test(inner)) {
      return `$${inner.replace(/\s*\n\s*/g, ' ').trim()}$`;
    }
    return m;
  });

  for (let i = 0; i < blockHolder.length; i += 1) {
    s = s.split(`\x00BLK${i}\x00`).join(blockHolder[i]);
  }
  return s;
}

function formatInlineWithMath(rawLine) {
  const normalized = normalizeClientLatex(String(rawLine || ''));
  const tokens = [];
  const pushTok = (html) => {
    const id = `\x00TOK${tokens.length}\x00`;
    tokens.push(html);
    return id;
  };

  // Extract inline code first so math inside code isn't interpreted
  let work = normalized.replace(/`([^`]+)`/g, (_, code) => pushTok(`<code>${esc(code)}</code>`));

  // Extract inline display $$...$$ if any appeared on one line
  work = work.replace(/\$\$([\s\S]+?)\$\$/g, (_, expr) => pushTok(renderLatexExpr(expr, true)));

  // Extract single $...$ math (avoid false match on plain currency like "$50 and $60")
  work = work.replace(/(?<!\\)\$([^\n$]+?)(?<!\\)\$/g, (full, expr) => {
    const t = expr.trim();
    if (!t) return full;
    if (/^\d[\d,.]*\s+[a-z]{2,}/i.test(t) && !/[\\=^_{}+*/<>]/.test(t)) {
      return full;
    }
    return pushTok(renderLatexExpr(t, false));
  });

  let html = esc(work);
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/(?<!\*)\*([^*]+)\*(?!\*)/g, '<em>$1</em>');

  for (let i = tokens.length - 1; i >= 0; i -= 1) {
    html = html.split(`\x00TOK${i}\x00`).join(tokens[i]);
  }
  return html;
}

function formatAnswerSpotlight(rawAnswer) {
  let ans = normalizeClientLatex(String(rawAnswer || '').trim());
  ans = ans.replace(/^\*\*Final Answer\s*:?\*\*\s*/i, '').replace(/^(?:Final\s+)?Answer\s*:\s*/i, '').trim();
  if (ans.startsWith('$$') && ans.endsWith('$$') && ans.length > 4) {
    return renderLatexExpr(ans.slice(2, -2).trim(), false);
  }
  const boxedM = ans.match(/^\\boxed\{([\s\S]+)\}$/);
  if (boxedM) {
    return renderLatexExpr(boxedM[1].trim(), false);
  }
  if (/\\[A-Za-z]+/.test(ans) && !ans.includes('$')) {
    return renderLatexExpr(ans, false);
  }
  return formatInlineWithMath(ans);
}

function formatProseMarkdown(rawText) {
  let text = normalizeClientLatex(String(rawText || '').trim());
  if (!text) return '';

  const blockTokens = [];
  const pushBlock = (html) => {
    const id = `\n\x00PBLK${blockTokens.length}\x00\n`;
    blockTokens.push(html);
    return id;
  };

  // Extract fenced code blocks before line splitting
  text = text.replace(/```([a-zA-Z0-9_-]*)\r?\n([\s\S]*?)```/g, (_, _lang, code) =>
    pushBlock(`<pre class="code-block"><code>${esc(code.trimEnd())}</code></pre>`)
  );

  // Extract multi-line or single-line $$...$$ display math blocks before line splitting
  text = text.replace(/\$\$([\s\S]+?)\$\$/g, (_, expr) =>
    pushBlock(`<div class="math-block">${renderLatexExpr(expr, true)}</div>`)
  );

  const lines = text.split(/\r?\n/);
  const out = [];
  let listTag = null;
  let tableRows = [];

  const closeList = () => {
    if (listTag) {
      out.push(`</${listTag}>`);
      listTag = null;
    }
  };

  const flushTable = () => {
    if (!tableRows.length) return;
    const parsed = tableRows.map((r) =>
      r.replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim())
    );
    const hasSep = parsed.length > 1 && parsed[1].every((c) => /^:?-{2,}:?$/.test(c));
    let html = '<table class="data-table">';
    if (hasSep) {
      html += `<thead><tr>${parsed[0].map((c) => `<th>${formatInlineWithMath(c)}</th>`).join('')}</tr></thead>`;
      html += `<tbody>${parsed
        .slice(2)
        .map((row) => `<tr>${row.map((c) => `<td>${formatInlineWithMath(c)}</td>`).join('')}</tr>`)
        .join('')}</tbody>`;
    } else {
      html += `<tbody>${parsed
        .map((row) => `<tr>${row.map((c) => `<td>${formatInlineWithMath(c)}</td>`).join('')}</tr>`)
        .join('')}</tbody>`;
    }
    html += '</table>';
    out.push(html);
    tableRows = [];
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) {
      closeList();
      flushTable();
      continue;
    }

    const blkMatch = line.match(/^\x00PBLK(\d+)\x00$/);
    if (blkMatch) {
      closeList();
      flushTable();
      out.push(blockTokens[Number(blkMatch[1])] || '');
      continue;
    }

    if (line.startsWith('|') && line.endsWith('|') && line.includes('|')) {
      closeList();
      tableRows.push(line);
      continue;
    }
    flushTable();

    if (/^---+$/.test(line)) {
      closeList();
      out.push('<hr class="md-hr" />');
      continue;
    }

    const bqMatch = line.match(/^>\s*(.+)$/);
    if (bqMatch) {
      closeList();
      out.push(`<blockquote>${formatInlineWithMath(bqMatch[1])}</blockquote>`);
      continue;
    }

    const hMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (hMatch) {
      closeList();
      const lvl = Math.min(4, Math.max(2, hMatch[1].length));
      out.push(`<h${lvl}>${formatInlineWithMath(hMatch[2])}</h${lvl}>`);
      continue;
    }

    const bulletMatch = line.match(/^[-*•]\s+(.+)$/);
    if (bulletMatch) {
      if (listTag !== 'ul') {
        closeList();
        out.push('<ul>');
        listTag = 'ul';
      }
      out.push(`<li>${formatInlineWithMath(bulletMatch[1])}</li>`);
      continue;
    }

    const numMatch = line.match(/^\d+[.)]\s+(.+)$/);
    if (numMatch) {
      if (listTag !== 'ol') {
        closeList();
        out.push('<ol>');
        listTag = 'ol';
      }
      out.push(`<li>${formatInlineWithMath(numMatch[1])}</li>`);
      continue;
    }

    closeList();
    out.push(`<p>${formatInlineWithMath(line)}</p>`);
  }

  closeList();
  flushTable();
  return out.join('');
}

function chatStorageKey() {
  return `aiq_chats_${state.studentId || 'demo-student'}`;
}

function loadChatsForCurrentUser() {
  try {
    const raw = localStorage.getItem(chatStorageKey());
    const parsed = raw ? JSON.parse(raw) : [];
    state.chats = Array.isArray(parsed) ? parsed : [];
  } catch (_) {
    state.chats = [];
  }
  if (state.activeChatId && !state.chats.some((c) => c.id === state.activeChatId)) {
    state.activeChatId = null;
  }
}

function persistChats() {
  try {
    localStorage.setItem(chatStorageKey(), JSON.stringify(state.chats.slice(0, 40)));
  } catch (_) {}
}

function getActiveChat() {
  if (!state.activeChatId) return null;
  return state.chats.find((c) => c.id === state.activeChatId) || null;
}

function ensureActiveChat(firstTitle) {
  let chat = getActiveChat();
  if (!chat) {
    chat = {
      id: `chat-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      title: String(firstTitle || 'New chat').slice(0, 64),
      updatedAt: Date.now(),
      turns: [],
    };
    state.chats.unshift(chat);
    state.activeChatId = chat.id;
    persistChats();
  }
  return chat;
}

function renderSidebarChats() {
  const histBox = el('recentHistoryList');
  if (!histBox) return;
  if (!state.chats.length) {
    const serverHist = (state.bootstrap && state.bootstrap.recent_history) || [];
    if (!serverHist.length) {
      histBox.innerHTML = '<p class="muted-text" style="padding:0.25rem;">Your conversations will appear here.</p>';
      return;
    }
    histBox.innerHTML = serverHist
      .map(
        (h) => `
      <button type="button" class="history-item" data-q="${esc(h.question)}">
        <div class="q">${esc(h.question)}</div>
        <div class="meta">${esc(h.topic)} · ${esc(h.final_answer || 'Solved')}</div>
      </button>`
      )
      .join('');
    histBox.querySelectorAll('.history-item').forEach((row) => {
      row.addEventListener('click', () => {
        switchView('tutor');
        el('solveInput').value = row.dataset.q || '';
        el('solveInput').focus();
      });
    });
    return;
  }

  histBox.innerHTML = state.chats
    .map(
      (c) => `
      <div class="chat-row">
        <button type="button" class="history-item ${c.id === state.activeChatId ? 'active' : ''}" data-chat-id="${esc(c.id)}">
          <div class="q">${esc(c.title)}</div>
          <div class="meta">${esc(c.turns.length)} ${c.turns.length === 1 ? 'message' : 'messages'}</div>
        </button>
        <button type="button" class="chat-del-btn" data-del-chat="${esc(c.id)}" title="Delete chat" aria-label="Delete chat">✕</button>
      </div>`
    )
    .join('');

  histBox.querySelectorAll('[data-chat-id]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.activeChatId = btn.dataset.chatId;
      switchView('tutor');
      renderActiveChatThread();
      renderSidebarChats();
    });
  });

  histBox.querySelectorAll('[data-del-chat]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const cid = btn.dataset.delChat;
      state.chats = state.chats.filter((c) => c.id !== cid);
      if (state.activeChatId === cid) {
        state.activeChatId = null;
      }
      persistChats();
      renderActiveChatThread();
      renderSidebarChats();
    });
  });
}

async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
  if (state.sessionToken) {
    headers['X-Session-Token'] = state.sessionToken;
  }
  let resp;
  try {
    resp = await fetch(path, {
      ...options,
      headers,
    });
  } catch (firstErr) {
    await new Promise((r) => setTimeout(r, 600));
    try {
      resp = await fetch(path, {
        ...options,
        headers,
      });
    } catch (retryErr) {
      throw new Error(
        `Could not reach the AptitudeIQ server (${retryErr?.message || firstErr?.message || 'network error'}). If you recently updated API keys in Secrets, click "Manage app -> Reboot app" and retry.`
      );
    }
  }
  const text = await resp.text();
  let data = null;
  try {
    data = JSON.parse(text);
  } catch (_) {
    throw new Error(`Server returned non-JSON response (${resp.status}). Refresh the page or check deployment proxy.`);
  }
  if (!resp.ok || data.ok === false) {
    throw new Error(data.error || `Request failed (${resp.status})`);
  }
  return data;
}

function scrollWorkspaceToBottom(smooth = true) {
  requestAnimationFrame(() => {
    const ws = document.querySelector('.workspace');
    if (ws) {
      ws.scrollTo({ top: ws.scrollHeight, behavior: smooth ? 'smooth' : 'auto' });
    }
  });
}

function switchView(viewName) {
  document.querySelectorAll('.nav-item, .quick-tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.view === viewName);
  });
  document.querySelectorAll('.view').forEach((sec) => {
    sec.classList.toggle('active', sec.id === `view-${viewName}`);
  });
  document.querySelector('.sidebar')?.classList.remove('open');
  const ws = document.querySelector('.workspace');
  if (ws) ws.scrollTop = 0;
  if (viewName === 'dashboard') {
    loadDashboardView();
  } else if (viewName === 'notes' && !state.activeNoteFile && state.bootstrap?.notes?.length) {
    loadStudyNote(state.bootstrap.notes[0].path);
  }
}

function resetTutorChat() {
  state.activeChatId = null;
  renderActiveChatThread();
  renderSidebarChats();
  const ws = document.querySelector('.workspace');
  if (ws) ws.scrollTop = 0;
  el('solveInput').value = '';
  el('solveInput').focus();
}

function applyBootstrapData(data) {
  if (!data || typeof data !== 'object') return;
  state.bootstrap = data;
  state.activeAccount = data.active_account || null;
  if (state.activeAccount && state.activeAccount.student_id) {
    state.studentId = state.activeAccount.student_id;
  }

  const isSignedIn = Boolean(state.activeAccount);
  const dispName = isSignedIn ? String(state.activeAccount.full_name || state.activeAccount.email) : 'Guest';
  const subEmail = isSignedIn ? state.activeAccount.email : 'Sign in to sync chats';
  const initials = isSignedIn
    ? dispName
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((w) => w[0].toUpperCase())
        .join('') || 'U'
    : 'G';

  if (el('avatarInitials')) el('avatarInitials').textContent = initials;
  if (el('avatarDisplayName')) el('avatarDisplayName').textContent = dispName;
  if (el('avatarSubEmail')) el('avatarSubEmail').textContent = subEmail;

  const firstName = dispName.split(/\s+/)[0] || '';
  if (el('welcomeHeadline')) {
    el('welcomeHeadline').textContent = isSignedIn
      ? `Hi ${firstName}, what are we solving today?`
      : 'How can I help you today?';
  }
  if (el('guestAuthBanner')) {
    el('guestAuthBanner').classList.toggle('hidden', isSignedIn);
  }

  const openAuthBtn = el('openAuthBtn');
  const signOutBtn = el('signOutBtn');
  if (openAuthBtn && signOutBtn) {
    if (isSignedIn) {
      openAuthBtn.textContent = 'Account & settings';
      signOutBtn.classList.remove('hidden');
    } else {
      openAuthBtn.textContent = 'Log in / Sign up';
      signOutBtn.classList.add('hidden');
    }
  }

  loadChatsForCurrentUser();
  renderSidebarChats();
  renderActiveChatThread();

  const pSel = el('practiceTopic');
  if (pSel) {
    const prevTopic = pSel.value;
    pSel.innerHTML = (data.practice_topics || [])
      .map((t) => `<option value="${esc(t)}">${esc(t)}</option>`)
      .join('');
    if (prevTopic && (data.practice_topics || []).includes(prevTopic)) {
      pSel.value = prevTopic;
    }
  }

  renderNotesSidebar(data.notes || []);
  applyLlmState(data.llm_providers || [], data.active_llm_provider, data.active_llm_model, data.auto_llm_failover);
}

async function refreshBootstrap(forceFetch = false) {
  if (!state.bootstrap && window.__AIQ_INITIAL_BOOTSTRAP__) {
    applyBootstrapData(window.__AIQ_INITIAL_BOOTSTRAP__);
    if (!forceFetch && !state.sessionToken) {
      return;
    }
  }
  try {
    const qParam = state.activeAccount ? '' : `?student_id=${encodeURIComponent(state.studentId)}`;
    const data = await api(`/api/bootstrap${qParam}`);
    applyBootstrapData(data);
  } catch (err) {
    console.warn('Bootstrap refresh failed:', err);
  }
}

/* ---------------- MULTI-LLM PROVIDER SWITCHER ---------------- */
function providerLabel(pid) {
  const found = (state.llmProviders || []).find((p) => p.id === pid);
  return found ? found.label : (pid || 'LLM');
}

const MODEL_DISPLAY_NAMES = {
  'openai/gpt-oss-120b': 'GPT-OSS 120B',
  'openai/gpt-oss-20b': 'GPT-OSS 20B',
  'qwen/qwen3-32b': 'Qwen 3 32B',
  'qwen/qwen3-32b:free': 'Qwen 3 32B',
  'llama-3.3-70b-versatile': 'Llama 3.3 70B Versatile',
  'llama-3.1-8b-instant': 'Llama 3.1 8B Instant',
  'gemini-2.5-flash': 'Gemini 2.5 Flash',
  'gemini-2.5-flash-lite': 'Gemini 2.5 Flash Lite',
  'gemini-2.5-pro': 'Gemini 2.5 Pro',
  'meta-llama/llama-3.3-70b-instruct:free': 'Llama 3.3 70B Instruct',
  'google/gemma-3-27b-it:free': 'Gemma 3 27B',
  'deepseek/deepseek-r1-0528:free': 'DeepSeek R1',
  'mistral-small-latest': 'Mistral Small',
  'open-mistral-nemo': 'Open Mistral Nemo',
};

function formatModelDisplayName(rawModel) {
  const key = String(rawModel || '').trim();
  if (!key) return '';
  if (MODEL_DISPLAY_NAMES[key]) return MODEL_DISPLAY_NAMES[key];
  return key.replace(/^[^/]+\//, '').replace(/:free$/i, '').replace(/-latest$/i, '');
}

const DEFAULT_PROVIDERS_LIST = [
  {
    id: 'groq',
    label: 'Groq',
    active_model: 'openai/gpt-oss-120b',
    models: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'qwen/qwen3-32b', 'llama-3.3-70b-versatile', 'llama-3.1-8b-instant'],
  },
  {
    id: 'gemini',
    label: 'Google Gemini',
    active_model: 'gemini-2.5-flash',
    models: ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro'],
  },
  {
    id: 'openrouter',
    label: 'OpenRouter',
    active_model: 'meta-llama/llama-3.3-70b-instruct:free',
    models: ['meta-llama/llama-3.3-70b-instruct:free', 'qwen/qwen3-32b:free', 'google/gemma-3-27b-it:free', 'deepseek/deepseek-r1-0528:free'],
  },
  {
    id: 'mistral',
    label: 'Mistral',
    active_model: 'mistral-small-latest',
    models: ['mistral-small-latest', 'open-mistral-nemo'],
  },
];

function getSelectedProviderAndModel() {
  const raw = String(el('solveModel')?.value || '').trim();
  if (raw.includes('::')) {
    const [prov, ...rest] = raw.split('::');
    return { provider: prov || state.activeProvider || 'groq', model: rest.join('::') || state.activeModel || 'openai/gpt-oss-120b' };
  }
  return {
    provider: state.activeProvider || 'groq',
    model: raw || state.activeModel || 'openai/gpt-oss-120b',
  };
}

function populateSolveModelSelect(providerId = '', preferredModel = '') {
  const mSel = el('solveModel');
  if (!mSel) return;
  const sourceList = (state.llmProviders && state.llmProviders.length) ? state.llmProviders : DEFAULT_PROVIDERS_LIST;
  const activeProv = providerId || state.activeProvider || 'groq';
  const provObj = sourceList.find((p) => p.id === activeProv) || sourceList[0];
  const activeMod = preferredModel || state.activeModel || provObj?.active_model || 'openai/gpt-oss-120b';
  const targetVal = `${activeProv}::${activeMod}`;

  mSel.innerHTML = sourceList
    .map((p, idx) => {
      const grpLabel = `${p.label}${idx === 0 ? ' (Main)' : ''}`;
      const opts = (p.models || [])
        .map((m) => {
          const val = `${p.id}::${m}`;
          return `<option value="${esc(val)}" ${val === targetVal ? 'selected' : ''}>${esc(formatModelDisplayName(m))}</option>`;
        })
        .join('');
      return `<optgroup label="${esc(grpLabel)}">${opts}</optgroup>`;
    })
    .join('');
}

function applyLlmState(providers, activeProvider, activeModel, autoFailover) {
  if (Array.isArray(providers) && providers.length) {
    state.llmProviders = providers;
  }
  const provList = state.llmProviders || [];
  let chosenProv = activeProvider || state.activeProvider || 'groq';
  let chosenModel = activeModel || state.activeModel || '';

  const currentInfo = provList.find((p) => p.id === chosenProv);
  const firstConfigured = provList.find((p) => p.configured);
  if (firstConfigured && currentInfo && currentInfo.configured === false) {
    chosenProv = firstConfigured.id;
    chosenModel = firstConfigured.active_model || (firstConfigured.models && firstConfigured.models[0]) || chosenModel;
  }

  state.activeProvider = chosenProv;
  if (chosenModel) state.activeModel = chosenModel;
  if (typeof autoFailover === 'boolean') state.autoFailover = autoFailover;

  populateSolveModelSelect(state.activeProvider, state.activeModel);
}

/* ---------------- AI TUTOR / SOLVER ---------------- */
function renderVerificationHtml(ver) {
  if (!ver) return '';
  const rows = (ver.checks || [])
    .map(
      (c) => `
      <tr>
        <td><strong>${esc(c.name)}</strong></td>
        <td class="mono">${esc(String(c.status || '').toUpperCase())}</td>
        <td>${formatInlineWithMath(c.detail)}</td>
      </tr>`
    )
    .join('');
  return `
    <div class="card">
      <h3>Explainable Verification · ${esc(ver.badge)} (${esc(ver.score_pct)}/100)</h3>
      <table class="data-table">
        <thead><tr><th>Check</th><th>Status</th><th>Evidence</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p class="meta-line">${esc(ver.disclaimer || '')}</p>
    </div>`;
}

function renderMultiPathHtml(mp) {
  if (!mp) return '';
  const cols = [mp.standard_method, mp.shortcut_method, mp.verification_method]
    .filter(Boolean)
    .map(
      (opt) => `
      <div class="compare-col">
        <h4>${esc(opt.name)}</h4>
        <div class="time">Est. ~${esc(opt.estimated_time_s)}s · ${esc(opt.best_for)}</div>
        <div class="md-prose">${formatProseMarkdown(opt.steps)}</div>
      </div>`
    )
    .join('');
  return `
    <div class="card">
      <h3>Solution Path Comparison (Shortcut saves ~${esc(mp.time_saved_pct)}% time)</h3>
      <div class="compare-grid">${cols}</div>
    </div>`;
}

function buildAssistantTurnHtml(turn, turnIndex) {
  if (turn.pending) {
    return `
      <div class="msg-assistant">
        <div class="ai-avatar">IQ</div>
        <div class="ai-bubble">
          <div class="typing-dots">
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <span style="margin-left:0.25rem;">Thinking with ${esc(providerLabel(turn.pendingProvider || state.activeProvider))}...</span>
          </div>
        </div>
      </div>`;
  }

  if (turn.errorMsg) {
    return `
      <div class="msg-assistant">
        <div class="ai-avatar">IQ</div>
        <div class="ai-bubble">
          <div class="inline-alert error">${esc(turn.errorMsg)}</div>
        </div>
      </div>`;
  }

  if (turn.kind === 'socratic') {
    const h = turn.hints;
    const st = Number(turn.socraticStage || 1);
    return `
      <div class="msg-assistant">
        <div class="ai-avatar">IQ</div>
        <div class="ai-bubble">
          <div class="meta-line" style="margin:0;">${esc(h.subject)} · ${esc(h.topic)} · Hints ${st}/3 · ${esc(providerLabel(turn.provider || state.activeProvider))}</div>
          ${st >= 1 ? `<div class="inline-alert info"><strong>Hint 1 — Core Concept:</strong> ${formatInlineWithMath(h.hint_1_concept)}</div>` : ''}
          ${st >= 2 ? `<div class="inline-alert info"><strong>Hint 2 — Setup:</strong> ${formatInlineWithMath(h.hint_2_setup)}</div>` : ''}
          ${st >= 3 ? `<div class="inline-alert info"><strong>Hint 3 — Check:</strong> ${formatInlineWithMath(h.hint_3_partial)}</div>` : ''}
          <div class="toolbar">
            ${st < 3 ? `<button type="button" class="btn-purple btn-compact soc-next-btn" data-turn="${turnIndex}">Reveal Hint ${st + 1}</button>` : ''}
            <button type="button" class="btn-primary btn-compact soc-full-btn" data-turn="${turnIndex}">Show Full Solution</button>
          </div>
        </div>
      </div>`;
  }

  const res = turn.result;
  if (!res || res.status !== 'ok') {
    const cls = res?.status === 'invalid' ? 'warning' : res?.status === 'error' ? 'error' : 'info';
    return `
      <div class="msg-assistant">
        <div class="ai-avatar">IQ</div>
        <div class="ai-bubble">
          <div class="inline-alert ${cls}">${esc(res?.message || 'Unable to answer that right now.')}</div>
        </div>
      </div>`;
  }

  const provTag = res.provider ? `${providerLabel(res.provider)}${res.fallback_used ? ' (auto-switched)' : ''}` : '';
  const failoverBannerHtml = (res.failover_notice || res.fallback_used)
    ? `<div class="inline-alert warning failover-banner" role="status"><strong>Model Switched:</strong> ${esc(
        res.failover_notice || `Previous LLM reached its limit or was unavailable — automatically switched to ${providerLabel(res.provider)} (${formatModelDisplayName(res.model)}).`
      )}</div>`
    : '';
  const meta = [
    res.detected_subject,
    res.detected_topic,
    provTag,
    formatModelDisplayName(res.model),
    `${(Number(res.total_ms || 0) / 1000).toFixed(2)}s`,
  ]
    .filter(Boolean)
    .join(' · ');

  const calcsHtml =
    res.calculations && res.calculations.length
      ? res.calculations
          .map(([expr, val]) => `<div class="mono" style="margin-bottom:0.2rem;font-size:0.82rem;">${esc(expr)} = ${esc(val)}</div>`)
          .join('')
      : '';

  const sourcesHtml =
    res.sources && res.sources.length
      ? res.sources
          .map(
            (s, i) => `
            <div style="border-top:1px solid var(--border);padding-top:0.5rem;">
              <strong>[${i + 1}] ${esc(s.topic)}</strong> <span class="muted-text">(${esc(s.source)} · similarity ${esc(s.score)})</span>
              <p class="muted-text" style="margin:0.25rem 0 0;">${esc(s.excerpt)}</p>
            </div>`
          )
          .join('')
      : '';

  const hasDetails = Boolean(calcsHtml || sourcesHtml || res.verification);

  return `
    <div class="msg-assistant">
      <div class="ai-avatar">IQ</div>
      <div class="ai-bubble">
        ${failoverBannerHtml}
        ${res.final_answer ? `<div class="answer-spotlight"><div class="label">Answer</div><div class="value">${formatAnswerSpotlight(res.final_answer)}</div></div>` : ''}
        <div class="md-prose">${formatProseMarkdown(res.solution)}</div>
        ${renderMultiPathHtml(res.multipath)}
        ${hasDetails ? `
          <details style="margin-top:0.15rem;">
            <summary class="muted-text" style="cursor:pointer;font-size:0.8rem;font-weight:600;">Verification, math checks &amp; sources (${(res.sources || []).length})</summary>
            <div class="stack" style="margin-top:0.65rem;">
              ${calcsHtml ? `<div><strong style="font-size:0.82rem;">Verified Calculations</strong>${calcsHtml}</div>` : ''}
              ${renderVerificationHtml(res.verification)}
              ${sourcesHtml}
            </div>
          </details>` : ''}
        <div class="ai-bubble-actions">
          <span class="meta-line" style="margin:0;">${esc(meta)}</span>
          <div class="ai-action-links">
            <button type="button" class="btn-mini copy-reply-btn" data-turn="${turnIndex}">Copy</button>
          </div>
        </div>
      </div>
    </div>`;
}

function renderActiveChatThread() {
  const stage = el('tutorStage');
  const welcome = el('tutorWelcome');
  const out = el('solveOutputArea');
  const chat = getActiveChat();

  if (!chat || !chat.turns.length) {
    stage?.classList.add('empty-chat');
    welcome?.classList.remove('hidden');
    out?.classList.add('hidden');
    if (out) out.innerHTML = '';
    return;
  }

  stage?.classList.remove('empty-chat');
  welcome?.classList.add('hidden');
  out?.classList.remove('hidden');

  out.innerHTML = chat.turns
    .map(
      (turn, idx) => `
      <div class="msg-user">${turn.imagePreview ? `<img src="${esc(turn.imagePreview)}" class="msg-user-photo" alt="Attached photo" />` : ''}${esc(turn.userText)}</div>
      ${buildAssistantTurnHtml(turn, idx)}`
    )
    .join('');

  out.querySelectorAll('.copy-reply-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const t = chat.turns[Number(btn.dataset.turn)];
      const txt = t?.result?.solution || '';
      if (txt && navigator.clipboard) {
        navigator.clipboard.writeText(txt);
        btn.textContent = 'Copied';
        setTimeout(() => { btn.textContent = 'Copy'; }, 1400);
      }
    });
  });

  out.querySelectorAll('.soc-next-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const t = chat.turns[Number(btn.dataset.turn)];
      if (t) {
        t.socraticStage = Math.min(3, Number(t.socraticStage || 1) + 1);
        persistChats();
        renderActiveChatThread();
      }
    });
  });

  out.querySelectorAll('.soc-full-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const t = chat.turns[Number(btn.dataset.turn)];
      if (!t) return;
      submitWork({
        question: t.userText,
        mode: 'direct',
        subjectFilter: 'all',
        scope: 'all',
        replaceTurnIdx: Number(btn.dataset.turn),
      });
    });
  });

  scrollWorkspaceToBottom(true);
}

function buildContextualQuestion(rawQuestion, chat) {
  const prevTurns = (chat?.turns || []).filter((t) => !t.pending && t.userText);
  if (!prevTurns.length) return rawQuestion;
  const trimmed = rawQuestion.trim();
  const hasTopicKeywords = /\b(percent|profit|loss|interest|ratio|train|speed|work|pipe|series|probability|permutation|combination|integral|derivative|triangle|circle|matrix|equation|grammar|synonym|antonym|syllogism|blood)\b/i.test(trimmed);
  if (trimmed.length < 70 && !hasTopicKeywords) {
    const prev = prevTurns[prevTurns.length - 1];
    const prevTopic = prev.result?.detected_topic || prev.hints?.topic || '';
    const prefix = prevTopic ? `[Follow-up on ${prevTopic}: "${prev.userText.slice(0, 120)}"] ` : `[Follow-up on: "${prev.userText.slice(0, 120)}"] `;
    return prefix + trimmed;
  }
  return rawQuestion;
}

async function submitWork(work, providerOverride = null, modelOverride = null) {
  const btn = el('solveSubmitBtn');
  btn.disabled = true;
  const picked = getSelectedProviderAndModel();
  const targetProvider = providerOverride || picked.provider;
  const targetModel = modelOverride || picked.model;
  state.lastWork = work;

  const chat = ensureActiveChat(work.question);
  const queryText = work.replaceTurnIdx != null ? work.question : buildContextualQuestion(work.question, chat);

  let turnIdx;
  if (work.replaceTurnIdx != null && chat.turns[work.replaceTurnIdx]) {
    turnIdx = work.replaceTurnIdx;
    chat.turns[turnIdx] = {
      userText: work.question,
      imagePreview: work.imagePreview || null,
      pending: true,
      pendingProvider: targetProvider,
    };
  } else {
    chat.turns.push({
      userText: work.question,
      imagePreview: work.imagePreview || null,
      pending: true,
      pendingProvider: targetProvider,
    });
    turnIdx = chat.turns.length - 1;
  }
  chat.updatedAt = Date.now();
  renderActiveChatThread();
  renderSidebarChats();

  try {
    const data = await api('/api/solve', {
      method: 'POST',
      body: JSON.stringify({
        student_id: state.studentId,
        question: queryText,
        mode: work.mode,
        subject_filter: work.subjectFilter || 'all',
        scope: work.scope || 'all',
        provider: targetProvider,
        model: targetModel,
        image_base64: work.imageBase64 || '',
        image_mime: work.imageMime || '',
      }),
    });
    if (data.llm_providers) {
      const usedProv = data.result?.provider || data.provider || targetProvider;
      const usedModel = data.result?.model || targetModel;
      applyLlmState(data.llm_providers, usedProv, usedModel);
    }
    if (data.mode === 'socratic') {
      chat.turns[turnIdx] = {
        userText: work.question,
        imagePreview: work.imagePreview || null,
        kind: 'socratic',
        hints: data.hints,
        socraticStage: 1,
        provider: data.provider || targetProvider,
      };
    } else {
      chat.turns[turnIdx] = {
        userText: work.question,
        imagePreview: work.imagePreview || null,
        kind: 'solve',
        result: data.result,
      };
    }
    chat.updatedAt = Date.now();
    persistChats();
    renderActiveChatThread();
    renderSidebarChats();
    el('solveStatusText').textContent = '';
  } catch (err) {
    chat.turns[turnIdx] = {
      userText: work.question,
      imagePreview: work.imagePreview || null,
      errorMsg: err.message,
      failedProvider: targetProvider,
    };
    persistChats();
    renderActiveChatThread();
    el('solveStatusText').textContent = '';
  } finally {
    btn.disabled = false;
  }
}

function setPendingPhoto(photo) {
  state.pendingPhoto = photo || null;
  const chip = el('solvePhotoChip');
  const thumb = el('solvePhotoThumb');
  const nameEl = el('solvePhotoName');
  if (!chip) return;
  if (!state.pendingPhoto) {
    chip.classList.add('hidden');
    if (thumb) thumb.removeAttribute('src');
    if (nameEl) nameEl.textContent = 'Photo attached';
  } else {
    if (thumb) thumb.src = state.pendingPhoto.previewUrl;
    if (nameEl) nameEl.textContent = state.pendingPhoto.name || 'Photo attached';
    chip.classList.remove('hidden');
  }
}

el('solvePhotoBtn')?.addEventListener('click', () => el('solvePhotoInput')?.click());
el('solvePhotoClear')?.addEventListener('click', () => setPendingPhoto(null));
el('solvePhotoInput')?.addEventListener('change', (e) => {
  const file = e.target.files?.[0];
  e.target.value = '';
  if (!file) return;
  if (!file.type.startsWith('image/')) {
    el('solveStatusText').textContent = 'Please select a PNG, JPG, or WEBP image.';
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    el('solveStatusText').textContent = 'Photo must be under 5 MB.';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    const raw = typeof reader.result === 'string' ? reader.result : '';
    const idx = raw.indexOf(',');
    if (idx > 0) {
      setPendingPhoto({
        base64: raw.slice(idx + 1),
        mime: file.type,
        previewUrl: raw,
        name: file.name,
      });
      el('solveStatusText').textContent = '';
    }
  };
  reader.readAsDataURL(file);
});

async function submitQuestion() {
  const inp = el('solveInput');
  const q = inp.value.trim();
  const photo = state.pendingPhoto;
  if (!q && !photo) {
    el('solveStatusText').textContent = 'Type a question or attach a photo first.';
    return;
  }
  inp.value = '';
  setPendingPhoto(null);
  await submitWork({
    question: q || 'Solve the attached problem',
    mode: el('solveMode')?.value || 'direct',
    subjectFilter: 'all',
    scope: 'all',
    imageBase64: photo?.base64 || '',
    imageMime: photo?.mime || '',
    imagePreview: photo?.previewUrl || null,
  });
}

el('solveForm').addEventListener('submit', (e) => {
  e.preventDefault();
  submitQuestion();
});

el('solveInput').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    submitQuestion();
  }
});

/* ---------------- ADAPTIVE PRACTICE ---------------- */
async function loadPracticeQuestion() {
  const stage = el('practiceStage');
  stage.innerHTML = '<p class="muted-text">Loading adaptive question...</p>';
  try {
    const data = await api('/api/practice/question', {
      method: 'POST',
      body: JSON.stringify({
        student_id: state.studentId,
        topic: el('practiceTopic').value,
        difficulty: el('practiceDiff').value,
        exclude_ids: state.practiceExclude,
      }),
    });
    state.currentPracticeQ = data.question;
    state.practiceStartedAt = Date.now();
    state.practiceHintUsed = 0;
    renderPracticeCard(data.question);
  } catch (err) {
    stage.innerHTML = `<div class="inline-alert error">${esc(err.message)}</div>`;
  }
}

function renderPracticeCard(q) {
  const stage = el('practiceStage');
  const optsHtml =
    q.question_type === 'mcq' && q.options && q.options.length
      ? `<div class="option-list">${q.options
          .map(
            (opt, i) => `
          <label class="option-item">
            <input type="radio" name="pracOpt" value="${esc(opt)}" id="pracOpt_${i}" />
            <span>${formatInlineWithMath(opt)}</span>
          </label>`
          )
          .join('')}</div>`
      : `<label class="field"><span>Your Final Answer</span><input type="text" id="pracTextAns" placeholder="e.g. 25%, 1680, 12" /></label>`;

  stage.innerHTML = `
    <div class="stack">
      <div class="meta-line">${esc(q.subject)} · ${esc(q.topic)} · ${esc(q.subtopic || 'Core')} · Difficulty: ${esc(q.difficulty)}</div>
      <h3 style="margin:0;font-size:1.08rem;line-height:1.5;">${formatInlineWithMath(q.question)}</h3>
      ${q.hint ? `<div id="pracHintBox" class="hidden inline-alert info"><strong>Hint:</strong> ${formatInlineWithMath(q.hint)}</div>` : ''}
      <form id="practiceSubmitForm" class="stack">
        ${optsHtml}
        <label class="field">
          <span>Working Steps (optional — enables confirmed step diagnosis)</span>
          <textarea id="pracSteps" rows="2" placeholder="e.g. SI = 8000 * 10 * 2 / 100 = 1600"></textarea>
        </label>
        <div class="toolbar">
          <button type="submit" class="btn-green">Check Answer</button>
          ${q.hint ? '<button type="button" id="showPracHintBtn" class="btn-secondary">Show Hint</button>' : ''}
          <button type="button" id="nextPracBtn" class="btn-ghost">Skip / Next Question</button>
        </div>
      </form>
      <div id="practiceFeedbackArea" class="hidden stack"></div>
    </div>
  `;

  if (el('showPracHintBtn')) {
    el('showPracHintBtn').addEventListener('click', () => {
      state.practiceHintUsed = 1;
      el('pracHintBox').classList.remove('hidden');
    });
  }
  el('nextPracBtn').addEventListener('click', loadPracticeQuestion);

  el('practiceSubmitForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    let ans = '';
    if (q.question_type === 'mcq' && q.options && q.options.length) {
      const picked = document.querySelector('input[name="pracOpt"]:checked');
      ans = picked ? picked.value : '';
    } else {
      ans = el('pracTextAns').value.trim();
    }
    if (!ans) {
      el('practiceFeedbackArea').classList.remove('hidden');
      el('practiceFeedbackArea').innerHTML = '<div class="inline-alert warning">Please enter or select an answer first.</div>';
      return;
    }
    const elapsedS = Math.max(1, Math.round((Date.now() - state.practiceStartedAt) / 1000));
    const submitBtn = document.querySelector('#practiceSubmitForm button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    try {
      const res = await api('/api/practice/submit', {
        method: 'POST',
        body: JSON.stringify({
          student_id: state.studentId,
          question_id: q.id,
          topic: q.topic,
          student_answer: ans,
          working_steps: el('pracSteps').value.trim(),
          time_taken_s: elapsedS,
          hints_used: state.practiceHintUsed,
        }),
      });
      state.practiceExclude.push(q.id);
      const a = res.analysis;
      const m = res.mastery;
      const fb = el('practiceFeedbackArea');
      fb.classList.remove('hidden');
      const alertBlock = a.is_correct
        ? `<div class="inline-alert success"><strong>Correct!</strong> Verified answer: <span class="mono">${formatAnswerSpotlight(res.verified_answer)}</span></div>`
        : `<div class="inline-alert error">
             <strong>Incorrect · ${esc(a.mistake_category)}</strong> (${esc(String(a.diagnosis_certainty || 'probable').toUpperCase())})<br/>
             <span>${formatInlineWithMath(a.why_it_went_wrong)}</span><br/>
             <span><strong>Correct method:</strong> ${formatInlineWithMath(a.correct_method)} · <strong>Verified answer:</strong> <span class="mono">${formatAnswerSpotlight(res.verified_answer)}</span></span>
           </div>`;
      fb.innerHTML = `
        ${alertBlock}
        <div class="inline-alert info">
          <strong>${esc(m.topic)} Mastery:</strong> <span class="mono">${Number(m.mastery_score).toFixed(1)}/100</span> (${esc(m.status)}) · Next Difficulty: <strong>${esc(m.recommended_difficulty)}</strong>
        </div>
        ${res.step_by_step ? `<div class="md-prose"><strong>Solution Steps:</strong>${formatProseMarkdown(res.step_by_step)}</div>` : ''}
      `;
      await refreshBootstrap(true);
    } catch (err) {
      el('practiceFeedbackArea').classList.remove('hidden');
      el('practiceFeedbackArea').innerHTML = `<div class="inline-alert error">${esc(err.message)}</div>`;
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });
}

el('loadPracticeBtn').addEventListener('click', loadPracticeQuestion);

/* ---------------- TIMED MOCK EXAM ---------------- */
function stopExamTimer() {
  if (state.examTimerHandle) {
    clearInterval(state.examTimerHandle);
    state.examTimerHandle = null;
  }
}

el('examStartForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const data = await api('/api/exam/start', {
      method: 'POST',
      body: JSON.stringify({
        student_id: state.studentId,
        title: el('examTitle').value.trim(),
        subject_filter: el('examSubject').value,
        question_count: Number(el('examCount').value),
        duration_minutes: Number(el('examDuration').value),
        negative_marking: Number(el('examNeg').value),
      }),
    });
    state.exam = {
      examId: data.exam_id,
      title: data.title,
      questions: data.questions,
      answers: {},
      marked: new Set(),
      idx: 0,
      endsAt: Date.now() + Number(data.duration_minutes) * 60 * 1000,
    };
    el('examSetupCard').classList.add('hidden');
    el('examResultArea').classList.add('hidden');
    el('examActiveArea').classList.remove('hidden');
    renderActiveExam();
    startExamCountdown();
  } catch (err) {
    el('examResultArea').classList.remove('hidden');
    el('examResultArea').innerHTML = `<div class="inline-alert error">${esc(err.message)}</div>`;
  }
});

function startExamCountdown() {
  stopExamTimer();
  const tick = () => {
    if (!state.exam) return;
    const remMs = Math.max(0, state.exam.endsAt - Date.now());
    const totalSec = Math.ceil(remMs / 1000);
    const mm = String(Math.floor(totalSec / 60)).padStart(2, '0');
    const ss = String(totalSec % 60).padStart(2, '0');
    const node = el('examTimerReadout');
    if (node) {
      node.textContent = `${mm}:${ss}`;
      node.classList.toggle('urgent', totalSec <= 60);
    }
    if (remMs <= 0) {
      stopExamTimer();
      submitActiveExam(true);
    }
  };
  tick();
  state.examTimerHandle = setInterval(tick, 1000);
}

function captureCurrentExamInput() {
  if (!state.exam) return;
  const q = state.exam.questions[state.exam.idx];
  if (!q) return;
  if (q.question_type === 'mcq' && q.options && q.options.length) {
    const picked = document.querySelector('input[name="examOpt"]:checked');
    if (picked) state.exam.answers[q.id] = picked.value;
  } else {
    const inp = el('examTextAns');
    if (inp) {
      const v = inp.value.trim();
      if (v) state.exam.answers[q.id] = v;
      else delete state.exam.answers[q.id];
    }
  }
}

function renderActiveExam() {
  const ex = state.exam;
  if (!ex) return;
  const q = ex.questions[ex.idx];
  const saved = ex.answers[q.id] || '';
  const isMarked = ex.marked.has(q.id);

  const inputHtml =
    q.question_type === 'mcq' && q.options && q.options.length
      ? `<div class="option-list">${q.options
          .map(
            (opt, i) => `
          <label class="option-item">
            <input type="radio" name="examOpt" value="${esc(opt)}" id="exOpt_${i}" ${saved === opt ? 'checked' : ''} />
            <span>${formatInlineWithMath(opt)}</span>
          </label>`
          )
          .join('')}</div>`
      : `<label class="field"><span>Your Answer (leave blank to skip without penalty)</span><input type="text" id="examTextAns" value="${esc(saved)}" placeholder="Enter numeric or short answer" /></label>`;

  const palHtml = ex.questions
    .map((item, i) => {
      const cls = [
        'pal-btn',
        i === ex.idx ? 'current' : '',
        ex.marked.has(item.id) ? 'marked' : ex.answers[item.id] ? 'answered' : '',
      ]
        .filter(Boolean)
        .join(' ');
      return `<button type="button" class="${cls}" data-idx="${i}">${i + 1}</button>`;
    })
    .join('');

  el('examActiveArea').innerHTML = `
    <div class="card exam-timer-bar">
      <div>
        <strong>${esc(ex.title)}</strong>
        <div class="meta-line">Question ${ex.idx + 1} of ${ex.questions.length} · ${esc(q.subject)} · ${esc(q.topic)}</div>
      </div>
      <div class="toolbar">
        <span id="examTimerReadout" class="timer-readout">--:--</span>
        <button type="button" id="submitExamBtn" class="btn-orange">Submit Exam</button>
      </div>
    </div>

    <div class="exam-grid">
      <div class="card stack">
        <div class="meta-line">${esc(q.subject)} · ${esc(q.topic)} · Difficulty: ${esc(q.difficulty)}</div>
        <h3 style="margin:0;font-size:1.08rem;line-height:1.55;">${formatInlineWithMath(q.question)}</h3>
        ${inputHtml}
        <div class="toolbar">
          <button type="button" id="examPrevBtn" class="btn-secondary" ${ex.idx === 0 ? 'disabled' : ''}>Previous</button>
          <button type="button" id="examNextBtn" class="btn-primary">${ex.idx + 1 < ex.questions.length ? 'Save & Next' : 'Save Response'}</button>
          <button type="button" id="examMarkBtn" class="btn-purple">${isMarked ? 'Unmark Review' : 'Mark for Review'}</button>
          <button type="button" id="examClearBtn" class="btn-ghost">Clear</button>
        </div>
      </div>

      <div class="card">
        <h3>Question Palette</h3>
        <div class="meta-line">Green = Answered · Purple = Marked · White = Unanswered</div>
        <div class="palette-grid">${palHtml}</div>
      </div>
    </div>
  `;

  el('submitExamBtn').addEventListener('click', () => {
    captureCurrentExamInput();
    submitActiveExam(false);
  });
  el('examPrevBtn').addEventListener('click', () => {
    captureCurrentExamInput();
    if (ex.idx > 0) {
      ex.idx -= 1;
      renderActiveExam();
    }
  });
  el('examNextBtn').addEventListener('click', () => {
    captureCurrentExamInput();
    if (ex.idx + 1 < ex.questions.length) ex.idx += 1;
    renderActiveExam();
  });
  el('examMarkBtn').addEventListener('click', () => {
    captureCurrentExamInput();
    if (ex.marked.has(q.id)) ex.marked.delete(q.id);
    else ex.marked.add(q.id);
    renderActiveExam();
  });
  el('examClearBtn').addEventListener('click', () => {
    delete ex.answers[q.id];
    renderActiveExam();
  });
  document.querySelectorAll('.pal-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      captureCurrentExamInput();
      ex.idx = Number(btn.dataset.idx);
      renderActiveExam();
    });
  });
}

async function submitActiveExam(autoSubmitted) {
  const ex = state.exam;
  if (!ex || ex.submitting) return;
  ex.submitting = true;
  const subBtn = el('submitExamBtn');
  if (subBtn) subBtn.disabled = true;
  stopExamTimer();
  try {
    const res = await api('/api/exam/submit', {
      method: 'POST',
      body: JSON.stringify({
        exam_id: ex.examId,
        answers: ex.answers,
        marked_ids: Array.from(ex.marked),
        auto_submitted: autoSubmitted,
      }),
    });
    state.exam = null;
    el('examActiveArea').classList.add('hidden');
    el('examResultArea').classList.remove('hidden');
    const s = res.summary;
    const subjRows = (s.section_by_subject || [])
      .map(
        (r) => `<tr><td>${esc(r.subject)}</td><td class="num">${esc(r.correct)}/${esc(r.attempted)}</td><td class="num">${Number(r.accuracy_pct || 0).toFixed(1)}%</td></tr>`
      )
      .join('');
    el('examResultArea').innerHTML = `
      <div class="card stack">
        <div class="inline-alert ${s.auto_submitted ? 'warning' : 'success'}">
          <strong>${s.auto_submitted ? 'Time Expired — Auto-Submitted' : 'Mock Exam Completed'}:</strong> ${esc(s.title)}
        </div>
        <div class="kpi-strip">
          <div class="kpi-card"><div class="kpi-label">Score</div><div class="kpi-value">${Number(s.score_pct).toFixed(1)}%</div></div>
          <div class="kpi-card"><div class="kpi-label">Net Marks</div><div class="kpi-value">${esc(s.raw_marks)} / ${esc(s.max_marks)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Correct / Wrong</div><div class="kpi-value">${esc(s.correct_count)} / ${esc(s.incorrect_count)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Skipped</div><div class="kpi-value">${esc(s.skipped_count)}</div></div>
        </div>
        <h3>Subject-Wise Section Breakdown</h3>
        <table class="data-table">
          <thead><tr><th>Subject</th><th class="num">Correct</th><th class="num">Accuracy</th></tr></thead>
          <tbody>${subjRows}</tbody>
        </table>
        <div class="toolbar">
          <button type="button" id="newMockBtn" class="btn-orange">Configure Another Mock Exam</button>
        </div>
      </div>
    `;
    el('newMockBtn').addEventListener('click', () => {
      el('examResultArea').classList.add('hidden');
      el('examSetupCard').classList.remove('hidden');
    });
    await refreshBootstrap(true);
  } catch (err) {
    if (state.exam) state.exam.submitting = false;
    if (subBtn) subBtn.disabled = false;
    el('examResultArea').classList.remove('hidden');
    el('examResultArea').innerHTML = `<div class="inline-alert error">${esc(err.message)}</div>`;
  }
}

/* ---------------- DASHBOARD & LEARNING PATH ---------------- */
async function loadDashboardView() {
  const box = el('dashboardContent');
  box.innerHTML = '<div class="card"><p class="muted-text">Loading readiness and study roadmap...</p></div>';
  try {
    const [boot, pathData] = await Promise.all([
      api(`/api/bootstrap?student_id=${encodeURIComponent(state.studentId)}`),
      api(`/api/path?student_id=${encodeURIComponent(state.studentId)}`),
    ]);
    const r = boot.readiness;
    const compRows = (r.components || [])
      .map(
        (c) => `<tr><td><strong>${esc(c.name)}</strong></td><td class="num">${esc(c.weight_pct)}%</td><td class="num">${Number(c.score).toFixed(1)}</td><td>${esc(c.detail)}</td></tr>`
      )
      .join('');
    const planHtml = (r.weak_area_action_plan || [])
      .map(
        (item) => `
        <div class="card" style="margin:0;padding:0.85rem 1rem;background:var(--bg);">
          <div style="font-size:0.86rem;"><strong>[${esc(item.priority)}] ${esc(item.area)}:</strong> ${esc(item.recommendation)}</div>
          ${item.topic ? `<div style="margin-top:0.45rem;"><button type="button" class="btn-green btn-compact jump-prac-btn" data-topic="${esc(item.topic)}">Practice ${esc(item.topic)}</button></div>` : ''}
        </div>`
      )
      .join('');

    const revRows = (pathData.revision_queue || [])
      .slice(0, 8)
      .map(
        (q) => `<tr><td><strong>${esc(q.topic)}</strong></td><td>${esc(q.revision_status.toUpperCase())}</td><td class="num">${Number(q.retention_pct).toFixed(0)}%</td><td class="num">${Number(q.urgency_score).toFixed(1)}</td><td class="num">${esc(q.interval_days)}d</td></tr>`
      )
      .join('');

    box.innerHTML = `
      <div class="card">
        <div class="exam-timer-bar">
          <div>
            <div class="kpi-label">Exam Readiness Intelligence</div>
            <h2 style="margin:0.15rem 0 0;">${esc(r.readiness_tier)}</h2>
          </div>
          <div class="timer-readout" style="color:var(--purple);">${Number(r.readiness_score).toFixed(1)} / 100</div>
        </div>
        <div class="progress-track"><div class="progress-fill" style="width:${Math.max(0, Math.min(100, Number(r.readiness_score)))}%;"></div></div>
        <p class="meta-line">${esc(r.disclaimer || '')}</p>
      </div>

      <div class="section-split">
        <div class="card">
          <h3>5-Pillar Readiness Breakdown</h3>
          <table class="data-table">
            <thead><tr><th>Pillar</th><th class="num">Weight</th><th class="num">Score</th><th>Evidence</th></tr></thead>
            <tbody>${compRows}</tbody>
          </table>
        </div>
        <div class="card">
          <h3>Recommended Next Actions</h3>
          <div class="stack">${planHtml || '<p class="muted-text">No urgent weak areas flagged.</p>'}</div>
        </div>
      </div>

      <div class="card stack">
        <div class="exam-timer-bar">
          <div>
            <h3>Spaced-Repetition Revision Queue</h3>
            <p class="muted-text" style="margin:0;">Prioritizes topics with decaying memory retention or repeated mistakes.</p>
          </div>
          <button type="button" id="startRevDrillBtn" class="btn-purple">Start 5-Question Revision Drill</button>
        </div>
        ${revRows ? `<table class="data-table"><thead><tr><th>Topic</th><th>Status</th><th class="num">Est. Retention</th><th class="num">Urgency</th><th class="num">Interval</th></tr></thead><tbody>${revRows}</tbody></table>` : ''}
        <div id="revDrillArea" class="hidden stack"></div>
      </div>
    `;

    box.querySelectorAll('.jump-prac-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        el('practiceTopic').value = btn.dataset.topic;
        switchView('practice');
        loadPracticeQuestion();
      });
    });

    el('startRevDrillBtn').addEventListener('click', startRevisionDrill);
  } catch (err) {
    box.innerHTML = `<div class="inline-alert error">${esc(err.message)}</div>`;
  }
}

async function startRevisionDrill() {
  const area = el('revDrillArea');
  area.classList.remove('hidden');
  area.innerHTML = '<p class="muted-text">Building 5-question drill...</p>';
  try {
    const data = await api('/api/revision/start', {
      method: 'POST',
      body: JSON.stringify({ student_id: state.studentId }),
    });
    const qs = data.questions || [];
    const formHtml = qs
      .map((q, idx) => {
        const input =
          q.question_type === 'mcq' && q.options && q.options.length
            ? q.options
                .map(
                  (opt) => `<label class="option-item"><input type="radio" name="rev_${esc(q.id)}" value="${esc(opt)}" /><span>${formatInlineWithMath(opt)}</span></label>`
                )
                .join('')
            : `<input type="text" id="revText_${esc(q.id)}" placeholder="Enter answer" />`;
        return `
          <div class="card stack" style="margin:0;background:var(--bg);">
            <strong>Q${idx + 1}. [${esc(q.topic)} · ${esc(q.difficulty)}] ${formatInlineWithMath(q.question)}</strong>
            <div>${input}</div>
          </div>`;
      })
      .join('');

    area.innerHTML = `
      <form id="revDrillForm" class="stack">
        ${formHtml}
        <div class="toolbar"><button type="submit" class="btn-purple">Submit Revision Drill</button></div>
      </form>
    `;

    el('revDrillForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const drillSubmitBtn = document.querySelector('#revDrillForm button[type="submit"]');
      if (drillSubmitBtn) drillSubmitBtn.disabled = true;
      const responses = qs.map((q) => {
        let ans = '';
        if (q.question_type === 'mcq' && q.options && q.options.length) {
          const picked = document.querySelector(`input[name="rev_${q.id}"]:checked`);
          ans = picked ? picked.value : '';
        } else {
          ans = (el(`revText_${q.id}`)?.value || '').trim();
        }
        return { question_id: q.id, student_answer: ans, time_taken_s: 30 };
      });
      try {
        const res = await api('/api/revision/submit', {
          method: 'POST',
          body: JSON.stringify({ student_id: state.studentId, responses }),
        });
        const out = res.result;
        area.innerHTML = `
          <div class="inline-alert success">
            <strong>Revision Drill Completed:</strong> ${esc(out.correct_count)} / ${esc(out.total_questions)} (${Number(out.score_pct).toFixed(1)}%) — spaced-repetition intervals updated.
          </div>
        `;
        await refreshBootstrap(true);
      } catch (err) {
        if (drillSubmitBtn) drillSubmitBtn.disabled = false;
        const errBanner = document.createElement('div');
        errBanner.className = 'inline-alert error';
        errBanner.textContent = err?.message || 'Could not submit revision drill.';
        area.prepend(errBanner);
      }
    });
  } catch (err) {
    area.innerHTML = `<div class="inline-alert error">${esc(err.message)}</div>`;
  }
}

/* ---------------- STUDY NOTES ---------------- */
function renderNotesSidebar(notes) {
  const list = el('notesList');
  if (!notes.length) {
    list.innerHTML = '<p class="muted-text" style="padding:0.5rem;">No study notes found.</p>';
    return;
  }
  list.innerHTML = notes
    .map(
      (n) => `
    <button type="button" class="note-item-btn ${state.activeNoteFile === n.path ? 'active' : ''}" data-file="${esc(n.path)}">
      ${esc(n.title)}<br/><span class="muted-text" style="font-size:0.74rem;">${esc(n.folder)}</span>
    </button>`
    )
    .join('');

  list.querySelectorAll('.note-item-btn').forEach((btn) => {
    btn.addEventListener('click', () => loadStudyNote(btn.dataset.file));
  });
}

async function loadStudyNote(relPath) {
  state.activeNoteFile = relPath;
  if (state.bootstrap) renderNotesSidebar(state.bootstrap.notes || []);
  const viewer = el('notesContent');
  viewer.innerHTML = '<p class="muted-text">Loading study note...</p>';
  try {
    const data = await api(`/api/notes?file=${encodeURIComponent(relPath)}`);
    viewer.innerHTML = `<div class="md-prose">${formatProseMarkdown(data.content)}</div>`;
  } catch (err) {
    viewer.innerHTML = `<div class="inline-alert error">${esc(err.message)}</div>`;
  }
}

/* ---------------- NAVIGATION & MODAL EVENTS ---------------- */
function setRailExpanded(expanded) {
  const sb = el('appSidebar');
  if (!sb) return;
  sb.classList.toggle('expanded', expanded);
  try {
    localStorage.setItem('aiq_rail_expanded', expanded ? '1' : '0');
  } catch (_) {}
}

try {
  if (localStorage.getItem('aiq_rail_expanded') === '1') {
    el('appSidebar')?.classList.add('expanded');
  }
} catch (_) {}

el('railToggleBtn')?.addEventListener('click', () => {
  const isExp = el('appSidebar')?.classList.contains('expanded');
  setRailExpanded(!isExp);
});

el('historyRailBtn')?.addEventListener('click', () => setRailExpanded(true));
el('profileAvatarBtn')?.addEventListener('click', () => {
  setRailExpanded(true);
  openAuthModal();
});

/* ---------------- EMAIL AUTH & LLM FORMALITIES ---------------- */
function setSessionToken(token) {
  state.sessionToken = token || '';
  try {
    if (token) localStorage.setItem('aiq_session_token', token);
    else localStorage.removeItem('aiq_session_token');
  } catch (_) {}
}

function showAuthFeedback(msg, kind = 'error') {
  const box = el('authFeedback');
  if (!box) return;
  if (!msg) {
    box.classList.add('hidden');
    return;
  }
  box.className = `inline-alert ${kind}`;
  box.textContent = msg;
  box.classList.remove('hidden');
}

function switchAuthTab(tab) {
  document.querySelectorAll('.auth-tab').forEach((b) => {
    b.classList.toggle('active', b.dataset.authTab === tab);
  });
  el('loginForm')?.classList.toggle('hidden', tab !== 'login');
  el('signupForm')?.classList.toggle('hidden', tab !== 'signup');
  el('resetForm')?.classList.toggle('hidden', tab !== 'reset');
  showAuthFeedback('');
}

function openAuthModal(defaultTab = 'login') {
  const acct = state.activeAccount;
  el('authGuestPane')?.classList.toggle('hidden', Boolean(acct));
  el('authAccountPane')?.classList.toggle('hidden', !acct);
  if (acct) {
    el('authModalTitle').textContent = 'Account Settings & Formalities';
    el('acctSummaryBanner').innerHTML = `Signed in as <strong>${esc(acct.full_name)}</strong> (${esc(acct.email)}) · Linked ID: <span class="mono">${esc(acct.student_id)}</span>`;
    el('acctEditName').value = acct.full_name || '';
    el('acctEditGoal').value = acct.target_exam || 'Placement Aptitude';
    el('acctEditHonor').checked = Boolean(acct.accepted_honor_code);
    el('acctEditMarketing').checked = Boolean(acct.marketing_opt_in);
    el('acctTermsStatus').textContent = `Terms & Privacy v${acct.terms_version || '2026-01'} accepted · Last sign-in: ${acct.last_login_at || 'Now'}`;
    el('acctPrefFeedback')?.classList.add('hidden');
  } else {
    el('authModalTitle').textContent = 'Sign In or Create Account';
    switchAuthTab(defaultTab);
  }
  el('authModal')?.classList.remove('hidden');
}

document.querySelectorAll('.auth-tab').forEach((btn) => {
  btn.addEventListener('click', () => switchAuthTab(btn.dataset.authTab));
});
el('openAuthBtn')?.addEventListener('click', () => openAuthModal('login'));
el('bannerLoginBtn')?.addEventListener('click', () => openAuthModal('login'));
el('closeAuthModal')?.addEventListener('click', () => el('authModal')?.classList.add('hidden'));
el('goResetLink')?.addEventListener('click', () => switchAuthTab('reset'));
el('continueGuestBtn')?.addEventListener('click', () => el('authModal')?.classList.add('hidden'));

document.querySelectorAll('.pw-toggle').forEach((btn) => {
  btn.addEventListener('click', () => {
    const inp = el(btn.dataset.target);
    if (!inp) return;
    const isPw = inp.type === 'password';
    inp.type = isPw ? 'text' : 'password';
    btn.textContent = isPw ? 'Hide' : 'Show';
  });
});

el('loginForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  showAuthFeedback('');
  const typedEmail = el('loginEmail').value.trim();
  try {
    const res = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        email: typedEmail,
        password: el('loginPassword').value,
        remember_me: el('loginRemember').checked,
      }),
    });
    setSessionToken(res.session_token);
    state.activeAccount = res.account;
    state.studentId = res.account.student_id;
    state.activeChatId = null;
    state.practiceExclude = [];
    el('loginPassword').value = '';
    el('authModal')?.classList.add('hidden');
    await refreshBootstrap(true);
  } catch (err) {
    const msg = String(err.message || 'Login failed.');
    if (/no account found/i.test(msg)) {
      const box = el('authFeedback');
      if (box) {
        box.className = 'inline-alert warning';
        box.innerHTML = `${esc(msg)} <button type="button" id="jumpToSignupBtn" class="btn-mini" style="margin-left:0.45rem;">Sign up with this email</button>`;
        box.classList.remove('hidden');
        el('jumpToSignupBtn')?.addEventListener('click', () => {
          if (el('signupEmail') && typedEmail) el('signupEmail').value = typedEmail;
          switchAuthTab('signup');
        });
      }
    } else {
      showAuthFeedback(msg, 'error');
    }
  }
});

el('signupForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  showAuthFeedback('');
  try {
    const res = await api('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        full_name: el('signupName').value.trim(),
        email: el('signupEmail').value.trim(),
        password: el('signupPassword').value,
        confirm_password: el('signupConfirm').value,
        target_exam: el('signupGoal').value,
        recovery_pin: el('signupPin').value.trim(),
        accepted_terms: el('agreeTerms').checked,
        accepted_privacy: el('agreePrivacy').checked,
        accepted_honor_code: el('agreeHonor').checked,
        marketing_opt_in: el('optMarketing').checked,
        remember_me: true,
      }),
    });
    setSessionToken(res.session_token);
    state.activeAccount = res.account;
    state.studentId = res.account.student_id;
    state.activeChatId = null;
    state.practiceExclude = [];
    el('signupPassword').value = '';
    el('signupConfirm').value = '';
    el('authModal')?.classList.add('hidden');
    await refreshBootstrap(true);
  } catch (err) {
    showAuthFeedback(err.message, 'error');
  }
});

el('resetForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  showAuthFeedback('');
  try {
    const res = await api('/api/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({
        email: el('resetEmail').value.trim(),
        recovery_pin: el('resetPin').value.trim(),
        new_password: el('resetNewPw').value,
        confirm_password: el('resetConfirmPw').value,
      }),
    });
    el('resetNewPw').value = '';
    el('resetConfirmPw').value = '';
    switchAuthTab('login');
    showAuthFeedback(res.message || 'Password updated. Please sign in.', 'success');
  } catch (err) {
    showAuthFeedback(err.message, 'error');
  }
});

el('acctPrefsForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const fb = el('acctPrefFeedback');
  try {
    const res = await api('/api/auth/preferences', {
      method: 'POST',
      body: JSON.stringify({
        full_name: el('acctEditName').value.trim(),
        target_exam: el('acctEditGoal').value,
        accepted_honor_code: el('acctEditHonor').checked,
        marketing_opt_in: el('acctEditMarketing').checked,
      }),
    });
    state.activeAccount = res.account;
    fb.className = 'inline-alert success';
    fb.textContent = 'Account preferences saved.';
    fb.classList.remove('hidden');
    await refreshBootstrap(true);
  } catch (err) {
    fb.className = 'inline-alert error';
    fb.textContent = err.message;
    fb.classList.remove('hidden');
  }
});

async function handleSignOut() {
  try {
    await api('/api/auth/logout', { method: 'POST', body: JSON.stringify({}) });
  } catch (_) {}
  setSessionToken('');
  state.activeAccount = null;
  state.studentId = 'demo-student';
  state.activeChatId = null;
  state.practiceExclude = [];
  el('authModal')?.classList.add('hidden');
  await refreshBootstrap(true);
}

el('signOutBtn')?.addEventListener('click', handleSignOut);
el('acctSignOutModalBtn')?.addEventListener('click', handleSignOut);

document.querySelectorAll('.nav-item, .quick-tab').forEach((btn) => {
  btn.addEventListener('click', () => switchView(btn.dataset.view));
});
el('brandHomeLink')?.addEventListener('click', (e) => {
  e.preventDefault();
  switchView('tutor');
});
el('newChatBtn')?.addEventListener('click', () => {
  switchView('tutor');
  resetTutorChat();
});
el('mobileMenuBtn')?.addEventListener('click', () => {
  el('appSidebar')?.classList.add('expanded');
  el('appSidebar')?.classList.toggle('open');
});

el('solveModel')?.addEventListener('change', async () => {
  const picked = getSelectedProviderAndModel();
  state.activeProvider = picked.provider;
  state.activeModel = picked.model;
  try {
    const resp = await api('/api/llm/select', {
      method: 'POST',
      body: JSON.stringify({ provider: picked.provider, model: picked.model, auto_failover: true }),
    });
    applyLlmState(resp.providers, resp.selection.provider, resp.selection.model, resp.selection.auto_failover);
  } catch (_) {}
});

refreshBootstrap();
