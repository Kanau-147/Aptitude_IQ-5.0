import 'dotenv/config';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import express from 'express';
import { GoogleGenAI } from '@google/genai';

const PORT = Number(process.env.PORT || 3000);
const ROOT_DIR = process.cwd();
const KB_DIR = path.resolve(ROOT_DIR, 'rag_aptitude_solver/knowledge_base');
const PRACTICE_BANK_PATH = path.resolve(ROOT_DIR, 'rag_aptitude_solver/data/practice_bank.json');
const RUNTIME_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.resolve(ROOT_DIR, '.runtime_data');
const DB_PATH = path.resolve(RUNTIME_DIR, 'aptitudeiq_web.db');
const DIST_DIR = path.resolve(ROOT_DIR, 'dist');

const TERMS_VERSION = '2026-04-llm-v1';

type LlmProviderId = 'groq' | 'gemini' | 'openrouter' | 'mistral';

const SUPPORTED_LLM_PROVIDERS: readonly LlmProviderId[] = [
  'groq',
  'gemini',
  'openrouter',
  'mistral',
];

interface ProviderMeta {
  id: LlmProviderId;
  label: string;
  envKey: string;
  modelEnv: string;
  defaultModel: string;
  baseUrl?: string;
  models: readonly string[];
}

const PROVIDER_CATALOG: Record<LlmProviderId, ProviderMeta> = {
  groq: {
    id: 'groq',
    label: 'Groq',
    envKey: 'GROQ_API_KEY',
    modelEnv: 'GROQ_MODEL',
    defaultModel: 'openai/gpt-oss-120b',
    baseUrl: 'https://api.groq.com/openai/v1/chat/completions',
    models: [
      'openai/gpt-oss-120b',
      'openai/gpt-oss-20b',
      'qwen/qwen3-32b',
      'llama-3.3-70b-versatile',
      'llama-3.1-8b-instant',
    ],
  },
  gemini: {
    id: 'gemini',
    label: 'Google Gemini',
    envKey: 'GEMINI_API_KEY',
    modelEnv: 'GEMINI_MODEL',
    defaultModel: 'gemini-4-hydrogen',
    models: [
      'gemini-4-hydrogen',
      'gemini-3.5-flash-lite',
      'gemini-2.5-flash',
      'gemini-2.5-flash-lite',
      'gemini-2.5-pro',
    ],
  },
  openrouter: {
    id: 'openrouter',
    label: 'OpenRouter (Free)',
    envKey: 'OPENROUTER_API_KEY',
    modelEnv: 'OPENROUTER_MODEL',
    defaultModel: 'meta-llama/llama-3.3-70b-instruct:free',
    baseUrl: 'https://openrouter.ai/api/v1/chat/completions',
    models: [
      'meta-llama/llama-3.3-70b-instruct:free',
      'qwen/qwen3-32b:free',
      'google/gemma-3-27b-it:free',
      'deepseek/deepseek-r1-0528:free',
    ],
  },
  mistral: {
    id: 'mistral',
    label: 'Mistral',
    envKey: 'MISTRAL_API_KEY',
    modelEnv: 'MISTRAL_MODEL',
    defaultModel: 'mistral-small-latest',
    baseUrl: 'https://api.mistral.ai/v1/chat/completions',
    models: [
      'mistral-small-latest',
      'open-mistral-nemo',
    ],
  },
};

interface KBNoteMeta {
  path: string;
  folder: string;
  subject: string;
  title: string;
  content: string;
}

interface KBChunk {
  source: string;
  subject: string;
  title: string;
  text: string;
  tokens: Set<string>;
}

interface PracticeQuestion {
  id: string;
  subject: string;
  topic: string;
  subtopic?: string;
  difficulty: string;
  question_type: string;
  options?: string[];
  question: string;
  answer: string;
  expected_method?: string;
  hint?: string;
  step_by_step?: string;
  assessment_role?: string;
}

interface PublicAccount {
  id: number;
  student_id: string;
  email: string;
  display_name: string;
  terms_version: string;
  accepted_terms_at: string;
}

// ---------------------------------------------------------------------------
// SQLite Initialization (node:sqlite)
// ---------------------------------------------------------------------------

fs.mkdirSync(RUNTIME_DIR, { recursive: true });
const db = new DatabaseSync(DB_PATH);

db.exec(`
  PRAGMA journal_mode = WAL;
  CREATE TABLE IF NOT EXISTS user_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    recovery_pin_hash TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    accepted_terms_at TEXT NOT NULL,
    created_at TEXT NOT NULL
  );
  CREATE TABLE IF NOT EXISTS auth_sessions (
    token TEXT PRIMARY KEY,
    account_id INTEGER NOT NULL,
    remember_me INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL,
    created_at TEXT NOT NULL
  );
  CREATE TABLE IF NOT EXISTS chats (
    id TEXT PRIMARY KEY,
    owner_key TEXT NOT NULL,
    title TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'direct',
    messages_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
  );
  CREATE TABLE IF NOT EXISTS practice_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_key TEXT NOT NULL,
    question_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    topic TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    selected_answer TEXT NOT NULL,
    correct_answer TEXT NOT NULL,
    is_correct INTEGER NOT NULL,
    time_taken_s REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
  );
  CREATE TABLE IF NOT EXISTS exam_sessions (
    id TEXT PRIMARY KEY,
    owner_key TEXT NOT NULL,
    subject_filter TEXT NOT NULL,
    questions_json TEXT NOT NULL,
    answers_json TEXT,
    score INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL,
    accuracy_pct REAL NOT NULL DEFAULT 0,
    duration_minutes INTEGER NOT NULL,
    submitted_at TEXT,
    created_at TEXT NOT NULL
  );
`);

// ---------------------------------------------------------------------------
// Knowledge Base & Curated Practice Bank Loader
// ---------------------------------------------------------------------------

const FOLDER_TO_SUBJECT: Record<string, string> = {
  aptitude: 'Quantitative Aptitude',
  reasoning: 'Logical Reasoning',
  verbal: 'Verbal Ability',
  class_9_10: 'Class 9-12 Mathematics',
  puc_1: 'Class 9-12 Mathematics',
  puc_2: 'Class 9-12 Mathematics',
  engineering_math: 'Engineering Mathematics',
};

const STOPWORDS = new Set([
  'the', 'is', 'at', 'which', 'on', 'an', 'and', 'or', 'in', 'to', 'of', 'for',
  'from', 'by', 'with', 'as', 'that', 'this', 'find', 'what', 'how', 'calculate',
  'evaluate', 'solve', 'value', 'if', 'then', 'than', 'are', 'was', 'were', 'be',
]);

function stemToken(t: string): string {
  if (t.length > 4 && t.endsWith('ies')) return `${t.slice(0, -3)}y`;
  if (t.length > 4 && t.endsWith('es') && !t.endsWith('ses') && !t.endsWith('xes')) return t.slice(0, -2);
  if (t.length > 3 && t.endsWith('s') && !t.endsWith('ss')) return t.slice(0, -1);
  return t;
}

function tokenize(text: string): Set<string> {
  const words = text.toLowerCase().match(/[a-z0-9]{2,}/g) ?? [];
  const out = new Set<string>();
  for (const w of words) {
    if (!STOPWORDS.has(w)) {
      out.add(stemToken(w));
    }
  }
  return out;
}

