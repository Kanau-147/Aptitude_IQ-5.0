export type WorkspaceView = 'tutor' | 'practice' | 'exam' | 'progress' | 'notes';
export type SolveMode = 'direct' | 'socratic' | 'multipath';

export interface UserAccount {
  id: number;
  student_id: string;
  email: string;
  display_name: string;
  terms_version: string;
  accepted_terms_at: string;
}

export interface CitationItem {
  source: string;
  title: string;
  subject: string;
  score: number;
}

export interface LlmProviderInfo {
  id: string;
  label: string;
  configured: boolean;
  active_model: string;
  models: string[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  mode?: SolveMode;
  provider?: string;
  provider_label?: string;
  model?: string;
  failover_used?: boolean;
  failover_notice?: string;
  citations?: CitationItem[];
  imagePreview?: string;
  createdAt: string;
}

export interface ChatSession {
  id: string;
  title: string;
  mode: SolveMode;
  messages: ChatMessage[];
  updated_at: string;
}

export interface TopicStat {
  subject: string;
  topic: string;
  attempts: number;
  correct: number;
  accuracy_pct: number;
  mastery_score: number;
}

export interface ExamHistoryItem {
  id: string;
  subject_filter: string;
  score: number;
  total: number;
  accuracy_pct: number;
  duration_minutes: number;
  submitted_at: string;
}

export interface MistakeRecord {
  question_id: string;
  subject: string;
  topic: string;
  difficulty: string;
  selected_answer: string;
  correct_answer: string;
  created_at: string;
}

export interface DashboardSummary {
  total_attempts: number;
  correct_attempts: number;
  accuracy_pct: number;
  readiness_score: number;
  topics_practiced: number;
  topic_stats: TopicStat[];
  weak_topics: TopicStat[];
  recent_exams: ExamHistoryItem[];
  recent_mistakes: MistakeRecord[];
}

export interface NoteMeta {
  path: string;
  folder: string;
  subject: string;
  title: string;
}

export interface PracticeQuestionItem {
  id: string;
  subject: string;
  topic: string;
  subtopic: string;
  difficulty: string;
  question_type: string;
  options: string[];
  question: string;
  hint: string;
}

export interface ExamQuestionItem {
  index: number;
  id: string;
  subject: string;
  topic: string;
  difficulty: string;
  question_type: string;
  options: string[];
  question: string;
}
