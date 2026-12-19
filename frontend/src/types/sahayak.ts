export type AssistantLanguage = 'te' | 'en' | 'hi';

export type FindingConsumerStatus =
  | 'Appears Correct'
  | 'Potential Issue'
  | 'Not Detected'
  | 'Unreadable'
  | 'Evidence Insufficient'
  | 'Not Applicable';

export interface SahayakCitation {
  source_title: string;
  rule_id?: string | null;
  rule_number?: string | null;
  notification_number?: string | null;
  page_ref?: string | null;
  effective_date?: string | null;
  verification_status?: string | null;
  source_url?: string | null;
  snippet?: string | null;
}

export interface SahayakDeclarationFinding {
  field_key: string;
  field_label: string;
  detected_value?: string | null;
  status: FindingConsumerStatus;
  rule_reference?: string | null;
  verification_status?: string | null;
  explanation: string;
  side?: string | null;
  confidence?: number | null;
}

export interface SahayakProductAnalysisSummary {
  product_name?: string | null;
  category: string;
  uploaded_sides: string[];
  missing_recommended_sides: string[];
  needs_more_images: boolean;
  follow_up_image_prompt?: string | null;
  overall_summary: string;
  recommended_guidance?: string | null;
  quality_warnings: string[];
  conflicts: string[];
  findings: SahayakDeclarationFinding[];
}

export interface SahayakAttachment {
  image_id: string;
  side: 'front' | 'back' | 'side';
  filename: string;
  url: string;
  quality_status: string;
  blur_score: number;
  brightness: number;
  contrast: number;
  warnings: string[];
}

export interface SahayakMessage {
  message_id: string;
  client_request_id?: string | null;
  role: 'user' | 'assistant';
  content: string;
  language: AssistantLanguage;
  detected_input_language?: AssistantLanguage | null;
  created_at: string;
  citations: SahayakCitation[];
  attachments: SahayakAttachment[];
  product_analysis?: SahayakProductAnalysisSummary | null;
  is_out_of_domain?: boolean;
  generation_mode?: 'cloud_llm' | 'local_fallback';
  generation_latency_ms?: number | null;
}

export interface SahayakConversationSummary {
  chat_id: string;
  title: string;
  language: AssistantLanguage;
  message_count: number;
  has_images: boolean;
  last_message_preview: string;
  created_at: string;
  updated_at: string;
}

export interface SahayakConversationDetail {
  chat_id: string;
  title: string;
  language: AssistantLanguage;
  messages: SahayakMessage[];
  active_attachments: SahayakAttachment[];
  latest_product_analysis?: SahayakProductAnalysisSummary | null;
  context_meta: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface SahayakTurnResponse extends SahayakConversationDetail {
  latest_user_message: SahayakMessage;
  latest_assistant_message: SahayakMessage;
}