function loadKnowledgeBase(): { notes: KBNoteMeta[]; chunks: KBChunk[] } {
  const notes: KBNoteMeta[] = [];
  const chunks: KBChunk[] = [];
  if (!fs.existsSync(KB_DIR)) {
    return { notes, chunks };
  }

  function walk(dir: string) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(full);
      } else if (entry.isFile() && entry.name.endsWith('.md')) {
        const rel = path.relative(KB_DIR, full).split(path.sep).join('/');
        const folder = rel.split('/')[0] || 'general';
        const subject = FOLDER_TO_SUBJECT[folder] || 'Quantitative Aptitude';
        const title = entry.name.replace(/\.md$/i, '').replace(/[_-]+/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
        const content = fs.readFileSync(full, 'utf-8');
        notes.push({ path: rel, folder, subject, title, content });

        const paragraphs = content.split(/\n(?=#{1,3}\s+)/).filter((p) => p.trim().length > 25);
        for (const p of paragraphs) {
          const snippet = p.trim().slice(0, 1200);
          chunks.push({
            source: rel,
            subject,
            title,
            text: snippet,
            tokens: tokenize(`${title} ${subject} ${snippet}`),
          });
        }
      }
    }
  }

  walk(KB_DIR);
  notes.sort((a, b) => a.path.localeCompare(b.path));
  return { notes, chunks };
}

