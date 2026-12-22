import axios, { AxiosError } from 'axios';
import {
  AnalysisResponse,
  HealthResponse,
  AnalysisErrorResponse,
  AnalysisJobStatus,
  TokenResponse,
  User,
  EvaluationSummary,
  EvaluationStats,
  ReviewNote,
  AnalysisFinding,
  FindingsListResponse,
  FindingRule,
  FindingStatus,
  ArchitectureGraphResponse,
  ArchitectureNode,
  ArchitectureNodeDetail,
  SnapshotMetadata,
  AnalysisComparisonResponse,
  ImprovementPlan,
  ImprovementTaskItem,
  TaskStatus,
  MentorStatus,
  MentorConversation,
  MentorMessage,
  DependencyScanSummary,
} from '../types';

const RAW_API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
export const API_BASE_URL = RAW_API_BASE_URL.replace(/\/+$/, '');

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

// Attach JWT token to all outbound requests if authenticated
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('reposcope_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export class ApiError extends Error {
  code: string;
  hint?: string;
  statusCode?: number;

  constructor(message: string, code: string = 'UNKNOWN_ERROR', hint?: string, statusCode?: number) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.hint = hint;
    this.statusCode = statusCode;
  }
}

export const checkHealth = async (): Promise<HealthResponse> => {
  try {
    const response = await apiClient.get<HealthResponse>('/api/v1/health');
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<AnalysisErrorResponse>;
      const detail = axiosErr.response?.data?.detail || axiosErr.message || 'Health check failed';
      throw new ApiError(detail, 'HEALTH_CHECK_FAILED', undefined, axiosErr.response?.status);
    }
    throw new ApiError('Unable to connect to RepoScope backend service.');
  }
};

export const analyzeTarget = async (
  githubUrl: string,
  demoMode?: boolean,
  sync: boolean = false
): Promise<AnalysisResponse> => {
  try {
    const payload: { github_url: string; demo_mode?: boolean } = {
      github_url: githubUrl.trim(),
    };
    if (demoMode !== undefined) {
      payload.demo_mode = demoMode;
    }

    const response = await apiClient.post<AnalysisResponse>(
      `/api/v1/analysis?sync=${sync}`,
      payload
    );
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<AnalysisErrorResponse>;
      if (!axiosErr.response) {
        throw new ApiError(
          'Unable to reach RepoScope backend. Please ensure the Python FastAPI backend is running on ' + API_BASE_URL,
          'NETWORK_ERROR'
        );
      }
      const data = axiosErr.response.data;
      const detail = typeof data?.detail === 'string' ? data.detail : 'Analysis request failed';
      throw new ApiError(
        detail,
        data?.code || `HTTP_${axiosErr.response.status}`,
        data?.hint,
        axiosErr.response.status
      );
    }
    throw new ApiError('An unexpected client error occurred while analyzing target.');
  }
};

export const getAnalysisStatus = async (analysisId: string): Promise<AnalysisJobStatus> => {
  try {
    const response = await apiClient.get<AnalysisJobStatus>(`/api/v1/analysis/${analysisId}/status`);
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<AnalysisErrorResponse>;
      const detail = axiosErr.response?.data?.detail || 'Failed to retrieve job status';
      throw new ApiError(detail, 'STATUS_CHECK_FAILED', undefined, axiosErr.response?.status);
    }
    throw new ApiError('Failed to retrieve job status.');
  }
};

export const getAnalysisResult = async (analysisId: string): Promise<AnalysisResponse> => {
  try {
    const response = await apiClient.get<AnalysisResponse>(`/api/v1/analysis/${analysisId}`);
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<AnalysisErrorResponse>;
      const detail = axiosErr.response?.data?.detail || 'Failed to retrieve analysis result';
      throw new ApiError(detail, 'RESULT_FETCH_FAILED', undefined, axiosErr.response?.status);
    }
    throw new ApiError('Failed to retrieve analysis result.');
  }
};

export const pollAnalysisJob = async (
  analysisId: string,
  onProgress?: (status: AnalysisJobStatus) => void,
  maxAttempts: number = 60,
  intervalMs: number = 1000
): Promise<AnalysisResponse> => {
  let attempts = 0;

  while (attempts < maxAttempts) {
    const jobStatus = await getAnalysisStatus(analysisId);
    if (onProgress) {
      onProgress(jobStatus);
    }

    if (jobStatus.stage === 'COMPLETED') {
      return await getAnalysisResult(analysisId);
    }

    if (jobStatus.stage === 'FAILED') {
      throw new ApiError(jobStatus.error || 'Analysis job failed.', 'JOB_FAILED');
    }

    await new Promise((resolve) => setTimeout(resolve, intervalMs));
    attempts++;
  }

  throw new ApiError('Analysis timed out. Please try again or inspect smaller repositories.', 'TIMEOUT');
};

