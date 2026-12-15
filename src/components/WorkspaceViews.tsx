import React, { useEffect, useState } from 'react';
import { CheckCircle2, Clock, Flag, HelpCircle, XCircle } from 'lucide-react';
import type { DashboardSummary, ExamQuestionItem, NoteMeta, PracticeQuestionItem } from '../types';
import { MarkdownText } from './MarkdownText';

interface ApiHeadersFn {
  (): Record<string, string>;
}

// ---------------------------------------------------------------------------
// 1. Practice View
// ---------------------------------------------------------------------------

export const PracticeView: React.FC<{
  subjects: string[];
  topics: string[];
  subjectTopics?: Record<string, string[]>;
  getHeaders: ApiHeadersFn;
  onDashboardUpdate: (dash: DashboardSummary) => void;
}> = ({ subjects, topics, subjectTopics = {}, getHeaders, onDashboardUpdate }) => {
  const [subject, setSubject] = useState('ALL');
  const [topic, setTopic] = useState('ALL');
  const availableTopics = subject !== 'ALL' && subjectTopics[subject] ? subjectTopics[subject] : topics;
  const [question, setQuestion] = useState<PracticeQuestionItem | null>(null);
  const [answer, setAnswer] = useState('');
  const [showHint, setShowHint] = useState(false);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [startedAt, setStartedAt] = useState<number>(Date.now());
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState<{
    is_correct: boolean;
    correct_answer: string;
    expected_method: string;
    step_by_step: string;
  } | null>(null);

  const loadNext = async (nextSubject = subject, nextTopic = topic) => {
    setLoading(true);
    setError('');
    setFeedback(null);
    setShowHint(false);
    setAnswer('');
    try {
      const qs = new URLSearchParams({ subject: nextSubject, topic: nextTopic });
      const res = await fetch(`/api/practice/next?${qs.toString()}`, { headers: getHeaders() });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'Could not load a practice question.');
        setQuestion(null);
        return;
      }
      setQuestion(data.question);
      setStartedAt(Date.now());
    } catch {
      setError('Unable to reach the practice bank.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadNext('ALL', 'ALL');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submitAnswer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question || !answer.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      const elapsed = Math.max(1, (Date.now() - startedAt) / 1000);
      const res = await fetch('/api/practice/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...getHeaders() },
        body: JSON.stringify({
          question_id: question.id,
          answer: answer.trim(),
          time_taken_s: Number(elapsed.toFixed(1)),
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'Could not check answer.');
        return;
      }
      setFeedback({
        is_correct: data.is_correct,
        correct_answer: data.correct_answer,
        expected_method: data.expected_method,
        step_by_step: data.step_by_step,
      });
      if (data.dashboard) {
        onDashboardUpdate(data.dashboard);
      }
    } catch {
      setError('Network error submitting answer.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto w-full px-4 sm:px-6 py-5 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold bg-gradient-to-r from-emerald-600 to-teal-600 bg-clip-text text-transparent">
            Adaptive Practice
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">Curated syllabus problems with step-by-step solutions and mastery updates.</p>
        </div>

        <div className="grid grid-cols-2 sm:flex items-center gap-2">
          <select
            aria-label="Filter by subject"
            value={subject}
            onChange={(e) => {
              const val = e.target.value;
              setSubject(val);
              setTopic('ALL');
              void loadNext(val, 'ALL');
            }}
            className="min-h-[44px] px-3 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-800"
          >
            <option value="ALL">All Subjects</option>
            {subjects.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by topic"
            value={topic}
            onChange={(e) => {
              const val = e.target.value;
              setTopic(val);
              void loadNext(subject, val);
            }}
            className="min-h-[44px] px-3 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-800"
          >
            <option value="ALL">All Topics</option>
            {availableTopics.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">{error}</div>
      )}

      {loading && (
        <div className="bg-white border border-slate-200 rounded-2xl p-6 text-sm text-slate-500">
          Loading next question...
        </div>
      )}

      {!loading && question && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 space-y-5">
          <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-slate-700">{question.subject}</span>
              <span aria-hidden="true">·</span>
              <span>{question.topic}</span>
              <span aria-hidden="true">·</span>
              <span>{question.difficulty}</span>
            </div>
            {question.hint && (
              <button
                type="button"
                onClick={() => setShowHint((v) => !v)}
                className="min-h-[40px] inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline shrink-0"
              >
                <HelpCircle className="h-4 w-4" />
                <span>{showHint ? 'Hide hint' : 'Show hint'}</span>
              </button>
            )}
          </div>

          <p className="text-base font-medium text-slate-900 leading-relaxed">{question.question}</p>

          {showHint && question.hint && (
            <div className="p-3.5 rounded-xl bg-blue-50 border border-blue-200 text-xs text-blue-900 leading-relaxed">
              <span className="font-semibold">Hint:</span> {question.hint}
            </div>
          )}

          <form onSubmit={submitAnswer} className="space-y-4">
            {question.options && question.options.length > 0 ? (
              <div className="space-y-2.5">
                {question.options.map((opt) => (
                  <label
                    key={opt}
                    className={`min-h-[48px] flex items-center gap-3 px-4 py-3 rounded-xl border cursor-pointer transition-colors ${
                      answer === opt
                        ? 'border-blue-600 bg-blue-50 text-slate-900'
                        : 'border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-800'
                    }`}
                  >
                    <input
                      type="radio"
                      name="practice-option"
                      value={opt}
                      checked={answer === opt}
                      disabled={Boolean(feedback)}
                      onChange={() => setAnswer(opt)}
                      className="text-blue-600"
                    />
                    <span className="text-sm">{opt}</span>
                  </label>
                ))}
              </div>
            ) : (
              <div>
                <label htmlFor="practiceAnswerInput" className="block text-xs font-medium text-slate-600 mb-1.5">
                  Your Answer
                </label>
                <input
                  id="practiceAnswerInput"
                  type="text"
                  value={answer}
                  disabled={Boolean(feedback)}
                  onChange={(e) => setAnswer(e.target.value)}
                  placeholder="Type numeric or exact answer (e.g. 80 or 20%)"
                  className="w-full min-h-[46px] px-4 py-2.5 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3">
              {!feedback ? (
                <button
                  type="submit"
                  disabled={submitting || !answer.trim()}
                  className="min-h-[46px] px-5 py-2.5 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-50 transition-colors"
                >
                  {submitting ? 'Checking...' : 'Check answer'}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => void loadNext(subject, topic)}
                  className="min-h-[46px] px-5 py-2.5 rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800 transition-colors"
                >
                  Next question
                </button>
              )}

              {!feedback && (
                <button
                  type="button"
                  onClick={() => void loadNext(subject, topic)}
                  className="min-h-[46px] px-4 py-2.5 rounded-xl border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50 transition-colors"
                >
                  Skip
                </button>
              )}
            </div>
          </form>

          {feedback && (
            <div
              className={`p-4 rounded-xl border space-y-2 ${
                feedback.is_correct
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-950'
                  : 'bg-rose-50 border-rose-200 text-rose-950'
              }`}
            >
              <div className="flex items-center gap-2 text-sm font-semibold">
                {feedback.is_correct ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />
                ) : (
                  <XCircle className="h-4 w-4 text-rose-700 shrink-0" />
                )}
                <span>
                  {feedback.is_correct
                    ? 'Correct'
                    : `Incorrect — Expected answer: ${feedback.correct_answer}`}
                </span>
              </div>
              {feedback.expected_method && (
                <p className="text-xs leading-relaxed">
                  <span className="font-semibold">Method:</span> {feedback.expected_method}
                </p>
              )}
              {feedback.step_by_step && (
                <p className="text-xs leading-relaxed">
                  <span className="font-semibold">Solution:</span> {feedback.step_by_step}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------------------
// 2. Timed Mock Exam View
// ---------------------------------------------------------------------------

export const ExamView: React.FC<{
  subjects: string[];
  getHeaders: ApiHeadersFn;
  onDashboardUpdate: (dash: DashboardSummary) => void;
}> = ({ subjects, getHeaders, onDashboardUpdate }) => {
  const [subject, setSubject] = useState('ALL');
  const [count, setCount] = useState(10);
  const [duration, setDuration] = useState(15);
  const [examId, setExamId] = useState('');
  const [questions, setQuestions] = useState<ExamQuestionItem[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const answersRef = React.useRef<Record<string, string>>({});
  answersRef.current = answers;
  const [flagged, setFlagged] = useState<Record<string, boolean>>({});
  const [currentIdx, setCurrentIdx] = useState(0);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [starting, setStarting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<{
    score: number;
    total: number;
    accuracy_pct: number;
    review: Array<{
      id: string;
      topic: string;
      question: string;
      user_answer: string;
      correct_answer: string;
      is_correct: boolean;
      step_by_step: string;
    }>;
  } | null>(null);

  const submitExam = async (forceId?: string) => {
    const targetId = forceId || examId;
    if (!targetId || submitting) return;
    setSubmitting(true);
    setError('');
    try {
      const res = await fetch('/api/exam/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...getHeaders() },
        body: JSON.stringify({ exam_id: targetId, answers: answersRef.current }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'Could not submit mock exam.');
        return;
      }
      setResult({
        score: data.score,
        total: data.total,
        accuracy_pct: data.accuracy_pct,
        review: data.review,
      });
      setExamId('');
      if (data.dashboard) onDashboardUpdate(data.dashboard);
    } catch {
      setError('Network error submitting mock exam.');
    } finally {
      setSubmitting(false);
    }
  };

  useEffect(() => {
    if (!examId || result || secondsLeft <= 0) return;
    const timer = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          void submitExam(examId);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [examId, result]);

  const startExam = async () => {
    setStarting(true);
    setError('');
    setResult(null);
    setAnswers({});
    setFlagged({});
    setCurrentIdx(0);
    try {
      const res = await fetch('/api/exam/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...getHeaders() },
        body: JSON.stringify({ subject, count, duration_minutes: duration }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'Could not create mock exam.');
        return;
      }
      setExamId(data.exam_id);
      setQuestions(data.questions);
      setSecondsLeft(data.duration_minutes * 60);
    } catch {
      setError('Network error starting mock exam.');
    } finally {
      setStarting(false);
    }
  };

  const mins = Math.floor(secondsLeft / 60);
  const secs = secondsLeft % 60;
  const activeQ = questions[currentIdx];

  return (
    <div className="max-w-4xl mx-auto w-full px-4 sm:px-6 py-5 space-y-5">
      <div>
        <h1 className="text-xl font-bold bg-gradient-to-r from-orange-600 to-amber-600 bg-clip-text text-transparent">
          Timed Mock Exam
        </h1>
        <p className="text-xs text-slate-600 mt-0.5">Test speed and accuracy with auto-submit countdown and full solution review.</p>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">{error}</div>
      )}

      {!examId && !result && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Subject Scope</label>
              <select
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-slate-200 text-sm text-slate-900"
              >
                <option value="ALL">Mixed (All Subjects)</option>
                {subjects.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Questions</label>
              <select
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
                className="w-full min-h-[44px] px-3 rounded-xl border border-slate-200 text-sm text-slate-900"
              >
                <option value={5}>5 Questions</option>
                <option value={10}>10 Questions</option>
                <option value={15}>15 Questions</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Time Limit</label>
              <select
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
                className="w-full min-h-[44px] px-3 rounded-xl border border-slate-200 text-sm text-slate-900"
              >
                <option value={10}>10 Minutes</option>
                <option value={15}>15 Minutes</option>
                <option value={30}>30 Minutes</option>
              </select>
            </div>
          </div>

          <button
            type="button"
            disabled={starting}
            onClick={() => void startExam()}
            className="min-h-[48px] px-6 py-2.5 rounded-xl bg-orange-600 text-white text-sm font-semibold hover:bg-orange-700 disabled:opacity-60 transition-colors"
          >
            {starting ? 'Preparing exam...' : 'Start mock exam'}
          </button>
        </div>
      )}

      {examId && activeQ && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 space-y-5">
            <div className="flex items-center justify-between gap-2 pb-3 border-b border-slate-100">
              <div className="text-xs text-slate-500">
                <span className="font-semibold text-slate-900">
                  Question {currentIdx + 1} of {questions.length}
                </span>
                <span className="mx-1.5">·</span>
                <span>{activeQ.topic}</span>
              </div>
              <div
                className={`inline-flex items-center gap-1.5 font-mono text-sm font-semibold tabular-nums ${
                  secondsLeft <= 60 ? 'text-rose-600' : 'text-orange-600'
                }`}
              >
                <Clock className="h-4 w-4" />
                <span>
                  {String(mins).padStart(2, '0')}:{String(secs).padStart(2, '0')}
                </span>
              </div>
            </div>

            <p className="text-base font-medium text-slate-900 leading-relaxed">{activeQ.question}</p>

            {activeQ.options && activeQ.options.length > 0 ? (
              <div className="space-y-2.5">
                {activeQ.options.map((opt) => (
                  <label
                    key={opt}
                    className={`min-h-[48px] flex items-center gap-3 px-4 py-3 rounded-xl border cursor-pointer ${
                      answers[activeQ.id] === opt
                        ? 'border-blue-600 bg-blue-50 text-slate-900'
                        : 'border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-800'
                    }`}
                  >
                    <input
                      type="radio"
                      name={`exam-q-${activeQ.id}`}
                      checked={answers[activeQ.id] === opt}
                      onChange={() => setAnswers((prev) => ({ ...prev, [activeQ.id]: opt }))}
                    />
                    <span className="text-sm">{opt}</span>
                  </label>
                ))}
              </div>
            ) : (
              <input
                type="text"
                value={answers[activeQ.id] || ''}
                onChange={(e) => setAnswers((prev) => ({ ...prev, [activeQ.id]: e.target.value }))}
                placeholder="Type your answer"
                className="w-full min-h-[46px] px-4 py-2.5 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={currentIdx === 0}
                  onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                  className="min-h-[44px] px-4 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={currentIdx >= questions.length - 1}
                  onClick={() => setCurrentIdx((i) => Math.min(questions.length - 1, i + 1))}
                  className="min-h-[44px] px-4 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 disabled:opacity-40"
                >
                  Next
                </button>
              </div>

              <button
                type="button"
                onClick={() => setFlagged((prev) => ({ ...prev, [activeQ.id]: !prev[activeQ.id] }))}
                className={`min-h-[44px] inline-flex items-center gap-1.5 px-3.5 rounded-xl border text-xs font-semibold ${
                  flagged[activeQ.id]
                    ? 'border-purple-300 bg-purple-50 text-purple-700'
                    : 'border-slate-200 text-slate-600'
                }`}
              >
                <Flag className="h-3.5 w-3.5" />
                <span>{flagged[activeQ.id] ? 'Flagged' : 'Mark review'}</span>
              </button>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <div className="text-xs font-semibold text-slate-800">Question Palette</div>
            <div className="grid grid-cols-5 gap-2">
              {questions.map((q, idx) => {
                const isCurr = idx === currentIdx;
                const isDone = Boolean((answers[q.id] || '').trim());
                const isFlag = Boolean(flagged[q.id]);
                return (
                  <button
                    key={q.id}
                    type="button"
                    onClick={() => setCurrentIdx(idx)}
                    className={`min-h-[44px] rounded-xl font-mono text-xs font-semibold border transition-colors ${
                      isCurr
                        ? 'border-blue-600 ring-2 ring-blue-200 text-blue-700 bg-white'
                        : isFlag
                        ? 'border-purple-300 bg-purple-50 text-purple-700'
                        : isDone
                        ? 'border-emerald-300 bg-emerald-50 text-emerald-700'
                        : 'border-slate-200 bg-slate-50 text-slate-700'
                    }`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              disabled={submitting}
              onClick={() => void submitExam()}
              className="w-full min-h-[46px] rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800 transition-colors"
            >
              {submitting ? 'Grading...' : 'Submit exam'}
            </button>
          </div>
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs text-slate-500">Mock Exam Score</div>
              <div className="text-2xl font-bold font-mono tabular-nums text-slate-900 mt-0.5">
                {result.score} / {result.total} ({result.accuracy_pct}%)
              </div>
            </div>
            <button
              type="button"
              onClick={() => setResult(null)}
              className="min-h-[44px] px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700"
            >
              Take another exam
            </button>
          </div>

          <div className="space-y-3">
            {result.review.map((r, i) => (
              <div key={r.id} className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 space-y-2">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-slate-800">
                    Q{i + 1} · {r.topic}
                  </span>
                  <span className={`font-semibold ${r.is_correct ? 'text-emerald-700' : 'text-rose-700'}`}>
                    {r.is_correct ? 'Correct' : 'Needs Review'}
                  </span>
                </div>
                <p className="text-sm text-slate-900">{r.question}</p>
                <div className="text-xs text-slate-600">
                  <span>Your answer: {r.user_answer}</span>
                  <span className="mx-1.5">·</span>
                  <span className="font-semibold text-slate-900">Expected: {r.correct_answer}</span>
                </div>
                {r.step_by_step && <p className="text-xs text-slate-600 leading-relaxed">{r.step_by_step}</p>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------------------
// 3. Progress & Study Plan View
// ---------------------------------------------------------------------------

export const ProgressView: React.FC<{ dashboard: DashboardSummary }> = ({ dashboard }) => {
  return (
    <div className="max-w-4xl mx-auto w-full px-4 sm:px-6 py-5 space-y-5">
      <div>
        <h1 className="text-xl font-bold bg-gradient-to-r from-violet-600 to-indigo-600 bg-clip-text text-transparent">
          Progress &amp; Study Plan
        </h1>
        <p className="text-xs text-slate-600 mt-0.5">
          Calculated directly from your solved practice and mock exam attempts.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-gradient-to-br from-blue-50 to-indigo-50 border border-blue-200/80 rounded-2xl p-4">
          <div className="text-xs font-medium text-blue-700">Exam Readiness</div>
          <div className="text-2xl font-bold font-mono tabular-nums text-blue-700 mt-1">
            {dashboard.readiness_score}/100
          </div>
        </div>
        <div className="bg-gradient-to-br from-emerald-50 to-teal-50 border border-emerald-200/80 rounded-2xl p-4">
          <div className="text-xs font-medium text-emerald-700">Accuracy</div>
          <div className="text-2xl font-bold font-mono tabular-nums text-emerald-700 mt-1">
            {dashboard.accuracy_pct}%
          </div>
        </div>
        <div className="bg-gradient-to-br from-orange-50 to-amber-50 border border-orange-200/80 rounded-2xl p-4">
          <div className="text-xs font-medium text-orange-700">Questions Solved</div>
          <div className="text-2xl font-bold font-mono tabular-nums text-orange-700 mt-1">
            {dashboard.total_attempts}
          </div>
        </div>
        <div className="bg-gradient-to-br from-purple-50 to-fuchsia-50 border border-purple-200/80 rounded-2xl p-4">
          <div className="text-xs font-medium text-purple-700">Topics Practiced</div>
          <div className="text-2xl font-bold font-mono tabular-nums text-purple-700 mt-1">
            {dashboard.topics_practiced}
          </div>
        </div>
      </div>

      {dashboard.total_attempts === 0 ? (
        <div className="bg-white border border-slate-200 rounded-2xl p-6 text-sm text-slate-600">
          Solve a few questions in <span className="font-semibold text-slate-900">Practice</span> or finish a{' '}
          <span className="font-semibold text-slate-900">Mock Exam</span> to unlock topic mastery scores and personalized revision priorities.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Topic Mastery Breakdown</h2>
            <div className="space-y-3">
              {dashboard.topic_stats.map((t) => (
                <div key={`${t.subject}-${t.topic}`} className="space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-slate-800 truncate">{t.topic}</span>
                    <span className="font-mono tabular-nums text-slate-600 shrink-0">
                      {t.correct}/{t.attempts} · {t.mastery_score}%
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-blue-600"
                      style={{ width: `${Math.max(4, t.mastery_score)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Priority Revision Topics</h2>
              {dashboard.weak_topics.length === 0 ? (
                <p className="text-xs text-emerald-700 mt-2">All practiced topics are currently above 70% mastery.</p>
              ) : (
                <ul className="mt-2 space-y-2 text-xs text-slate-700">
                  {dashboard.weak_topics.slice(0, 5).map((w) => (
                    <li key={w.topic} className="flex items-center justify-between gap-2 py-1.5 border-b border-slate-100 last:border-0">
                      <span>
                        {w.topic} <span className="text-slate-400">· {w.subject}</span>
                      </span>
                      <span className="font-mono tabular-nums text-orange-600 font-semibold">{w.mastery_score}%</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {dashboard.recent_mistakes.length > 0 && (
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Recent Mistakes</h2>
                <ul className="mt-2 space-y-2 text-xs text-slate-600">
                  {dashboard.recent_mistakes.slice(0, 4).map((m, idx) => (
                    <li key={`${m.question_id}-${idx}`} className="py-1.5 border-b border-slate-100 last:border-0">
                      <div className="font-medium text-slate-800">{m.topic}</div>
                      <div>
                        Answered <span className="font-mono text-rose-700">{m.selected_answer}</span> · Expected{' '}
                        <span className="font-mono text-emerald-700">{m.correct_answer}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------------------
// 4. Study Notes View
// ---------------------------------------------------------------------------

export const NotesView: React.FC<{ notes: NoteMeta[] }> = ({ notes }) => {
  const [selectedPath, setSelectedPath] = useState(notes[0]?.path || '');
  const [content, setContent] = useState('');
  const [title, setTitle] = useState('');
  const [loading, setLoading] = useState(false);
  const [noteError, setNoteError] = useState('');

  const loadNote = async (file: string) => {
    if (!file) return;
    setSelectedPath(file);
    setLoading(true);
    setNoteError('');
    try {
      const res = await fetch(`/api/notes?file=${encodeURIComponent(file)}`);
      const data = await res.json();
      if (res.ok && data.ok && data.note) {
        setContent(data.note.content);
        setTitle(data.note.title);
      } else {
        setNoteError(data.error || 'Could not load study note.');
      }
    } catch {
      setNoteError('Network error loading study note.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (notes.length > 0 && !content) {
      void loadNote(notes[0].path);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notes]);

  return (
    <div className="max-w-5xl mx-auto w-full px-4 sm:px-6 py-5 space-y-4">
      <div>
        <h1 className="text-xl font-bold bg-gradient-to-r from-cyan-600 to-blue-600 bg-clip-text text-transparent">
          Curated Study Notes
        </h1>
        <p className="text-xs text-slate-600 mt-0.5">Formula sheets and worked examples grounded in the AptitudeIQ syllabus.</p>
      </div>

      {/* Mobile selector */}
      <div className="lg:hidden">
        <select
          aria-label="Choose a study note"
          value={selectedPath}
          onChange={(e) => void loadNote(e.target.value)}
          className="w-full min-h-[46px] px-3.5 rounded-xl border border-slate-200 bg-white text-sm font-medium text-slate-900"
        >
          {notes.map((n) => (
            <option key={n.path} value={n.path}>
              {n.subject} — {n.title}
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[260px_1fr] gap-4 items-start">
        <div className="hidden lg:flex flex-col bg-white border border-slate-200 rounded-2xl p-2.5 max-h-[72vh] overflow-y-auto space-y-1">
          {notes.map((n) => (
            <button
              key={n.path}
              type="button"
              onClick={() => void loadNote(n.path)}
              className={`min-h-[44px] w-full text-left px-3 py-2 rounded-xl text-xs transition-colors ${
                selectedPath === n.path
                  ? 'bg-blue-50 text-blue-700 font-semibold'
                  : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
              }`}
            >
              <div className="truncate">{n.title}</div>
              <div className="text-[11px] text-slate-400 truncate">{n.subject}</div>
            </button>
          ))}
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 min-h-[340px]">
          {noteError && (
            <div className="mb-3 p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">{noteError}</div>
          )}
          {loading ? (
            <div className="text-sm text-slate-500">Loading note...</div>
          ) : (
            <div className="space-y-3">
              {title && <h2 className="text-lg font-semibold text-slate-900">{title}</h2>}
              <MarkdownText content={content || 'Select a topic note to read formulas and examples.'} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