function loadPracticeBank(): PracticeQuestion[] {
  if (!fs.existsSync(PRACTICE_BANK_PATH)) {
    return [];
  }
  try {
    const raw = fs.readFileSync(PRACTICE_BANK_PATH, 'utf-8');
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

const { notes: KB_NOTES, chunks: KB_CHUNKS } = loadKnowledgeBase();
const PRACTICE_BANK = loadPracticeBank();

function retrieveKBContext(query: string, topK = 8): Array<{ source: string; title: string; subject: string; text: string; score: number }> {
  const qTokens = tokenize(query);
  if (qTokens.size === 0 || KB_CHUNKS.length === 0) return [];
  const scored: Array<{ source: string; title: string; subject: string; text: string; score: number }> = [];
  for (const chunk of KB_CHUNKS) {
    let overlap = 0;
    for (const t of qTokens) {
      if (chunk.tokens.has(t)) overlap += 1;
    }
    if (overlap > 0) {
      const score = overlap / Math.max(3, Math.sqrt(Math.min(qTokens.size, 25) * chunk.tokens.size));
      scored.push({
        source: chunk.source,
        title: chunk.title,
        subject: chunk.subject,
        text: chunk.text,
        score,
      });
    }
  }
  scored.sort((a, b) => b.score - a.score);
  const selected: typeof scored = [];
  const perSourceCount = new Map<string, number>();
  for (const item of scored) {
    const cnt = perSourceCount.get(item.source) || 0;
    if (cnt >= 2) continue;
    perSourceCount.set(item.source, cnt + 1);
    selected.push(item);
    if (selected.length >= topK) break;
  }
  return selected.length > 0 ? selected : scored.slice(0, topK);
}

// ---------------------------------------------------------------------------
// Password Hashing & Session Helpers
// ---------------------------------------------------------------------------

function hashSecret(plain: string): string {
  const salt = crypto.randomBytes(16).toString('hex');
  const hash = crypto.scryptSync(plain, salt, 32).toString('hex');
  return `${salt}:${hash}`;
}

function verifySecret(plain: string, stored: string): boolean {
  const parts = stored.split(':');
  if (parts.length !== 2) return false;
  const [salt, expectedHex] = parts;
  const derived = crypto.scryptSync(plain, salt, 32);
  const expected = Buffer.from(expectedHex, 'hex');
  if (derived.length !== expected.length) return false;
  return crypto.timingSafeEqual(derived, expected);
}

function normalizeEmail(raw: string): string {
  return raw.trim().toLowerCase();
}

function isValidEmail(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email);
}

function makeStudentId(email: string): string {
  const digest = crypto.createHash('sha256').update(email).digest('hex').slice(0, 12);
  return `usr-${digest}`;
}

function parseCookies(header: string | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  if (!header) return out;
  for (const part of header.split(';')) {
    const idx = part.indexOf('=');
    if (idx > 0) {
      const key = part.slice(0, idx).trim();
      const val = part.slice(idx + 1).trim();
      out[key] = decodeURIComponent(val);
    }
  }
  return out;
}

function extractSessionToken(req: express.Request): string {
  const hdr = req.header('X-Session-Token');
  if (hdr && hdr.trim()) return hdr.trim();
  const cookies = parseCookies(req.header('Cookie'));
  return (cookies.aiq_session || '').trim();
}

function createSession(accountId: number, rememberMe: boolean): string {
  const nowSec = Math.floor(Date.now() / 1000);
  db.prepare('DELETE FROM auth_sessions WHERE expires_at < ?').run(nowSec);
  const token = crypto.randomBytes(32).toString('hex');
  const ttlSec = rememberMe ? 30 * 24 * 3600 : 24 * 3600;
  const expiresAt = nowSec + ttlSec;
  db.prepare(
    'INSERT INTO auth_sessions (token, account_id, remember_me, expires_at, created_at) VALUES (?, ?, ?, ?, ?)'
  ).run(token, accountId, rememberMe ? 1 : 0, expiresAt, new Date().toISOString());
  return token;
}

function getAccountFromRequest(req: express.Request): PublicAccount | null {
  const token = extractSessionToken(req);
  if (!token) return null;
  const now = Math.floor(Date.now() / 1000);
  const row = db
    .prepare(
      `SELECT u.id, u.student_id, u.email, u.display_name, u.terms_version, u.accepted_terms_at, s.expires_at
       FROM auth_sessions s
       JOIN user_accounts u ON u.id = s.account_id
       WHERE s.token = ?`
    )
    .get(token) as (PublicAccount & { expires_at: number }) | undefined;
  if (!row) return null;
  if (row.expires_at < now) {
    db.prepare('DELETE FROM auth_sessions WHERE token = ?').run(token);
    return null;
  }
  return {
    id: row.id,
    student_id: row.student_id,
    email: row.email,
    display_name: row.display_name,
    terms_version: row.terms_version,
    accepted_terms_at: row.accepted_terms_at,
  };
}

function getOwnerKey(req: express.Request, account: PublicAccount | null): string {
  if (account) return account.student_id;
  const guestHdr = (req.header('X-Guest-Id') || '').trim();
  if (guestHdr && /^[a-zA-Z0-9_-]{4,48}$/.test(guestHdr)) {
    return `guest-${guestHdr}`;
  }
  return 'guest-default';
}

function isHttpsRequest(req: express.Request): boolean {
  return req.secure || req.header('x-forwarded-proto') === 'https';
}

function setSessionCookie(req: express.Request, res: express.Response, token: string, rememberMe: boolean) {
  const maxAge = rememberMe ? 30 * 24 * 3600 : 24 * 3600;
  const secureFlag = isHttpsRequest(req) ? '; Secure' : '';
  res.setHeader(
    'Set-Cookie',
    `aiq_session=${encodeURIComponent(token)}; Path=/; Max-Age=${maxAge}; HttpOnly; SameSite=Lax${secureFlag}`
  );
}

function clearSessionCookie(req: express.Request, res: express.Response) {
  const secureFlag = isHttpsRequest(req) ? '; Secure' : '';
  res.setHeader('Set-Cookie', `aiq_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax${secureFlag}`);
}

// ---------------------------------------------------------------------------
// Safe Numeric / Answer Comparison (No eval)
// ---------------------------------------------------------------------------

function normalizeAnswerString(val: string): string {
  return val
    .trim()
    .toLowerCase()
    .replace(/^(rs\.?|inr|₹|\$)\s*/i, '')
    .replace(/,/g, '')
    .replace(/\s+/g, ' ');
}

function answersMatch(userAns: string, expectedAns: string): boolean {
  const a = normalizeAnswerString(userAns);
  const b = normalizeAnswerString(expectedAns);
  if (!a) return false;
  if (a === b) return true;
  const aNoPct = a.replace(/%$/, '').trim();
  const bNoPct = b.replace(/%$/, '').trim();
  if (aNoPct === bNoPct) return true;
  const na = Number(aNoPct);
  const nb = Number(bNoPct);
  if (Number.isFinite(na) && Number.isFinite(nb) && Math.abs(na - nb) < 1e-4) {
    return true;
  }
  return false;
}

// ---------------------------------------------------------------------------
// Dashboard & Analytics Builder
// ---------------------------------------------------------------------------

function buildDashboard(ownerKey: string) {
  const attempts = db
    .prepare(
      `SELECT question_id, subject, topic, difficulty, selected_answer, correct_answer, is_correct, time_taken_s, created_at
       FROM practice_attempts WHERE owner_key = ? ORDER BY id DESC`
    )
    .all(ownerKey) as Array<{
    question_id: string;
    subject: string;
    topic: string;
    difficulty: string;
    selected_answer: string;
    correct_answer: string;
    is_correct: number;
    time_taken_s: number;
    created_at: string;
  }>;

  const exams = db
    .prepare(
      `SELECT id, subject_filter, score, total, accuracy_pct, duration_minutes, submitted_at
       FROM exam_sessions WHERE owner_key = ? AND submitted_at IS NOT NULL ORDER BY submitted_at DESC LIMIT 20`
    )
    .all(ownerKey) as Array<{
    id: string;
    subject_filter: string;
    score: number;
    total: number;
    accuracy_pct: number;
    duration_minutes: number;
    submitted_at: string;
  }>;

  const totalAttempts = attempts.length;
  const correctAttempts = attempts.filter((a) => a.is_correct === 1).length;
  const accuracyPct = totalAttempts > 0 ? Math.round((correctAttempts / totalAttempts) * 100) : 0;

  const byTopic = new Map<string, { subject: string; topic: string; total: number; correct: number }>();
  for (const a of attempts) {
    const key = `${a.subject}::${a.topic}`;
    const prev = byTopic.get(key) || { subject: a.subject, topic: a.topic, total: 0, correct: 0 };
    prev.total += 1;
    if (a.is_correct === 1) prev.correct += 1;
    byTopic.set(key, prev);
  }

  const topicStats = Array.from(byTopic.values())
    .map((t) => {
      const rawAcc = t.correct / Math.max(1, t.total);
      const confidenceWeight = Math.min(1, t.total / 4);
      const mastery = Math.round(rawAcc * confidenceWeight * 100);
      return {
        subject: t.subject,
        topic: t.topic,
        attempts: t.total,
        correct: t.correct,
        accuracy_pct: Math.round(rawAcc * 100),
        mastery_score: mastery,
      };
    })
    .sort((a, b) => a.mastery_score - b.mastery_score);

  const weakTopics = topicStats.filter((t) => t.mastery_score < 70);
  const avgMastery =
    topicStats.length > 0
      ? Math.round(topicStats.reduce((sum, t) => sum + t.mastery_score, 0) / topicStats.length)
      : 0;
  const readinessScore = totalAttempts > 0 ? Math.min(100, Math.round(accuracyPct * 0.65 + avgMastery * 0.35)) : 0;

  const recentMistakes = attempts.filter((a) => a.is_correct === 0).slice(0, 8);

  return {
    total_attempts: totalAttempts,
    correct_attempts: correctAttempts,
    accuracy_pct: accuracyPct,
    readiness_score: readinessScore,
    topics_practiced: topicStats.length,
    topic_stats: topicStats,
    weak_topics: weakTopics,
    recent_exams: exams,
    recent_mistakes: recentMistakes,
  };
}

// ---------------------------------------------------------------------------
// Multi-LLM Provider Routing & Automatic Failover (Groq First -> Free Fallbacks)
// ---------------------------------------------------------------------------

const providerCooldownUntil = new Map<LlmProviderId, number>();

function isPlaceholderSecret(val: string): boolean {
  const lower = val.trim().toLowerCase();
  return (
    !lower ||
    lower.startsWith('my_') ||
    lower.includes('your_') ||
    lower.includes('your-') ||
    lower.endsWith('_here')
  );
}

function getProviderApiKey(provider: LlmProviderId): string {
  const raw = (process.env[PROVIDER_CATALOG[provider].envKey] || '')
    .replace(/[\r\n]+/g, '')
    .trim()
    .replace(/^(['"])(.*)\1$/, '$2')
    .trim();
  return isPlaceholderSecret(raw) ? '' : raw;
}

function isProviderConfigured(provider: LlmProviderId): boolean {
  return Boolean(getProviderApiKey(provider));
}

function getConfiguredProviders(): LlmProviderId[] {
  return SUPPORTED_LLM_PROVIDERS.filter((p) => isProviderConfigured(p));
}

function normalizeProviderId(raw?: string): LlmProviderId {
  const cleaned = (raw || '').trim().toLowerCase();
  if (cleaned === 'google' || cleaned === 'google gemini' || cleaned === 'google_gemini') return 'gemini';
  if (cleaned === 'open router' || cleaned === 'open_router') return 'openrouter';
  if ((SUPPORTED_LLM_PROVIDERS as readonly string[]).includes(cleaned)) {
    return cleaned as LlmProviderId;
  }
  return 'groq';
}

function inferProviderForModel(modelName: string): LlmProviderId | null {
  const target = modelName.trim();
  if (!target) return null;
  for (const pid of SUPPORTED_LLM_PROVIDERS) {
    if (PROVIDER_CATALOG[pid].models.includes(target)) {
      return pid;
    }
  }
  return null;
}

function getProviderDefaultModel(provider: LlmProviderId): string {
  const meta = PROVIDER_CATALOG[provider];
  const envOverride = (process.env[meta.modelEnv] || '').trim();
  return envOverride || meta.defaultModel;
}

function getProviderModels(provider: LlmProviderId, preferredModel?: string): string[] {
  const meta = PROVIDER_CATALOG[provider];
  const active = getProviderDefaultModel(provider);
  const candidates = [
    preferredModel && meta.models.includes(preferredModel) ? preferredModel : '',
    active,
    ...meta.models,
  ];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const m of candidates) {
    if (m && !seen.has(m)) {
      seen.add(m);
      out.push(m);
    }
  }
  return out;
}

function getPrimaryProviderId(): LlmProviderId {
  const explicit = (process.env.LLM_PROVIDER || '').trim();
  if (explicit) return normalizeProviderId(explicit);
  return 'groq';
}

function buildProviderQueue(opts?: {
  preferredProvider?: string;
  preferredModel?: string;
  onlyConfigured?: boolean;
}): Array<{ provider: LlmProviderId; models: string[] }> {
  const requestedProvRaw = (opts?.preferredProvider || '').trim();
  const requestedModel = (opts?.preferredModel || '').trim();
  const inferredProv = requestedModel ? inferProviderForModel(requestedModel) : null;
  const primary = requestedProvRaw
    ? normalizeProviderId(requestedProvRaw)
    : inferredProv || getPrimaryProviderId();

  const onlyConfigured = opts?.onlyConfigured ?? true;
  const baseOrder = [primary, ...SUPPORTED_LLM_PROVIDERS.filter((p) => p !== primary)];
  const eligible = onlyConfigured ? baseOrder.filter((p) => isProviderConfigured(p)) : baseOrder;

  const now = Date.now();
  const ready: LlmProviderId[] = [];
  const cooled: LlmProviderId[] = [];
  for (const pid of eligible) {
    const until = providerCooldownUntil.get(pid) || 0;
    const isExplicitUserPick = Boolean(requestedProvRaw || inferredProv) && pid === primary;
    if (!isExplicitUserPick && until > now) {
      cooled.push(pid);
    } else {
      ready.push(pid);
    }
  }

  return [...ready, ...cooled].map((pid) => ({
    provider: pid,
    models: getProviderModels(pid, pid === primary ? requestedModel : undefined),
  }));
}

function getGeminiClient(): GoogleGenAI {
  const apiKey = getProviderApiKey('gemini');
  if (!apiKey) {
    throw new Error('GEMINI_API_KEY is not configured on the server.');
  }
  return new GoogleGenAI({
    apiKey,
    httpOptions: {
      headers: {
        'User-Agent': 'aistudio-build',
      },
    },
  });
}

function getErrorStatus(err: unknown): number | undefined {
  return (err as { status?: number; statusCode?: number } | null)?.status
    ?? (err as { statusCode?: number } | null)?.statusCode;
}

function isAuthError(err: unknown): boolean {
  const status = getErrorStatus(err);
  if (status === 401 || status === 403) return true;
  const msg = (err instanceof Error ? err.message : String(err || '')).toLowerCase();
  return msg.includes('invalid api key') || msg.includes('unauthorized') || msg.includes('incorrect api key');
}

function isRateLimitError(err: unknown): boolean {
  const status = getErrorStatus(err);
  if (status === 429) return true;
  const msg = (err instanceof Error ? err.message : String(err || '')).toLowerCase();
  return (
    msg.includes('429') ||
    msg.includes('rate limit') ||
    msg.includes('rate_limit') ||
    msg.includes('quota') ||
    msg.includes('tokens per day') ||
    msg.includes('too many requests') ||
    msg.includes('resource_exhausted')
  );
}

function isRetryableLlmError(err: unknown): boolean {
  const status = getErrorStatus(err);
  if (status === 429 || status === 500 || status === 502 || status === 503 || status === 504) {
    return true;
  }
  const msg = (err instanceof Error ? err.message : String(err || '')).toLowerCase();
  return (
    msg.includes('503') ||
    msg.includes('429') ||
    msg.includes('unavailable') ||
    msg.includes('high demand') ||
    msg.includes('overloaded') ||
    msg.includes('rate limit') ||
    msg.includes('resource_exhausted') ||
    msg.includes('timeout') ||
    msg.includes('econnreset') ||
    msg.includes('fetch failed')
  );
}

function formatLlmError(err: unknown): string {
  const raw = err instanceof Error ? err.message : String(err || 'Failed to generate AI response.');
  let extracted = raw;
  try {
    const parsed = JSON.parse(raw) as { error?: { message?: string; code?: number; status?: string } };
    if (parsed?.error?.message) {
      extracted = parsed.error.message;
    }
  } catch {
    // Keep raw message if not JSON
  }
  const lower = extracted.toLowerCase();
  if (lower.includes('high demand') || lower.includes('unavailable') || raw.includes('503')) {
    return 'All configured AI services are temporarily busy due to high demand. Please retry in a few seconds.';
  }
  if (lower.includes('rate limit') || lower.includes('quota') || lower.includes('resource_exhausted') || raw.includes('429')) {
    return 'The configured AI providers hit their rate limit. Please wait a moment and try again.';
  }
  if (lower.includes('api key') || lower.includes('unauthorized') || raw.includes('401') || raw.includes('403')) {
    return 'Server AI credentials are missing or invalid. Check the environment configuration.';
  }
  if (
    lower.includes('fetch failed') ||
    lower.includes('econnrefused') ||
    lower.includes('enotfound') ||
    lower.includes('etimedout') ||
    lower.includes('timeout') ||
    lower.includes('aborted')
  ) {
    return 'Could not reach the AI provider over the network (request timed out or connection reset). Please retry.';
  }
  return extracted.slice(0, 260);
}

function cleanModelAnswer(text: string): string {
  return text.replace(/<think>[\s\S]*?<\/think>\s*/gi, '').trim();
}

async function sleepMs(ms: number): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, ms));
}