// ==========================================
// Authentication APIs (Phase 3)
// ==========================================

export const loginUser = async (email: string, password: string): Promise<TokenResponse> => {
  try {
    const response = await apiClient.post<TokenResponse>('/api/v1/auth/login', { email, password });
    localStorage.setItem('reposcope_token', response.data.access_token);
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Login failed', 'AUTH_ERROR');
    }
    throw new ApiError('Authentication failed.');
  }
};

export const registerUser = async (
  email: string,
  password: string,
  fullName: string,
  department: string,
  role: string = 'FACULTY'
): Promise<TokenResponse> => {
  try {
    const response = await apiClient.post<TokenResponse>('/api/v1/auth/register', {
      email,
      password,
      full_name: fullName,
      department,
      role,
    });
    localStorage.setItem('reposcope_token', response.data.access_token);
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Registration failed', 'AUTH_ERROR');
    }
    throw new ApiError('Registration failed.');
  }
};

export const getCurrentUser = async (): Promise<User> => {
  try {
    const response = await apiClient.get<User>('/api/v1/auth/me');
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Session expired', 'UNAUTHORIZED');
    }
    throw new ApiError('Unable to fetch user profile.');
  }
};

export const logoutUser = (): void => {
  localStorage.removeItem('reposcope_token');
};

// ==========================================
// Evaluation History & PDF APIs (Phase 3)
// ==========================================

export interface EvaluationListParams {
  q?: string;
  target_type?: string;
  methodology_version?: string;
  min_score?: number;
  max_score?: number;
  page?: number;
  page_size?: number;
}

export interface EvaluationListResponse {
  items: EvaluationSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export const getEvaluations = async (params: EvaluationListParams = {}): Promise<EvaluationListResponse> => {
  try {
    const response = await apiClient.get<EvaluationListResponse>('/api/v1/evaluations', { params });
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Failed to fetch evaluation history', 'FETCH_ERROR');
    }
    throw new ApiError('Failed to fetch evaluation history.');
  }
};

export const getEvaluationStats = async (): Promise<EvaluationStats> => {
  try {
    const response = await apiClient.get<EvaluationStats>('/api/v1/evaluations/stats/summary');
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Failed to fetch evaluation stats', 'FETCH_ERROR');
    }
    throw new ApiError('Failed to fetch evaluation stats.');
  }
};

export const getEvaluationDetail = async (id: string): Promise<Record<string, unknown>> => {
  try {
    const response = await apiClient.get<Record<string, unknown>>(`/api/v1/evaluations/${id}`);
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Evaluation not found', 'NOT_FOUND');
    }
    throw new ApiError('Evaluation not found.');
  }
};

export const addReviewNote = async (
  evaluationId: string,
  comment: string,
  verdict: string,
  scoreOverride?: number
): Promise<ReviewNote> => {
  try {
    const response = await apiClient.post<ReviewNote>(`/api/v1/evaluations/${evaluationId}/reviews`, {
      overall_comment: comment,
      accreditation_verdict: verdict,
      manual_score_override: scoreOverride,
    });
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Failed to submit review note', 'REVIEW_ERROR');
    }
    throw new ApiError('Failed to submit review note.');
  }
};

export const downloadDossierPdf = async (
  idOrAnalysisId: string,
  isDirectAnalysis: boolean = false,
  filename?: string
): Promise<void> => {
  try {
    const url = isDirectAnalysis
      ? `/api/v1/analysis/${idOrAnalysisId}/pdf`
      : `/api/v1/evaluations/${idOrAnalysisId}/pdf`;

    const response = await apiClient.get(url, {
      responseType: 'blob',
    });

    const blob = new Blob([response.data], { type: 'application/pdf' });
    const downloadUrl = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = downloadUrl;
    link.download = filename || `RepoScope-Dossier-${idOrAnalysisId.slice(0, 8)}.pdf`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(downloadUrl);
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Failed to download academic PDF dossier', 'DOWNLOAD_ERROR');
    }
    throw new ApiError('Failed to download academic PDF dossier.');
  }
};

// ==========================================
// Part 1: Findings, Architecture & Comparison
// ==========================================

