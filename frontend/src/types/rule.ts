export type UserRole = 'admin' | 'inspector' | 'reviewer' | 'consumer' | 'viewer';
export type AssistantLanguage = 'te' | 'en' | 'hi';

export type VerificationStatus =
  | 'PENDING_LEGAL_REVIEW'
  | 'LEGALLY_VERIFIED'
  | 'SUPERSEDED'
  | 'NOT_YET_EFFECTIVE'
  | 'MANUAL_LEGAL_REVIEW';

export type RequirementType = 'STATUTORY' | 'OPTIONAL_PERMISSIBLE' | 'EXEMPTION_SCOPE';

export interface UserPublic {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  department?: string | null;
  is_active: boolean;
  preferred_language?: AssistantLanguage | null;
  voice_output_enabled?: boolean;
  created_at: string;
  last_login_at?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: UserPublic;
}

export interface SystemSettings {
  allow_self_registration: boolean;
  self_registration_role: UserRole;
  max_image_size_mb: number;
  ocr_low_confidence_threshold: number;
  session_expire_minutes: number;
}

export interface AuditLogEntry {
  actor_email: string;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown>;
  timestamp: string;
}

export interface AmendmentHistoryItem {
  notification_number: string;
  publication_date: string;
  effective_date: string;
  source_document_name: string;
  source_page_number: string;
  summary: string;
}

export interface ValidationCondition {
  mode: string;
  statutory: boolean;
  logic: string;
}

export interface LegalRule {
  rule_id: string;
  rule_number_subrule: string;
  rule_title: string;
  requirement_type: RequirementType;
  legal_requirement: string;
  applicable_product_category: string[];
  excluded_categories: string[];
  required_declaration: string;
  validation_condition: ValidationCondition;
  effective_from_date: string;
  effective_until_date: string | null;
  official_source_url: string;
  source_document_name: string;
  source_page_number: string;
  notification_number: string | null;
  publication_date: string | null;
  verification_status: VerificationStatus;
  is_active: boolean;
  amendment_history: AmendmentHistoryItem[];
  version: number;
  currently_effective: boolean;
  updated_at: string;
  updated_by: string;
}

export interface RuleVersionRecord {
  rule_id: string;
  version: number;
  rule_snapshot: Record<string, unknown>;
  change_reason: string;
  changed_by: string;
  changed_at: string;
}

export interface RuleSetSnapshotSummary {
  snapshot_id: string;
  created_at: string;
  created_by: string;
  reason: string;
  rule_count: number;
  rule_versions: Record<string, number>;
}

export interface SourceDocument {
  local_filename: string;
  file_size_bytes: number;
  sha256: string;
  official_source_url: string;
  document_title: string;
  notification_number: string;
  publication_date: string;
  effective_date: string;
  legal_status: string;
  pages: number;
}