async function callOpenAICompatibleChat(opts: {
  provider: Exclude<LlmProviderId, 'gemini'>;
  model: string;
  systemInstruction: string;
  history: Array<{ role: string; text: string }>;
  userPrompt: string;
  imageBase64?: string;
  imageMime?: string;
}): Promise<string> {
  const meta = PROVIDER_CATALOG[opts.provider];
  const apiKey = getProviderApiKey(opts.provider);
  if (!apiKey || !meta.baseUrl) {
    throw Object.assign(new Error(`${meta.label} API key (${meta.envKey}) is not configured.`), { status: 401 });
  }

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${apiKey}`,
    'User-Agent': 'AptitudeIQ/2.0',
  };
  if (opts.provider === 'openrouter') {
    headers['HTTP-Referer'] = (process.env.APP_URL || '').trim() || 'https://aptitudeiq.app';
    headers['X-Title'] = 'AptitudeIQ';
  }

  const msgs: Array<{ role: 'system' | 'user' | 'assistant'; content: unknown }> = [
    { role: 'system', content: opts.systemInstruction },
  ];
  for (const h of opts.history) {
    msgs.push({
      role: h.role === 'assistant' ? 'assistant' : 'user',
      content: String(h.text || '').slice(0, 1400),
    });
  }

  if (opts.imageBase64) {
    msgs.push({
      role: 'user',
      content: [
        { type: 'text', text: opts.userPrompt },
        { type: 'image_url', image_url: { url: `data:${opts.imageMime || 'image/jpeg'};base64,${opts.imageBase64}` } },
      ],
    });
  } else {
    msgs.push({ role: 'user', content: opts.userPrompt });
  }

  const resp = await fetch(meta.baseUrl, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      model: opts.model,
      messages: msgs,
      temperature: 0.15,
      max_tokens: 4096,
    }),
    signal: AbortSignal.timeout(45_000),
  });

  if (!resp.ok) {
    const errText = await resp.text().catch(() => resp.statusText);
    let msg = errText;
    try {
      const parsed = JSON.parse(errText) as { error?: { message?: string } };
      if (parsed?.error?.message) msg = parsed.error.message;
    } catch {
      // keep text
    }
    throw Object.assign(new Error(`${meta.label} (${resp.status}): ${msg}`), { status: resp.status });
  }

  const data = (await resp.json()) as {
    choices?: Array<{ message?: { content?: string | Array<{ text?: string }> } }>;
  };
  const rawContent = data?.choices?.[0]?.message?.content;
  const text = Array.isArray(rawContent)
    ? rawContent.map((p) => (typeof p?.text === 'string' ? p.text : '')).join('')
    : String(rawContent || '');
  return cleanModelAnswer(text);
}

async function transcribeImageWithGemini(imageBase64: string, imageMime: string): Promise<string> {
  if (!isProviderConfigured('gemini') || !imageBase64) return '';
  const ai = getGeminiClient();
  const visionModels = ['gemini-3.5-flash-lite', 'gemini-4-hydrogen', 'gemini-2.5-flash'];
  for (const model of visionModels) {
    try {
      const interaction = await ai.interactions.create({
        model,
        input: [
          { type: 'image' as const, mime_type: imageMime || 'image/jpeg', data: imageBase64 },
          {
            type: 'text' as const,
            text: 'Transcribe the math or aptitude problem, numbers, diagram labels, and answer choices from this image verbatim without solving it.',
          },
        ],
        store: false,
      });
      const text = (interaction.output_text ?? '').trim();
      if (text) return text;
    } catch {
      // Try next vision model or fall back to multimodal Gemini directly
    }
  }
  return '';
}

function buildBootstrapProviders() {
  return SUPPORTED_LLM_PROVIDERS.map((pid) => {
    const meta = PROVIDER_CATALOG[pid];
    return {
      id: pid,
      label: meta.label,
      configured: isProviderConfigured(pid),
      active_model: getProviderDefaultModel(pid),
      models: getProviderModels(pid),
    };
  });
}

// ---------------------------------------------------------------------------
// Express App & API Routes
// ---------------------------------------------------------------------------

const app = express();
app.set('trust proxy', 1);
app.use(express.json({ limit: '8mb' }));

app.get('/api/health', (_req, res) => {
  const primary = getPrimaryProviderId();
  const configured = getConfiguredProviders();
  res.json({
    ok: true,
    gemini_ready: isProviderConfigured('gemini'),
    groq_ready: isProviderConfigured('groq'),
    any_llm_ready: configured.length > 0,
    configured_providers: configured,
    active_provider: primary,
    active_model: getProviderDefaultModel(primary),
    kb_notes_count: KB_NOTES.length,
    practice_questions_count: PRACTICE_BANK.length,
  });
});

app.get('/api/bootstrap', (req, res) => {
  const account = getAccountFromRequest(req);
  const ownerKey = getOwnerKey(req, account);
  const chatRows = db
    .prepare('SELECT id, title, mode, messages_json, updated_at FROM chats WHERE owner_key = ? ORDER BY updated_at DESC LIMIT 40')
    .all(ownerKey) as Array<{
    id: string;
    title: string;
    mode: string;
    messages_json: string;
    updated_at: string;
  }>;

  const chats = chatRows.map((row) => {
    let messages = [];
    try {
      messages = JSON.parse(row.messages_json);
    } catch {
      messages = [];
    }
    return {
      id: row.id,
      title: row.title,
      mode: row.mode,
      messages,
      updated_at: row.updated_at,
    };
  });

  const subjects = Array.from(new Set(PRACTICE_BANK.map((q) => q.subject))).sort();
  const topics = Array.from(new Set(PRACTICE_BANK.map((q) => q.topic))).sort();
  const subjectTopicsMap = new Map<string, Set<string>>();
  for (const q of PRACTICE_BANK) {
    if (!subjectTopicsMap.has(q.subject)) subjectTopicsMap.set(q.subject, new Set());
    subjectTopicsMap.get(q.subject)!.add(q.topic);
  }
  const subject_topics: Record<string, string[]> = {};
  for (const [subj, set] of subjectTopicsMap.entries()) {
    subject_topics[subj] = Array.from(set).sort();
  }

  const primaryProvider = getPrimaryProviderId();
  const providers = buildBootstrapProviders();

  res.json({
    ok: true,
    user: account,
    terms_version: TERMS_VERSION,
    gemini_ready: isProviderConfigured('gemini'),
    any_llm_ready: getConfiguredProviders().length > 0,
    providers,
    active_provider: primaryProvider,
    active_model: getProviderDefaultModel(primaryProvider),
    chats,
    subjects,
    topics,
    subject_topics,
    notes: KB_NOTES.map((n) => ({ path: n.path, folder: n.folder, subject: n.subject, title: n.title })),
    models: providers.flatMap((p) => p.models),
    dashboard: buildDashboard(ownerKey),
  });
});

// ---- Auth Endpoints ----

app.post('/api/auth/signup', (req, res) => {
  const email = normalizeEmail(String(req.body?.email || ''));
  const displayName = String(req.body?.display_name || '').trim();
  const password = String(req.body?.password || '');
  const recoveryPin = String(req.body?.recovery_pin || '').trim();
  const acceptTerms = Boolean(req.body?.accept_terms);
  const rememberMe = Boolean(req.body?.remember_me);

  if (!isValidEmail(email)) {
    res.status(400).json({ ok: false, error: 'Please enter a valid email address.' });
    return;
  }
  if (!displayName || displayName.length < 2) {
    res.status(400).json({ ok: false, error: 'Please enter your name (at least 2 characters).' });
    return;
  }
  if (password.length < 8) {
    res.status(400).json({ ok: false, error: 'Password must be at least 8 characters long.' });
    return;
  }
  if (!/^\d{4,6}$/.test(recoveryPin)) {
    res.status(400).json({ ok: false, error: 'Recovery PIN must be 4 to 6 digits (used to reset a forgotten password).' });
    return;
  }
  if (!acceptTerms) {
    res.status(400).json({ ok: false, error: 'Please accept the Terms, Privacy Notice, and Academic Honor Code to continue.' });
    return;
  }

  const existing = db.prepare('SELECT id FROM user_accounts WHERE email = ?').get(email);
  if (existing) {
    res.status(409).json({ ok: false, error: `An account for ${email} already exists. Switch to Log in instead.` });
    return;
  }

  const nowIso = new Date().toISOString();
  const studentId = makeStudentId(email);
  const result = db
    .prepare(
      `INSERT INTO user_accounts (student_id, email, display_name, password_hash, recovery_pin_hash, terms_version, accepted_terms_at, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?)`
    )
    .run(studentId, email, displayName, hashSecret(password), hashSecret(recoveryPin), TERMS_VERSION, nowIso, nowIso);

  const accountId = Number(result.lastInsertRowid);
  const token = createSession(accountId, rememberMe);
  setSessionCookie(req, res, token, rememberMe);

  res.status(201).json({
    ok: true,
    token,
    user: {
      id: accountId,
      student_id: studentId,
      email,
      display_name: displayName,
      terms_version: TERMS_VERSION,
      accepted_terms_at: nowIso,
    },
  });
});

app.post('/api/auth/login', (req, res) => {
  const email = normalizeEmail(String(req.body?.email || ''));
  const password = String(req.body?.password || '');
  const rememberMe = Boolean(req.body?.remember_me);

  if (!isValidEmail(email)) {
    res.status(400).json({ ok: false, error: 'Please enter a valid email address.' });
    return;
  }
  if (!password) {
    res.status(400).json({ ok: false, error: 'Please enter your password.' });
    return;
  }

  const row = db
    .prepare(
      'SELECT id, student_id, email, display_name, password_hash, terms_version, accepted_terms_at FROM user_accounts WHERE email = ?'
    )
    .get(email) as (PublicAccount & { password_hash: string }) | undefined;

  if (!row) {
    res.status(404).json({
      ok: false,
      code: 'ACCOUNT_NOT_FOUND',
      error: `No account found for ${email} yet. Click "Sign up with this email" to create your account first.`,
    });
    return;
  }

  if (!verifySecret(password, row.password_hash)) {
    res.status(401).json({
      ok: false,
      code: 'WRONG_PASSWORD',
      error: 'Incorrect password for this account. Try again or use "Forgot password?".',
    });
    return;
  }

  const token = createSession(row.id, rememberMe);
  setSessionCookie(req, res, token, rememberMe);

  res.json({
    ok: true,
    token,
    user: {
      id: row.id,
      student_id: row.student_id,
      email: row.email,
      display_name: row.display_name,
      terms_version: row.terms_version,
      accepted_terms_at: row.accepted_terms_at,
    },
  });
});

app.post('/api/auth/reset-password', (req, res) => {
  const email = normalizeEmail(String(req.body?.email || ''));
  const recoveryPin = String(req.body?.recovery_pin || '').trim();
  const newPassword = String(req.body?.new_password || '');

  if (!isValidEmail(email)) {
    res.status(400).json({ ok: false, error: 'Please enter a valid email address.' });
    return;
  }
  if (newPassword.length < 8) {
    res.status(400).json({ ok: false, error: 'New password must be at least 8 characters long.' });
    return;
  }

  const row = db
    .prepare('SELECT id, recovery_pin_hash FROM user_accounts WHERE email = ?')
    .get(email) as { id: number; recovery_pin_hash: string } | undefined;

  if (!row) {
    res.status(404).json({ ok: false, error: `No account found for ${email}. Create an account via Sign up first.` });
    return;
  }

  if (!verifySecret(recoveryPin, row.recovery_pin_hash)) {
    res.status(401).json({ ok: false, error: 'Recovery PIN does not match our records for this email.' });
    return;
  }

  db.prepare('UPDATE user_accounts SET password_hash = ? WHERE id = ?').run(hashSecret(newPassword), row.id);
  res.json({ ok: true, message: 'Password updated. You can now log in with your new password.' });
});

app.post('/api/auth/logout', (req, res) => {
  const token = extractSessionToken(req);
  if (token) {
    db.prepare('DELETE FROM auth_sessions WHERE token = ?').run(token);
  }
  clearSessionCookie(req, res);
  res.json({ ok: true });
});

// ---- Chats Sync Endpoints ----

app.post('/api/chats/save', (req, res) => {
  const account = getAccountFromRequest(req);
  const ownerKey = getOwnerKey(req, account);
  const id = String(req.body?.id || '').trim();
  const title = String(req.body?.title || 'New chat').trim().slice(0, 120);
  const mode = String(req.body?.mode || 'direct').trim();
  const messages = Array.isArray(req.body?.messages) ? req.body.messages.slice(-60) : [];

  if (!id) {
    res.status(400).json({ ok: false, error: 'Chat id is required.' });
    return;
  }

  const nowIso = new Date().toISOString();
  db.prepare(
    `INSERT INTO chats (id, owner_key, title, mode, messages_json, updated_at)
     VALUES (?, ?, ?, ?, ?, ?)
     ON CONFLICT(id) DO UPDATE SET
       title = excluded.title,
       mode = excluded.mode,
       messages_json = excluded.messages_json,
       updated_at = excluded.updated_at
     WHERE chats.owner_key = excluded.owner_key`
  ).run(id, ownerKey, title || 'New chat', mode, JSON.stringify(messages), nowIso);

  res.json({ ok: true, id, updated_at: nowIso });
});

app.delete('/api/chats/:id', (req, res) => {
  const account = getAccountFromRequest(req);
  const ownerKey = getOwnerKey(req, account);
  const id = String(req.params.id || '').trim();
  db.prepare('DELETE FROM chats WHERE id = ? AND owner_key = ?').run(id, ownerKey);
  res.json({ ok: true });
});

// ---- AI Tutor Solve Endpoint (Groq-First Multi-LLM Failover + KB RAG) ----

app.post('/api/solve', async (req, res) => {
  const question = String(req.body?.question || '').trim();
  const mode = String(req.body?.mode || 'direct').trim();
  const requestedProvider = String(req.body?.provider || '').trim();
  const requestedModel = String(req.body?.model || '').trim();
  const history = Array.isArray(req.body?.history) ? req.body.history.slice(-10) : [];
  const imageBase64 = typeof req.body?.image_base64 === 'string' ? req.body.image_base64.trim() : '';
  const imageMime = typeof req.body?.image_mime === 'string' ? req.body.image_mime.trim() : 'image/jpeg';

  if (!question && !imageBase64) {
    res.status(400).json({ ok: false, error: 'Enter a question or attach an image to solve.' });
    return;
  }
  if (question.length > 4000) {
    res.status(400).json({ ok: false, error: 'Question is too long (max 4,000 characters).' });
    return;
  }

  const queue = buildProviderQueue({
    preferredProvider: requestedProvider,
    preferredModel: requestedModel,
    onlyConfigured: true,
  });

  if (queue.length === 0) {
    res.status(503).json({
      ok: false,
      error: 'No AI provider API keys are configured on the server (GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY, or MISTRAL_API_KEY).',
    });
    return;
  }

  let extractedPhotoText = '';
  if (imageBase64 && queue[0]?.provider !== 'gemini' && isProviderConfigured('gemini')) {
    extractedPhotoText = await transcribeImageWithGemini(imageBase64, imageMime);
  }

  const effectiveQuery = [question, extractedPhotoText].filter(Boolean).join('\n').trim();
  const topK = effectiveQuery.split(/\s+/).length >= 25 ? 10 : 8;
  const kbHits = retrieveKBContext(effectiveQuery || 'aptitude mathematics', topK);
  const kbContextBlock =
    kbHits.length > 0
      ? kbHits.map((h, i) => `[Source ${i + 1}: ${h.source} | ${h.subject} — ${h.title}]\n${h.text}`).join('\n\n')
      : 'No exact local study-note match found; rely on standard mathematical derivations.';

  let modeInstruction =
    'Give a clear, friendly, step-by-step derivation in plain Markdown (bold headers, short numbered steps, and a final highlighted answer line).';
  if (mode === 'socratic') {
    modeInstruction =
      'Use Socratic coaching mode: do NOT reveal the final numeric answer upfront unless the student explicitly asks to verify their result. Give Hint 1 (concept to recall), Hint 2 (first setup equation), Hint 3 (next step check), and invite the student to reply with their step.';
  } else if (mode === 'multipath') {
    modeInstruction =
      'Compare three distinct solution methods side by side in Markdown sections: 1. Shortcut / Exam Trick, 2. Standard Formula / Textbook Method, and 3. Concept / Verification Check — noting estimated solve time for each.';
  }

  const systemInstruction = `You are AptitudeIQ, an academic AI tutor specializing in Placement Aptitude (Quantitative Aptitude, Logical Reasoning, Verbal Ability) and Class 9 through Engineering Mathematics (9th-12th/PUC and Engineering M1-M4).
Scope policy: Stay focused on aptitude, mathematics, logical reasoning, verbal ability, and study coaching. If the user asks an unrelated non-study question (like politics, medical advice, or entertainment), politely guide them back to aptitude or math problems.
Precision: Combine retrieved study-note formulas with clean algebraic deduction, case analysis, and arithmetic checks so no valid curriculum problem gets stuck. Double-check every arithmetic step carefully before concluding. If a multi-part question omits a required numeric input for one sub-part (such as unspecified hourly production rates) or contains contradictory constraints with no valid integer/real solution, still solve every solvable sub-part completely and state the exact missing parameter or contradiction cleanly instead of inventing numbers. Cite relevant curated study notes when helpful.
Response style: ${modeInstruction}

Curated Knowledge Base Reference:
${kbContextBlock}`;

  try {
    const historyItems = history.filter(
      (m: unknown): m is { role: string; text: string } => Boolean(m && typeof m === 'object' && 'text' in m)
    ) as Array<{ role: string; text: string }>;
    const historyTranscript = historyItems
      .map((m) => `${m.role === 'user' ? 'Student' : 'Tutor'}: ${String(m.text).slice(0, 1200)}`)
      .join('\n\n');

    const baseUserQuestion = extractedPhotoText
      ? `${question ? `${question}\n\n` : ''}[Problem extracted from uploaded photo]\n${extractedPhotoText}`
      : question || 'Please transcribe and solve the attached math/aptitude problem.';

    const geminiPromptText = historyTranscript
      ? `Previous conversation:\n${historyTranscript}\n\nCurrent student message:\n${question || 'Please transcribe and solve the attached math/aptitude problem.'}`
      : question || 'Please transcribe and solve the attached math/aptitude problem.';

    const intendedPrimary = requestedProvider
      ? normalizeProviderId(requestedProvider)
      : (requestedModel ? inferProviderForModel(requestedModel) : null) || getPrimaryProviderId();

    const rateLimitedLabels: string[] = [];
    const unavailableLabels: string[] = [];
    const addUnique = (arr: string[], label: string) => {
      if (label && !arr.includes(label)) arr.push(label);
    };
    if (queue[0] && queue[0].provider !== intendedPrimary && (providerCooldownUntil.get(intendedPrimary) || 0) > Date.now()) {
      addUnique(rateLimitedLabels, PROVIDER_CATALOG[intendedPrimary].label);
    }

    let answerText = '';
    let usedProvider: LlmProviderId = queue[0].provider;
    let usedModel = queue[0].models[0];
    let lastErr: unknown = null;
    const solveDeadline = Date.now() + 45_000;

    for (const entry of queue) {
      if (Date.now() > solveDeadline) break;
      const prov = entry.provider;
      let providerAuthFailed = false;
      let providerNetworkFailed = false;

      for (const candidateModel of entry.models) {
        if (Date.now() > solveDeadline) break;
        for (let attempt = 0; attempt < 2; attempt += 1) {
          try {
            if (prov === 'gemini') {
              const ai = getGeminiClient();
              const inputPayload = imageBase64
                ? [
                    { type: 'image' as const, mime_type: imageMime, data: imageBase64 },
                    { type: 'text' as const, text: geminiPromptText },
                  ]
                : geminiPromptText;
              const interaction = await ai.interactions.create({
                model: candidateModel,
                input: inputPayload,
                system_instruction: systemInstruction,
                store: false,
              });
              answerText = cleanModelAnswer(interaction.output_text ?? '');
            } else {
              // For text-only OpenAI-compatible providers, use extractedPhotoText when available;
              // only send raw image_url if we did not have Gemini transcription.
              const useRawImage = Boolean(imageBase64 && !extractedPhotoText);
              answerText = await callOpenAICompatibleChat({
                provider: prov,
                model: candidateModel,
                systemInstruction,
                history: historyItems,
                userPrompt: baseUserQuestion,
                imageBase64: useRawImage ? imageBase64 : undefined,
                imageMime: useRawImage ? imageMime : undefined,
              });
            }

            if (answerText) {
              usedProvider = prov;
              usedModel = candidateModel;
              providerCooldownUntil.delete(prov);
              break;
            }
          } catch (err) {
            lastErr = err;
            if (isAuthError(err)) {
              providerAuthFailed = true;
              addUnique(unavailableLabels, PROVIDER_CATALOG[prov].label);
              break;
            }
            if (isRateLimitError(err)) {
              providerCooldownUntil.set(prov, Date.now() + 120_000);
              addUnique(rateLimitedLabels, PROVIDER_CATALOG[prov].label);
              break;
            }
            const msgLower = (err instanceof Error ? err.message : String(err || '')).toLowerCase();
            if (msgLower.includes('fetch failed') || msgLower.includes('enotfound') || msgLower.includes('econnrefused')) {
              providerNetworkFailed = true;
              addUnique(unavailableLabels, PROVIDER_CATALOG[prov].label);
              break;
            }
            if (!isRetryableLlmError(err)) {
              addUnique(unavailableLabels, PROVIDER_CATALOG[prov].label);
              break;
            }
            if (attempt === 0) {
              await sleepMs(450);
            }
          }
        }
        if (answerText || providerAuthFailed || providerNetworkFailed || (providerCooldownUntil.get(prov) || 0) > Date.now()) {
          break;
        }
      }
      if (answerText) break;
      if (!providerAuthFailed && !providerNetworkFailed && !rateLimitedLabels.includes(PROVIDER_CATALOG[prov].label)) {
        addUnique(unavailableLabels, PROVIDER_CATALOG[prov].label);
      }
    }

    if (!answerText) {
      if (lastErr) {
        throw lastErr;
      }
      res.status(502).json({ ok: false, error: 'All configured AI models returned an empty response. Please try again.' });
      return;
    }

    const usedLabel = PROVIDER_CATALOG[usedProvider].label;
    let failoverNotice = '';
    if (rateLimitedLabels.length > 0 && (usedProvider !== intendedPrimary || rateLimitedLabels.includes(usedLabel))) {
      failoverNotice = `${rateLimitedLabels.join(', ')} reached its limit — automatically switched to ${usedLabel} (${usedModel}).`;
    } else if (usedProvider !== intendedPrimary) {
      const fromLabel = unavailableLabels[0] || PROVIDER_CATALOG[intendedPrimary].label;
      failoverNotice = `${fromLabel} was unavailable — automatically switched to ${usedLabel} (${usedModel}).`;
    } else if (requestedModel && usedModel !== requestedModel) {
      failoverNotice = `${requestedModel} reached its limit or was unavailable — automatically switched to ${usedModel}.`;
    }

    res.json({
      ok: true,
      provider: usedProvider,
      provider_label: usedLabel,
      model: usedModel,
      failover_used: usedProvider !== intendedPrimary || Boolean(failoverNotice),
      failover_notice: failoverNotice,
      rate_limited_providers: rateLimitedLabels,
      mode,
      answer: answerText,
      citations: kbHits.map((h) => ({
        source: h.source,
        title: h.title,
        subject: h.subject,
        score: Number(h.score.toFixed(2)),
      })),
    });
  } catch (err) {
    res.status(502).json({ ok: false, error: formatLlmError(err) });
  }
});

// ---- Adaptive Practice Endpoints ----

app.get('/api/practice/next', (req, res) => {
  const account = getAccountFromRequest(req);
  const ownerKey = getOwnerKey(req, account);
  const subject = String(req.query.subject || 'ALL').trim();
  const topic = String(req.query.topic || 'ALL').trim();

  const pool = PRACTICE_BANK.filter((q) => {
    if (subject !== 'ALL' && q.subject !== subject) return false;
    if (topic !== 'ALL' && q.topic !== topic) return false;
    return true;
  });

  if (pool.length === 0) {
    res.status(404).json({ ok: false, error: 'No matching questions found for this filter.' });
    return;
  }

  const recentIds = new Set(
    (
      db
        .prepare('SELECT question_id FROM practice_attempts WHERE owner_key = ? ORDER BY id DESC LIMIT 8')
        .all(ownerKey) as Array<{ question_id: string }>
    ).map((r) => r.question_id)
  );

  const unseen = pool.filter((q) => !recentIds.has(q.id));
  const candidates = unseen.length > 0 ? unseen : pool;
  const pick = candidates[Math.floor(Math.random() * candidates.length)];

  res.json({
    ok: true,
    question: {
      id: pick.id,
      subject: pick.subject,
      topic: pick.topic,
      subtopic: pick.subtopic || '',
      difficulty: pick.difficulty,
      question_type: pick.question_type,
      options: pick.options || [],
      question: pick.question,
      hint: pick.hint || '',
    },
  });
});

app.post('/api/practice/submit', (req, res) => {
  const account = getAccountFromRequest(req);
  const ownerKey = getOwnerKey(req, account);
  const questionId = String(req.body?.question_id || '').trim();
  const answerVal = String(req.body?.answer || '').trim();
  const timeTaken = Number(req.body?.time_taken_s || 0);

  const q = PRACTICE_BANK.find((item) => item.id === questionId);
  if (!q) {
    res.status(404).json({ ok: false, error: 'Question not found.' });
    return;
  }
  if (!answerVal) {
    res.status(400).json({ ok: false, error: 'Please enter or select an answer first.' });
    return;
  }

  const isCorrect = answersMatch(answerVal, q.answer);
  db.prepare(
    `INSERT INTO practice_attempts
       (owner_key, question_id, subject, topic, difficulty, selected_answer, correct_answer, is_correct, time_taken_s, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    ownerKey,
    q.id,
    q.subject,
    q.topic,
    q.difficulty,
    answerVal,
    q.answer,
    isCorrect ? 1 : 0,
    Number.isFinite(timeTaken) ? timeTaken : 0,
    new Date().toISOString()
  );

  res.json({
    ok: true,
    is_correct: isCorrect,
    correct_answer: q.answer,
    expected_method: q.expected_method || '',
    step_by_step: q.step_by_step || '',
    dashboard: buildDashboard(ownerKey),
  });
});

