export type AnalysisType = 'profile' | 'repository';

export type AnalysisStage =
  | 'INITIALIZING'
  | 'FETCHING_REPOSITORIES'
  | 'FILTERING_REPOSITORIES'
  | 'INSPECTING_SOURCE'
  | 'ANALYZING_CODE'
  | 'EVALUATING_PROJECTS'
  | 'RANKING_PROJECTS'
  | 'GENERATING_REPORT'
  | 'COMPLETED'
  | 'FAILED';

export interface LanguageBreakdown {
  name: string;
  percentage: number;
  color: string;
  bytes_count?: number;
}

export interface TechnologyCategory {
  category: string;
  items: string[];
}

export interface EvaluationCriterion {
  id: string;
  name: string;
  weight: number;
  score: number;
  max_score: number;
  rating_label: string;
  description: string;
  findings: string[];
  confidence?: string;
  deduction_applied?: number;
  deduction_details?: {
    rule_id: string;
    title: string;
    severity: string;
    count: number;
    applied_deduction: number;
  }[];
}

export interface SecurityFinding {
  severity: 'critical' | 'high' | 'medium' | 'low' | string;
  category: string;
  file_path: string;
  line_number?: number;
  explanation: string;
  remediation: string;
  evidence_snippet?: string;
}

export interface CodeComplexityMetrics {
  cyclomatic_complexity_avg?: number;
  cyclomatic_complexity_average?: number;
  maintainability_index?: number;
  total_functions?: number;
  total_classes?: number;
  function_count?: number;
  class_count?: number;
  type_hint_ratio?: number;
  docstring_coverage?: number;
  try_except_blocks?: number;
  max_function_length_statements?: number;
  high_complexity_functions_count?: number;
  notes?: string;
}

export interface EvidenceFileRef {
  path: string;
  category: string;
  line_count: number;
  relevance: string;
}

export interface ExcludedRepositoryInfo {
  name: string;
  reason: string;
}

export interface UserProfileInfo {
  username: string;
  name?: string;
  avatar_url?: string;
  bio?: string;
  public_repos_count?: number;
  followers?: number;
  html_url?: string;
}

export interface DetailedProjectAnalysis {
  id: string;
  name: string;
  display_name: string;
  description: string;
  repo_url: string;
  overall_score: number;
  rank: number;
  summary: string;
  stars: number;
  forks: number;
  primary_language: string;
  updated_at: string;
  problem_solved: string;
  key_features: string[];
  architecture_notes: string;
  tech_stack: TechnologyCategory[];
  language_breakdown: LanguageBreakdown[];
  criteria_breakdown: EvaluationCriterion[];
  strengths: string[];
  weaknesses: string[];
  recommendations: string[];

  // Phase 2 Fields
  confidence_score?: number;
  confidence_label?: string;
  complexity_metrics?: CodeComplexityMetrics;
  security_findings?: SecurityFinding[];
  evidence_files?: EvidenceFileRef[];
  is_fork?: boolean;
  default_branch?: string;
  ranking_rationale?: string;
  commit_sha?: string;
}

export interface AnalysisResponse {
  is_demo: boolean;
  target_type: AnalysisType;
  target_identifier: string;
  total_repositories_found: number;
  analyzed_projects: DetailedProjectAnalysis[];
  evaluation_date: string;
  disclaimer: string;

  // Phase 2 Fields
  analysis_id?: string;
  status?: AnalysisStage;
  user_profile?: UserProfileInfo;
  excluded_repositories?: ExcludedRepositoryInfo[];
  comparison_summary?: string;

  // Part 1 Intelligence Engine Fields
  branch?: string;
  commit_sha?: string;
  analyzer_version?: string;
  rubric_version?: string;
  ruleset_version?: string;
  findings_summary?: {
    total: number;
    by_severity: Record<string, number>;
    by_pillar: Record<string, number>;
  };
  architecture_summary?: Record<string, unknown>;
}

export interface AnalysisJobStatus {
  analysis_id: string;
  stage: AnalysisStage;
  progress_percent: number;
  message: string;
  error?: string;
  created_at: string;
  updated_at: string;
}

export interface AnalysisErrorResponse {
  detail: string;
  code: string;
  hint?: string;
}