export interface FindingsQueryParams {
  severity?: string;
  pillar?: string;
  category?: string;
  status?: string;
  file_path?: string;
  repository?: string;
  q?: string;
  sort_by?: string;
  sort_order?: string;
  page?: number;
  page_size?: number;
}

export const getFindingRules = async (): Promise<FindingRule[]> => {
  const response = await apiClient.get<FindingRule[]>('/api/v1/findings/rules');
  return response.data;
};

export const getAnalysisFindings = async (
  analysisId: string,
  params: FindingsQueryParams = {}
): Promise<FindingsListResponse> => {
  try {
    const response = await apiClient.get<FindingsListResponse>(`/api/v1/analyses/${analysisId}/findings`, { params });
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(
        axiosErr.response?.data?.detail || 'Failed to load findings',
        'FINDINGS_ERROR',
        undefined,
        axiosErr.response?.status
      );
    }
    throw new ApiError('Failed to load findings.');
  }
};

export const getFindingDetail = async (analysisId: string, findingId: string): Promise<AnalysisFinding> => {
  try {
    const response = await apiClient.get<AnalysisFinding>(`/api/v1/analyses/${analysisId}/findings/${findingId}`);
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Finding not found', 'NOT_FOUND', undefined, axiosErr.response?.status);
    }
    throw new ApiError('Finding not found.');
  }
};

export const updateFindingStatus = async (
  analysisId: string,
  findingId: string,
  status: FindingStatus
): Promise<AnalysisFinding> => {
  try {
    const response = await apiClient.patch<AnalysisFinding>(
      `/api/v1/analyses/${analysisId}/findings/${findingId}/status`,
      { status }
    );
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(
        axiosErr.response?.data?.detail || 'Failed to update finding status',
        'STATUS_UPDATE_ERROR',
        undefined,
        axiosErr.response?.status
      );
    }
    throw new ApiError('Failed to update finding status.');
  }
};

export const getArchitectureGraph = async (
  analysisId: string,
  options: { repository?: string; layer?: string; node_types?: string; limit?: number } = {}
): Promise<ArchitectureGraphResponse> => {
  try {
    const response = await apiClient.get<ArchitectureGraphResponse>(`/api/v1/analyses/${analysisId}/architecture`, {
      params: options,
    });
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(
        axiosErr.response?.data?.detail || 'Architecture graph unavailable for this analysis.',
        'ARCHITECTURE_ERROR',
        undefined,
        axiosErr.response?.status
      );
    }
    throw new ApiError('Failed to load architecture graph.');
  }
};

export const getArchitectureNodeDetail = async (
  analysisId: string,
  nodeId: string,
  repository?: string
): Promise<ArchitectureNodeDetail> => {
  try {
    const response = await apiClient.get<ArchitectureNodeDetail>(
      `/api/v1/analyses/${analysisId}/architecture/nodes/${encodeURIComponent(nodeId)}`,
      { params: repository ? { repository } : undefined }
    );
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(
        axiosErr.response?.data?.detail || 'Node details unavailable.',
        'NODE_DETAIL_ERROR',
        undefined,
        axiosErr.response?.status
      );
    }
    throw new ApiError('Failed to load node details.');
  }
};

export const searchArchitectureNodes = async (
  analysisId: string,
  q: string,
  repository?: string
): Promise<ArchitectureNode[]> => {
  const response = await apiClient.get<ArchitectureNode[]>(`/api/v1/analyses/${analysisId}/architecture/search`, {
    params: { q, ...(repository ? { repository } : {}) },
  });
  return response.data;
};

export const getSnapshots = async (params: { repository?: string; limit?: number } = {}): Promise<SnapshotMetadata[]> => {
  try {
    const response = await apiClient.get<SnapshotMetadata[]>('/api/v1/analyses/snapshots', { params });
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'Failed to load snapshots', 'SNAPSHOT_ERROR');
    }
    throw new ApiError('Failed to load snapshots.');
  }
};

export const compareSnapshots = async (fromId: string, toId: string): Promise<AnalysisComparisonResponse> => {
  try {
    const response = await apiClient.get<AnalysisComparisonResponse>('/api/v1/analyses/compare', {
      params: { from: fromId, to: toId },
    });
    return response.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(
        axiosErr.response?.data?.detail || 'Comparison failed',
        'COMPARE_ERROR',
        undefined,
        axiosErr.response?.status
      );
    }
    throw new ApiError('Comparison failed.');
  }
};

// ==========================================
// Part 2: Improvement Planner, AI Mentor, Dependencies
// ==========================================