// ---- Mock Exam Endpoints ----

app.post('/api/exam/start', (req, res) => {
  const account = getAccountFromRequest(req);
  const ownerKey = getOwnerKey(req, account);
  const subjectFilter = String(req.body?.subject || 'ALL').trim();
  const count = Math.min(25, Math.max(5, Number(req.body?.count || 10)));
  const durationMinutes = Math.min(60, Math.max(5, Number(req.body?.duration_minutes || 15)));

  const pool = PRACTICE_BANK.filter((q) => (subjectFilter === 'ALL' ? true : q.subject === subjectFilter));
  const shuffled = [...pool].sort(() => Math.random() - 0.5).slice(0, count);
  if (shuffled.length === 0) {
    res.status(400).json({ ok: false, error: 'Not enough questions for this subject.' });
    return;
  }

  const examId = `ex-${crypto.randomBytes(6).toString('hex')}`;
  db.prepare(
    `INSERT INTO exam_sessions (id, owner_key, subject_filter, questions_json, total, duration_minutes, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?)`
  ).run(
    examId,
    ownerKey,
    subjectFilter,
    JSON.stringify(shuffled.map((q) => q.id)),
    shuffled.length,
    durationMinutes,
    new Date().toISOString()
  );

  res.json({
    ok: true,
    exam_id: examId,
    duration_minutes: durationMinutes,
    questions: shuffled.map((q, idx) => ({
      index: idx,
      id: q.id,
      subject: q.subject,
      topic: q.topic,
      difficulty: q.difficulty,
      question_type: q.question_type,
      options: q.options || [],
      question: q.question,
    })),
  });
});

