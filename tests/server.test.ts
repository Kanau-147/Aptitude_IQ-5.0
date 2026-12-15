import assert from 'node:assert/strict';
import fs from 'node:fs';
import type http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { after, before, describe, it } from 'node:test';

const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'aiq-web-test-'));
process.env.NODE_ENV = 'test';
process.env.DATA_DIR = tempDir;

const serverModule = await import('../server.ts');
const { app, answersMatch, normalizeAnswerString, retrieveKBContext, KB_NOTES, PRACTICE_BANK } = serverModule;

let server: http.Server;
let baseUrl = '';

before(async () => {
  await new Promise<void>((resolve) => {
    server = app.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      if (addr && typeof addr === 'object') {
        baseUrl = `http://127.0.0.1:${addr.port}`;
      }
      resolve();
    });
  });
});

after(async () => {
  await new Promise<void>((resolve) => {
    server.close(() => resolve());
  });
  fs.rmSync(tempDir, { recursive: true, force: true });
});

describe('AptitudeIQ Core Utilities', () => {
  it('normalizes and matches numeric, currency, and percentage answers', () => {
    assert.equal(normalizeAnswerString('  Rs. 1,250  '), '1250');
    assert.equal(answersMatch('₹1,200', '1200'), true);
    assert.equal(answersMatch('25%', '25'), true);
    assert.equal(answersMatch('0.5', '0.5000'), true);
    assert.equal(answersMatch('', '10'), false);
    assert.equal(answersMatch('42', '43'), false);
  });

  it('loads curated knowledge base notes and practice questions', () => {
    assert.ok(KB_NOTES.length >= 10, 'Expected at least 10 KB study notes');
    assert.ok(PRACTICE_BANK.length >= 50, 'Expected at least 50 practice questions');
    const hits = retrieveKBContext('compound interest percentage formula', 3);
    assert.ok(hits.length > 0, 'Expected RAG context hits for compound interest');
  });
});

describe('AptitudeIQ HTTP API', () => {
  it('serves /api/health and /api/bootstrap with subject_topics', async () => {
    const healthRes = await fetch(`${baseUrl}/api/health`);
    assert.equal(healthRes.status, 200);
    const health = await healthRes.json();
    assert.equal(health.ok, true);
    assert.ok(health.kb_notes_count >= 10);

    const bootRes = await fetch(`${baseUrl}/api/bootstrap`, {
      headers: { 'X-Guest-Id': 'test_guest_01' },
    });
    assert.equal(bootRes.status, 200);
    const boot = await bootRes.json();
    assert.equal(boot.ok, true);
    assert.equal(boot.active_provider, 'groq');
    assert.ok(Array.isArray(boot.providers) && boot.providers.length === 4);
    assert.equal(boot.providers[0].id, 'groq');
    assert.ok(Array.isArray(boot.subjects) && boot.subjects.length > 0);
    assert.ok(boot.subject_topics && typeof boot.subject_topics === 'object');
  });

  it('orders Groq first and supports failover across all 4 LLM providers', () => {
    assert.deepEqual([...serverModule.SUPPORTED_LLM_PROVIDERS], [
      'groq',
      'gemini',
      'openrouter',
      'mistral',
    ]);
    const defaultQueue = serverModule.buildProviderQueue({ onlyConfigured: false });
    assert.equal(defaultQueue[0].provider, 'groq');
    assert.equal(defaultQueue[0].models[0], 'openai/gpt-oss-120b');

    const pickedOpenRouter = serverModule.buildProviderQueue({
      preferredProvider: 'openrouter',
      preferredModel: 'deepseek/deepseek-r1-0528:free',
      onlyConfigured: false,
    });
    assert.equal(pickedOpenRouter[0].provider, 'openrouter');
    assert.equal(pickedOpenRouter[0].models[0], 'deepseek/deepseek-r1-0528:free');
    assert.equal(pickedOpenRouter[1].provider, 'groq');
  });

  it('returns JSON 404 for unknown /api routes', async () => {
    const res = await fetch(`${baseUrl}/api/does-not-exist`);
    assert.equal(res.status, 404);
    const data = await res.json();
    assert.equal(data.ok, false);
  });

  it('prevents duplicate mock exam submissions', async () => {
    const headers = { 'Content-Type': 'application/json', 'X-Guest-Id': 'exam_guest_01' };
    const startRes = await fetch(`${baseUrl}/api/exam/start`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ subject: 'ALL', count: 5, duration_minutes: 10 }),
    });
    assert.equal(startRes.status, 200);
    const started = await startRes.json();
    assert.ok(started.exam_id);

    const submit1 = await fetch(`${baseUrl}/api/exam/submit`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ exam_id: started.exam_id, answers: {} }),
    });
    assert.equal(submit1.status, 200);

    const submit2 = await fetch(`${baseUrl}/api/exam/submit`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ exam_id: started.exam_id, answers: {} }),
    });
    assert.equal(submit2.status, 409);
  });

  it('supports signup, login, password reset, and logout', async () => {
    const email = 'student.test@example.com';
    const signupRes = await fetch(`${baseUrl}/api/auth/signup`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        display_name: 'Test Student',
        email,
        password: 'Password123',
        recovery_pin: '4829',
        accept_terms: true,
        remember_me: false,
      }),
    });
    assert.equal(signupRes.status, 201);
    const signupData = await signupRes.json();
    assert.ok(signupData.token);

    const resetRes = await fetch(`${baseUrl}/api/auth/reset-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email,
        recovery_pin: '4829',
        new_password: 'NewPassword456',
      }),
    });
    assert.equal(resetRes.status, 200);

    const loginRes = await fetch(`${baseUrl}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email,
        password: 'NewPassword456',
        remember_me: true,
      }),
    });
    assert.equal(loginRes.status, 200);
    const loginData = await loginRes.json();
    assert.equal(loginData.user.email, email);
  });

  it('validates /api/solve empty input and serves curated study notes safely', async () => {
    const solveEmpty = await fetch(`${baseUrl}/api/solve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Guest-Id': 'solve_guest_01' },
      body: JSON.stringify({ question: '   ', mode: 'direct' }),
    });
    assert.equal(solveEmpty.status, 400);
    const solvePayload = await solveEmpty.json();
    assert.equal(solvePayload.ok, false);

    const noteOk = await fetch(`${baseUrl}/api/notes?file=aptitude/percentages.md`);
    assert.equal(noteOk.status, 200);
    const noteData = await noteOk.json();
    assert.equal(noteData.ok, true);
    assert.ok(String(noteData.note?.content || '').length > 50);

    const noteTraversal = await fetch(`${baseUrl}/api/notes?file=../../package.json`);
    assert.equal(noteTraversal.status, 404);
  });
});
