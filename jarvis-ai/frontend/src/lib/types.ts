export type NavView =
  | "chat"
  | "dashboard"
  | "research"
  | "coding"
  | "jarvis"
  | "agents"
  | "image-studio"
  | "video-studio"
  | "voice"
  | "projects"
  | "knowledge"
  | "tasks"
  | "calendar"
  | "notes"
  | "integrations"
  | "settings";

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  plan: string;
  preferred_language: "en" | "hi" | "hinglish";
  theme: "dark" | "light";
  voice_speed: number;
  voice_volume: number;
  voice_name: string;
}

export interface ProviderStatus {
  provider: string;
  display_name: string;
  category: string;
  requires_key: boolean;
  configured: boolean;
  key_preview: string;
  base_url: string;
  default_model: string;
  enabled: boolean;
  priority: number;
  models: string[];
  setup_hint: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  mode: string;
  provider: string;
  model: string;
  pinned: boolean;
  updated_at: string | null;
}

export interface Citation {
  index: number;
  type: "web" | "document";
  title: string;
  url?: string;
  section?: string;
  snippet?: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  reasoning?: string;
  provider?: string;
  model?: string;
  prompt_tokens?: number;
  completion_tokens?: number;
  citations?: Citation[];
  attachments?: { name: string; size?: number; type?: string }[];
  created_at?: string | null;
}

export interface TaskItem {
  id: string;
  title: string;
  description?: string;
  due_time: string;
  due_date: string;
  priority: string;
  completed: boolean;
  focus_minutes: number;
}

export interface ProductivitySummary {
  tasks_completed: number;
  tasks_total: number;
  focus_hours: number;
  goals_achieved_percent: number;
  weekly: { day: string; date: string; tasks: number; focus_hours: number }[];
}

export interface IntegrationItem {
  id: string;
  slug: string;
  name: string;
  category: string;
  auth_type: string;
  fields: string[];
  setup_hint: string;
  docs_url: string;
  connected: boolean;
  account_label: string;
  has_credentials: boolean;
  last_checked_at: string | null;
}

export interface ProjectItem {
  id: string;
  name: string;
  description: string;
  path: string;
  tech_stack: string;
  status: string;
  dev_server_url: string;
  execution_log: { ts: string; step: string; detail: string; status: string }[];
}

export interface KnowledgeBaseItem {
  id: string;
  name: string;
  description: string;
  document_count: number;
  documents: {
    id: string;
    filename: string;
    file_type: string;
    file_size: number;
    chunk_count: number;
    summary: string;
    embedding_mode: string;
  }[];
}

export interface ApprovalItem {
  id: string;
  action_type: string;
  title: string;
  details: Record<string, unknown>;
  status: string;
  result: Record<string, unknown>;
  created_at: string | null;
}