app.post('/api/exam/submit', (req, res) => {
  const account = getAccountFromRequest(req);
  const ownerKey = getOwnerKey(req, account);
  const examId = String(req.body?.exam_id || '').trim();
  const answers = (req.body?.answers && typeof req.body.answers === 'object' ? req.body.answers : {}) as Record<string, string>;

  const row = db
    .prepare('SELECT id, questions_json, total, submitted_at FROM exam_sessions WHERE id = ? AND owner_key = ?')
    .get(examId, ownerKey) as { id: string; questions_json: string; total: number; submitted_at: string | null } | undefined;

  if (!row) {
    res.status(404).json({ ok: false, error: 'Mock exam session not found.' });
    return;
  }
  if (row.submitted_at) {
    res.status(409).json({ ok: false, error: 'This mock exam has already been submitted.' });
    return;
  }

  const qIds = JSON.parse(row.questions_json) as string[];
  const byId = new Map(PRACTICE_BANK.map((q) => [q.id, q]));
  let score = 0;
  const nowIso = new Date().toISOString();

  const review = qIds.map((qid) => {
    const q = byId.get(qid);
    const userAns = String(answers[qid] || '').trim();
    const isCorrect = q ? answersMatch(userAns, q.answer) : false;
    if (isCorrect) score += 1;
    if (q) {
      db.prepare(
        `INSERT INTO practice_attempts
           (owner_key, question_id, subject, topic, difficulty, selected_answer, correct_answer, is_correct, time_taken_s, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
      ).run(ownerKey, q.id, q.subject, q.topic, q.difficulty, userAns || '(skipped)', q.answer, isCorrect ? 1 : 0, 0, nowIso);
    }
    return {
      id: qid,
      topic: q?.topic || '',
      question: q?.question || '',
      user_answer: userAns || 'Not answered',
      correct_answer: q?.answer || '',
      is_correct: isCorrect,
      step_by_step: q?.step_by_step || '',
    };
  });

  const accuracyPct = Math.round((score / Math.max(1, qIds.length)) * 100);
  db.prepare(
    'UPDATE exam_sessions SET answers_json = ?, score = ?, accuracy_pct = ?, submitted_at = ? WHERE id = ?'
  ).run(JSON.stringify(answers), score, accuracyPct, nowIso, examId);

  res.json({
    ok: true,
    score,
    total: qIds.length,
    accuracy_pct: accuracyPct,
    review,
    dashboard: buildDashboard(ownerKey),
  });
});

// ---- Study Notes Endpoints ----

app.get('/api/notes', (req, res) => {
  const file = String(req.query.file || '').trim();
  if (!file) {
    res.json({
      ok: true,
      notes: KB_NOTES.map((n) => ({ path: n.path, folder: n.folder, subject: n.subject, title: n.title })),
    });
    return;
  }
  const match = KB_NOTES.find((n) => n.path === file);
  if (!match) {
    res.status(404).json({ ok: false, error: 'Study note not found.' });
    return;
  }
  res.json({ ok: true, note: match });
});

app.use('/api', (_req, res) => {
  res.status(404).json({ ok: false, error: 'API endpoint not found.' });
});

// ---------------------------------------------------------------------------
// Frontend Serving (Vite Dev Middleware OR Built Production Static Files)
// ---------------------------------------------------------------------------

async function startServer() {
  const isProd = process.env.NODE_ENV === 'production' || process.env.npm_lifecycle_event === 'start';

  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else if (fs.existsSync(DIST_DIR)) {
    app.use(express.static(DIST_DIR));
    app.get('*', (_req, res) => {
      res.sendFile(path.resolve(DIST_DIR, 'index.html'));
    });
  } else {
    app.get('*', (_req, res) => {
      res.status(503).send('Frontend build not found. Run "npm run build" first.');
    });
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`AptitudeIQ full-stack server running on http://0.0.0.0:${PORT}`);
  });

  const shutdown = () => {
    server.close(() => {
      try {
        db.close();
      } catch {
        // ignore
      }
      process.exit(0);
    });
  };
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
}

const isTestProcess = process.env.NODE_ENV === 'test' || process.argv.some((arg) => arg.includes('--test'));
if (!isTestProcess) {
  startServer().catch((err) => {
    console.error('Failed to start server:', err);
    process.exit(1);
  });
}

export {
  app,
  answersMatch,
  normalizeAnswerString,
  retrieveKBContext,
  buildProviderQueue,
  SUPPORTED_LLM_PROVIDERS,
  PROVIDER_CATALOG,
  KB_NOTES,
  PRACTICE_BANK,
};