export interface HealthResponse {
  status: string;
  application: string;
  version: string;
  environment: string;
  demo_mode: boolean;
  github_auth_configured?: boolean;
}

// Phase 3 Additions: Authentication & Evaluation History

export type UserRole = 'FACULTY' | 'ADMIN' | 'REVIEWER' | 'STUDENT';

export interface User {
  id: string;
  email: string;
  full_name: string;
  department: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface EvaluatedProjectSummary {
  id: string;
  name: string;
  display_name: string;
  rank: number;
  overall_score: number;
  primary_language: string;
  confidence_label: string;
}

export interface ReviewNote {
  id: string;
  reviewer_name: string;
  reviewer_department: string;
  overall_comment: string;
  accreditation_verdict: string;
  manual_score_override?: number;
  created_at: string;
}

export interface EvaluationSummary {
  id: string;
  target_type: string;
  target_identifier: string;
  is_demo: boolean;
  methodology_version: string;
  total_repositories_found: number;
  overall_score: number;
  evaluation_date: string;
  created_by_name?: string;
  top_projects: EvaluatedProjectSummary[];
  review_count: number;
  latest_verdict?: string;
}

export interface EvaluationStats {
  total_evaluations: number;
  average_score: number;
  high_confidence_count: number;
  top_languages: { language: string; count: number }[];
  recent_reviews_count: number;
}

export interface AuditRecord {
  id: string;
  action: string;
  details?: Record<string, unknown>;
  ip_address?: string;
  created_at: string;
  user_email?: string;
}

// ==========================================
// Part 1: Findings, Architecture & Comparison
// ==========================================

export type FindingSeverity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'INFO';
export type FindingConfidence = 'HIGH' | 'MEDIUM' | 'LOW';
export type FindingStatus = 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED' | 'ACCEPTED_RISK';

export interface FindingRule {
  rule_id: string;
  title: string;
  description: string;
  category: string;
  pillar: string;
  default_severity: FindingSeverity;
  default_confidence: FindingConfidence;
  ruleset_version: string;
}

export interface AnalysisFinding {
  id: string;
  analysis_id: string;
  project_id?: string;
  repository_name?: string;
  rule_id: string;
  title: string;
  description: string;
  category: string;
  pillar: string;
  severity: FindingSeverity;
  confidence: FindingConfidence;
  file_path?: string;
  start_line?: number;
  end_line?: number;
  symbol_name?: string;
  evidence_summary: string;
  redacted_excerpt?: string;
  recommendation: string;
  remediation_guidance: string;
  status: FindingStatus;
  fingerprint: string;
  metadata_json?: Record<string, unknown>;
  source_url?: string;
  created_at: string;
}

export interface FindingsSummary {
  total: number;
  by_severity: Record<string, number>;
  by_pillar: Record<string, number>;
  by_status: Record<string, number>;
}

export interface FindingsListResponse {
  analysis_id: string;
  items: AnalysisFinding[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  summary: FindingsSummary;
  ruleset_version?: string;
}

export type ArchNodeType =
  | 'PROJECT'
  | 'DIRECTORY'
  | 'FILE'
  | 'MODULE'
  | 'CLASS'
  | 'FUNCTION'
  | 'API_ROUTE'
  | 'DATABASE_MODEL'
  | 'EXTERNAL_PACKAGE';

export interface ArchitectureNode {
  id: string;
  type: ArchNodeType;
  label: string;
  file_path?: string;
  language?: string;
  start_line?: number;
  end_line?: number;
  metadata: Record<string, unknown>;
  source_url?: string;
  finding_count: number;
}

export interface ArchitectureEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  confidence: string;
  relationship_origin: string;
  metadata: Record<string, unknown>;
}

export interface ArchitectureGraphStats {
  total_nodes?: number;
  total_edges?: number;
  raw_nodes?: number;
  raw_edges?: number;
  visible_nodes?: number;
  visible_edges?: number;
  truncated?: boolean;
  node_counts?: Record<string, number>;
  edge_counts?: Record<string, number>;
  available_layers?: string[];
  languages_parsed?: string[];
  is_demo_illustrative?: boolean;
}

export interface ArchitectureGraphResponse {
  analysis_id: string;
  repository_name: string;
  default_branch: string;
  commit_sha?: string;
  analyzer_version: string;
  layer: string;
  nodes: ArchitectureNode[];
  edges: ArchitectureEdge[];
  stats: ArchitectureGraphStats;
  available_repositories: string[];
}

export interface ArchitectureNodeDetail {
  analysis_id: string;
  repository_name: string;
  node: ArchitectureNode;
  imports: ArchitectureNode[];
  dependents: ArchitectureNode[];
  related_nodes: ArchitectureNode[];
  edges: ArchitectureEdge[];
  findings: AnalysisFinding[];
}

export interface SnapshotMetadata {
  analysis_id: string;
  target_type: string;
  target_identifier: string;
  is_demo: boolean;
  branch?: string;
  commit_sha?: string;
  analyzer_version: string;
  rubric_version: string;
  ruleset_version: string;
  overall_score: number;
  total_repositories_found: number;
  evaluation_date: string;
  job_status: string;
  finding_count: number;
  architecture_summary?: Record<string, unknown>;
}

export interface PillarDelta {
  pillar_id: string;
  name: string;
  weight: number;
  previous_score?: number;
  latest_score?: number;
  delta?: number;
  trend: 'IMPROVED' | 'REGRESSED' | 'UNCHANGED' | 'UNAVAILABLE';
}

export interface FindingDiffItem {
  fingerprint: string;
  change_type: 'NEW' | 'RESOLVED' | 'PERSISTENT' | 'SEVERITY_CHANGED' | 'UNVERIFIABLE';
  rule_id: string;
  title: string;
  pillar: string;
  category: string;
  file_path?: string;
  start_line?: number;
  previous_severity?: string;
  latest_severity?: string;
  confidence: string;
  evidence_summary: string;
  finding_id?: string;
  analysis_id?: string;
}

export interface ArchitectureDiff {
  added_files: string[];
  removed_files: string[];
  added_symbols: string[];
  removed_symbols: string[];
  added_dependencies: { source: string; type: string; target: string }[];
  removed_dependencies: { source: string; type: string; target: string }[];
  summary: Record<string, number>;
}

export interface AnalysisComparisonResponse {
  from_snapshot: SnapshotMetadata;
  to_snapshot: SnapshotMetadata;
  same_repository: boolean;
  score_comparison_compatible: boolean;
  compatibility_warnings: string[];
  overall_score_previous: number;
  overall_score_latest: number;
  overall_score_delta?: number;
  overall_trend: 'IMPROVED' | 'REGRESSED' | 'UNCHANGED' | 'UNAVAILABLE';
  pillar_deltas: PillarDelta[];
  findings_summary: Record<string, number>;
  new_findings: FindingDiffItem[];
  resolved_findings: FindingDiffItem[];
  persistent_findings: FindingDiffItem[];
  severity_changed_findings: FindingDiffItem[];
  unverifiable_findings: FindingDiffItem[];
  architecture_diff: ArchitectureDiff;
  metadata_changes: Record<string, { from?: string; to?: string }>;
}

// ==========================================
// Part 2: Planner, AI Mentor & Dependencies
// ==========================================

export type TaskStatus = 'TODO' | 'IN_PROGRESS' | 'BLOCKED' | 'COMPLETED' | 'VERIFIED' | 'REOPENED' | 'WONT_FIX';
export type TaskPriority = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';

export interface ImprovementTaskItem {
  id: string;
  plan_id: string;
  analysis_id: string;
  repository_name: string;
  title: string;
  description: string;
  problem_explanation: string;
  proposed_solution: string;
  affected_files: string[];
  source_references: { finding_id?: string; rule_id: string; file_path?: string; start_line?: number; severity: string; fingerprint: string }[];
  priority: TaskPriority;
  priority_score: number;
  priority_reasoning: string;
  complexity: string;
  category: string;
  prerequisites: string[];
  steps: string[];
  acceptance_criteria: string[];
  verification_instructions: string;
  status: TaskStatus;
  user_edited: boolean;
  user_notes?: string;
  position: number;
  linked_finding_count: number;
  activities: { id: string; action: string; details: Record<string, unknown>; created_at: string }[];
  verifications: { id: string; verified_against_analysis_id: string; outcome: string; details: Record<string, unknown>; created_at: string }[];
  created_at: string;
  updated_at: string;
}

export interface ImprovementPlan {
  id: string;
  analysis_id: string;
  repository_name: string;
  title: string;
  strategy: string;
  description?: string;
  created_at: string;
  updated_at: string;
  progress: {
    total_tasks: number;
    by_status: Record<string, number>;
    by_priority: Record<string, number>;
    by_complexity: Record<string, number>;
    completion_percent: number;
    verified_percent: number;
    critical_and_high_count: number;
  };
  tasks: ImprovementTaskItem[];
}

export interface MentorStatus {
  provider: string;
  model: string;
  configured: boolean;
  privacy_note: string;
  read_only: boolean;
}

export interface MentorCitation {
  file_path: string;
  start_line?: number;
  end_line?: number;
  symbol_name?: string;
  relevance?: string;
  origin?: string;
  source_url?: string;
}

export interface MentorMessage {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  citations: MentorCitation[];
  provider_used?: string;
  status: string;
  created_at: string;
}

export interface MentorConversation {
  id: string;
  analysis_id: string;
  repository_name: string;
  commit_sha?: string;
  title: string;
  ai_provider: string;
  created_at: string;
  updated_at: string;
  messages?: MentorMessage[];
}

export interface DependencyAdvisoryItem {
  id: string;
  advisory_id: string;
  cve_id?: string;
  ghsa_id?: string;
  severity: string;
  cvss_score?: number;
  summary: string;
  fixed_version?: string;
  match_status: string;
  reachability_note: string;
  source: string;
  references: { type?: string; url?: string }[];
  package_name?: string;
  ecosystem?: string;
  resolved_version?: string;
}

export interface DependencyItem {
  id: string;
  package_name: string;
  ecosystem: string;
  declared_version?: string;
  resolved_version?: string;
  version_range?: string;
  is_direct: boolean;
  source_manifest?: string;
  lockfile_source?: string;
  purl?: string;
  license_spdx?: string;
  license_name?: string;
  license_source?: string;
  license_risk: string;
  latest_version?: string;
  update_type: string;
  extraction_confidence: string;
  last_checked_at?: string;
  vulnerabilities: DependencyAdvisoryItem[];
}

export interface DependencyScanSummary {
  snapshot_id: string;
  analysis_id: string;
  repository_name: string;
  scan_status: 'PENDING' | 'COMPLETED' | 'INCOMPLETE' | 'UNAVAILABLE' | 'NO_MANIFESTS' | string;
  error_message?: string;
  manifests_detected: string[];
  lockfiles_detected: string[];
  total_count: number;
  direct_count: number;
  transitive_count: number;
  outdated_count: number;
  unknown_version_count: number;
  vuln_counts: Record<string, number>;
  license_summary: {
    by_spdx?: Record<string, number>;
    by_risk?: Record<string, number>;
    disclaimer?: string;
  };
  last_checked_at: string;
  items?: DependencyItem[];
}

// ==========================================
// Part 3 — Hackathons, PR Quality Gate & Shareable Reports
// ==========================================

export interface JudgingCriterion {
  criterion_id: string;
  name: string;
  description: string;
  max_score: number;
  weight: number;
  guidance: string;
  required: boolean;
  sort_order: number;
}

export interface HackathonSummary {
  id: string;
  name: string;
  description: string;
  theme?: string;
  problem_statement?: string;
  organizer_user_id?: string;
  start_date: string;
  end_date: string;
  submission_start?: string;
  submission_deadline: string;
  evaluation_start?: string;
  evaluation_deadline?: string;
  publication_date?: string;
  status: string;
  is_public: boolean;
  max_team_size: number;
  allow_multi_team: boolean;
  blind_judging: boolean;
  rubric_version: string;
  rubric_json: JudgingCriterion[];
  created_at?: string;
}

export interface SubmissionScores {
  human_score?: number | null;
  technical_score?: number | null;
  composite_score?: number | null;
  composite_enabled: boolean;
  criterion_averages: Record<string, number>;
  assigned_reviewers: number;
  finalized_reviews: number;
  draft_reviews: number;
  aggregation_method: string;
  is_provisional: boolean;
  status_label: string;
}

export interface HackathonSubmission {
  id: string;
  hackathon_id: string;
  team_id?: string | null;
  team_name: string;
  blind_masked: boolean;
  project_name: string;
  short_description: string;
  tech_stack: string[];
  github_url: string;
  live_demo_url?: string;
  presentation_url?: string;
  video_url?: string;
  current_version: number;
  status: string;
  latest_analysis_id?: string;
  latest_commit_sha?: string;
  latest_branch?: string;
  technical_rubric_version?: string;
  scores: SubmissionScores;
  created_at?: string;
}

export interface LeaderboardEntry {
  rank: number;
  is_tied: boolean;
  submission_id: string;
  project_name: string;
  team_name: string;
  github_url: string;
  commit_sha?: string;
  human_score?: number | null;
  technical_score?: number | null;
  composite_score?: number | null;
  ranking_score?: number | null;
  is_provisional: boolean;
  status_label: string;
  finalized_reviews: number;
  assigned_reviewers: number;
}

export interface QualityGatePolicy {
  id?: string | null;
  scope: 'PLATFORM' | 'REPOSITORY' | string;
  repository_full_name?: string | null;
  min_score: number;
  max_new_high_findings: number;
  block_new_critical: boolean;
  max_security_regression: number;
  mode: 'PASS' | 'WARNING' | 'BLOCKING' | string;
  require_completed_analysis: boolean;
  updated_at?: string;
}

export interface PullRequestSummary {
  id: string;
  repository_full_name: string;
  pr_number: number;
  title: string;
  author_login?: string;
  base_branch: string;
  base_sha: string;
  head_branch: string;
  head_sha: string;
  is_fork: boolean;
  pr_state: string;
  latest_gate_status: 'PASS' | 'WARNING' | 'FAIL' | 'ERROR' | 'PENDING' | string;
  latest_analysis_id?: string;
  updated_at?: string;
}

export interface PullRequestAnalysisItem {
  id: string;
  base_sha: string;
  head_sha: string;
  gate_outcome: string;
  policy_snapshot: QualityGatePolicy;
  summary: Record<string, unknown> & { reasons?: string[] };
  check_run_id?: number;
  is_stale: boolean;
  created_at?: string;
}

export interface PullRequestDetail extends PullRequestSummary {
  analyses: PullRequestAnalysisItem[];
}

export interface ShareableReportMeta {
  id: string;
  token_prefix: string;
  analysis_id: string;
  title: string;
  visibility: string;
  visible_sections: Record<string, boolean>;
  include_reviewer_comments: boolean;
  commit_sha?: string;
  rubric_version: string;
  report_version: number;
  status: 'ACTIVE' | 'REVOKED' | 'EXPIRED' | string;
  expires_at?: string | null;
  revoked_at?: string | null;
  access_count: number;
  share_token?: string;
  share_url?: string;
  created_at?: string;
}

export interface PublicSharedReportData {
  title: string;
  report_version: number;
  rubric_version: string;
  analyzer_version: string;
  commit_sha?: string;
  branch?: string;
  evaluation_date?: string;
  is_demo: boolean;
  visible_sections: Record<string, boolean>;
  expires_at?: string | null;
  overview?: {
    target_type: string;
    target_identifier: string;
    total_repositories_found: number;
    overall_score: number;
    disclaimer?: string;
  };
  projects?: Array<{
    name: string;
    repo_url: string;
    rank: number;
    overall_score: number;
    primary_language: string;
    description?: string;
    summary?: string;
    stars?: number;
    forks?: number;
    confidence_label?: string;
    strengths?: string[];
    weaknesses?: string[];
    criteria_breakdown?: Array<{ name: string; score: number; weight: number }>;
    tech_stack?: Array<{ name: string; category?: string }>;
    language_breakdown?: Array<{ language: string; percentage: number }>;
    recommendations?: string[];
  }>;
  findings?: Array<{
    rule_id: string;
    title: string;
    category: string;
    pillar: string;
    severity: string;
    confidence: string;
    file_path?: string;
    start_line?: number;
    evidence_summary: string;
    recommendation: string;
  }>;
  architecture_summary?: Record<string, unknown>;
  reviewer_comments?: Array<{
    verdict: string;
    comment: string;
    created_at?: string;
  }>;
}