export const createImprovementPlan = async (
  analysisId: string,
  strategy: string = 'FULL',
  title?: string
): Promise<ImprovementPlan> => {
  const res = await apiClient.post<ImprovementPlan>('/api/v1/improvement-plans', {
    analysis_id: analysisId,
    strategy,
    title,
  });
  return res.data;
};

export const listImprovementPlans = async (analysisId: string): Promise<ImprovementPlan[]> => {
  const res = await apiClient.get<ImprovementPlan[]>('/api/v1/improvement-plans', {
    params: { analysis_id: analysisId },
  });
  return res.data;
};

export const updateImprovementTask = async (
  taskId: string,
  updates: { status?: TaskStatus; priority?: string; title?: string; description?: string; user_notes?: string; position?: number }
): Promise<ImprovementTaskItem> => {
  const res = await apiClient.patch<ImprovementTaskItem>(`/api/v1/improvement-tasks/${taskId}`, updates);
  return res.data;
};

export const addCustomImprovementTask = async (
  planId: string,
  payload: { title: string; description: string; priority: string; complexity: string; category: string }
): Promise<ImprovementTaskItem> => {
  const res = await apiClient.post<ImprovementTaskItem>(`/api/v1/improvement-plans/${planId}/tasks`, payload);
  return res.data;
};

export const verifyImprovementTask = async (
  taskId: string,
  targetAnalysisId: string
): Promise<{ id: string; outcome: string; details: Record<string, unknown> }> => {
  const res = await apiClient.post(`/api/v1/improvement-tasks/${taskId}/verify`, {
    target_analysis_id: targetAnalysisId,
  });
  return res.data;
};

export const getMentorStatus = async (): Promise<MentorStatus> => {
  const res = await apiClient.get<MentorStatus>('/api/v1/mentor/status');
  return res.data;
};

export const listMentorConversations = async (analysisId?: string): Promise<MentorConversation[]> => {
  const res = await apiClient.get<MentorConversation[]>('/api/v1/mentor/conversations', {
    params: analysisId ? { analysis_id: analysisId } : undefined,
  });
  return res.data;
};

export const createMentorConversation = async (analysisId: string, title?: string): Promise<MentorConversation> => {
  const res = await apiClient.post<MentorConversation>('/api/v1/mentor/conversations', {
    analysis_id: analysisId,
    title,
  });
  return res.data;
};

export const getMentorConversation = async (conversationId: string): Promise<MentorConversation> => {
  const res = await apiClient.get<MentorConversation>(`/api/v1/mentor/conversations/${conversationId}`);
  return res.data;
};

export const deleteMentorConversation = async (conversationId: string): Promise<void> => {
  await apiClient.delete(`/api/v1/mentor/conversations/${conversationId}`);
};

export const sendMentorMessage = async (conversationId: string, content: string): Promise<MentorMessage> => {
  const res = await apiClient.post<MentorMessage>(`/api/v1/mentor/conversations/${conversationId}/messages`, { content });
  return res.data;
};

export const scanDependencies = async (analysisId: string): Promise<DependencyScanSummary> => {
  const res = await apiClient.post<DependencyScanSummary>(`/api/v1/analyses/${analysisId}/dependencies/scan`);
  return res.data;
};

export const getDependencies = async (
  analysisId: string,
  params: { ecosystem?: string; severity?: string; q?: string } = {}
): Promise<DependencyScanSummary> => {
  try {
    const res = await apiClient.get<DependencyScanSummary>(`/api/v1/analyses/${analysisId}/dependencies`, { params });
    return res.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(axiosErr.response?.data?.detail || 'No dependency scan available.', 'DEP_ERROR', undefined, axiosErr.response?.status);
    }
    throw new ApiError('Failed to fetch dependencies.');
  }
};

export const getDependencyGraph = async (
  analysisId: string
): Promise<{ nodes: { id: string; type: string; label: string; metadata: Record<string, unknown> }[]; edges: { id: string; source: string; target: string; type: string }[]; scan_status: string }> => {
  const res = await apiClient.get(`/api/v1/analyses/${analysisId}/dependencies/graph`);
  return res.data;
};

// ==========================================
// Part 3 — Hackathons, PR Quality Gate & Shareable Reports
// ==========================================

import type {
  HackathonSummary,
  HackathonSubmission,
  LeaderboardEntry,
  QualityGatePolicy,
  PullRequestSummary,
  PullRequestDetail,
  ShareableReportMeta,
  PublicSharedReportData,
} from '../types';

export const listHackathons = async (): Promise<{ hackathons: HackathonSummary[]; total: number }> => {
  const res = await apiClient.get('/api/v1/hackathons');
  return res.data;
};

export const createHackathon = async (payload: Record<string, unknown>): Promise<HackathonSummary> => {
  const res = await apiClient.post('/api/v1/hackathons', payload);
  return res.data;
};

export const listHackathonSubmissions = async (
  hackathonId: string
): Promise<{ submissions: HackathonSubmission[]; total: number; blind_judging: boolean }> => {
  const res = await apiClient.get(`/api/v1/hackathons/${hackathonId}/submissions`);
  return res.data;
};

export const createHackathonTeam = async (hackathonId: string, name: string, description?: string) => {
  const res = await apiClient.post(`/api/v1/hackathons/${hackathonId}/teams`, { name, description });
  return res.data;
};

export const createHackathonSubmission = async (hackathonId: string, payload: Record<string, unknown>) => {
  const res = await apiClient.post(`/api/v1/hackathons/${hackathonId}/submissions`, payload);
  return res.data;
};

export const submitReviewerEvaluation = async (
  hackathonId: string,
  submissionId: string,
  payload: {
    criterion_scores: Record<string, number>;
    comments?: string;
    strengths?: string;
    weaknesses?: string;
    recommendations?: string;
    finalize: boolean;
  }
) => {
  const res = await apiClient.post(`/api/v1/hackathons/${hackathonId}/submissions/${submissionId}/evaluations`, payload);
  return res.data;
};

export const getHackathonLeaderboard = async (
  hackathonId: string,
  aggregation: string = 'average'
): Promise<{ hackathon_id: string; status: string; published: boolean; rankings: LeaderboardEntry[] }> => {
  const res = await apiClient.get(`/api/v1/hackathons/${hackathonId}/leaderboard`, { params: { aggregation } });
  return res.data;
};

export const publishHackathonResults = async (hackathonId: string, aggregationMethod: string = 'average') => {
  const res = await apiClient.post(`/api/v1/hackathons/${hackathonId}/publish-results`, {
    aggregation_method: aggregationMethod,
    awards: [],
  });
  return res.data;
};

export const getHackathonAnalytics = async (hackathonId: string): Promise<Record<string, number | string>> => {
  const res = await apiClient.get(`/api/v1/hackathons/${hackathonId}/analytics`);
  return res.data;
};

export const downloadSubmissionPdf = async (hackathonId: string, submissionId: string, filename: string): Promise<void> => {
  const res = await apiClient.get(`/api/v1/hackathons/${hackathonId}/submissions/${submissionId}/pdf`, {
    responseType: 'blob',
  });
  const blobUrl = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
  const link = document.createElement('a');
  link.href = blobUrl;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
};

export const listPullRequests = async (
  params: { repository?: string; gate_status?: string } = {}
): Promise<{ pull_requests: PullRequestSummary[]; total: number }> => {
  const res = await apiClient.get('/api/v1/pull-requests', { params });
  return res.data;
};

export const getPullRequestDetail = async (prId: string): Promise<PullRequestDetail> => {
  const res = await apiClient.get(`/api/v1/pull-requests/${prId}`);
  return res.data;
};

export const getQualityGatePolicy = async (repository?: string): Promise<QualityGatePolicy> => {
  const res = await apiClient.get('/api/v1/integrations/github/policy', {
    params: repository ? { repository } : undefined,
  });
  return res.data;
};

export const updateQualityGatePolicy = async (policy: QualityGatePolicy): Promise<QualityGatePolicy> => {
  const res = await apiClient.put('/api/v1/integrations/github/policy', policy);
  return res.data;
};

export const createShareableReport = async (payload: {
  analysis_id: string;
  title?: string;
  visible_sections: Record<string, boolean>;
  include_reviewer_comments?: boolean;
  expiry_days?: number;
}): Promise<ShareableReportMeta> => {
  const res = await apiClient.post('/api/v1/reports/share', payload);
  return res.data;
};

export const revokeShareableReport = async (reportId: string): Promise<ShareableReportMeta> => {
  const res = await apiClient.post(`/api/v1/reports/${reportId}/revoke`);
  return res.data;
};

export const getPublicSharedReport = async (token: string): Promise<PublicSharedReportData> => {
  try {
    const res = await apiClient.get(`/api/v1/shared/${encodeURIComponent(token)}`);
    return res.data;
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<{ detail: string }>;
      throw new ApiError(
        axiosErr.response?.data?.detail || 'This shared report link is unavailable.',
        'SHARE_ERROR',
        undefined,
        axiosErr.response?.status
      );
    }
    throw new ApiError('Unable to load shared report.');
  }
};
