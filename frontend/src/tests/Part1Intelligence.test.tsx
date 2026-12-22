import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { FindingsExplorer } from '../components/analyzer/FindingsExplorer';
import { ComparisonDashboard } from '../components/analyzer/ComparisonDashboard';
import { ArchitectureExplorer } from '../components/analyzer/ArchitectureExplorer';
import * as api from '../services/api';

vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api');
  return {
    ...actual,
    getAnalysisFindings: vi.fn(),
    compareSnapshots: vi.fn(),
    getSnapshots: vi.fn(),
    getArchitectureGraph: vi.fn(),
    getArchitectureNodeDetail: vi.fn(),
  };
});

describe('Part 1 Intelligence Engine UI Components', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders FindingsExplorer, filters by severity, and opens evidence panel', async () => {
    vi.mocked(api.getAnalysisFindings).mockResolvedValue({
      analysis_id: 'an-1',
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
      ruleset_version: '1.0.0',
      summary: {
        total: 1,
        by_severity: { CRITICAL: 0, HIGH: 1, MEDIUM: 0, LOW: 0, INFO: 0 },
        by_pillar: { security: 1 },
        by_status: { OPEN: 1, ACKNOWLEDGED: 0, RESOLVED: 0, ACCEPTED_RISK: 0 },
      },
      items: [
        {
          id: 'f-1',
          analysis_id: 'an-1',
          rule_id: 'SEC-001',
          title: 'Potential Hardcoded Credential Detected',
          description: 'A literal credential pattern was detected.',
          category: 'security',
          pillar: 'security',
          severity: 'HIGH',
          confidence: 'MEDIUM',
          file_path: 'app/config.py',
          start_line: 14,
          evidence_summary: 'Line 14 assigns a string literal.',
          redacted_excerpt: '  14 | api_key = "[REDACTED_SECRET]"',
          recommendation: 'Move to environment variable.',
          remediation_guidance: 'Use os.getenv().',
          status: 'OPEN',
          fingerprint: 'abcdef1234567890',
          created_at: '2026-12-22T00:00:00Z',
        },
      ],
    });

    render(
      <BrowserRouter>
        <AuthProvider>
          <FindingsExplorer analysisId="an-1" />
        </AuthProvider>
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Potential Hardcoded Credential Detected')).toBeInTheDocument();
    });

    // Click finding to open evidence side panel
    fireEvent.click(screen.getByText('Potential Hardcoded Credential Detected'));
    await waitFor(() => {
      expect(screen.getByText('Redacted Source Excerpt')).toBeInTheDocument();
      expect(screen.getByText(/\[REDACTED_SECRET\]/)).toBeInTheDocument();
    });

    // Change severity filter
    fireEvent.change(screen.getByLabelText('Filter by severity'), { target: { value: 'HIGH' } });
    await waitFor(() => {
      expect(api.getAnalysisFindings).toHaveBeenCalledWith(
        'an-1',
        expect.objectContaining({ severity: 'HIGH' })
      );
    });
  });

  it('renders ComparisonDashboard compatibility warning and finding diff tabs', async () => {
    vi.mocked(api.getSnapshots).mockResolvedValue([
      {
        analysis_id: 's-2',
        target_type: 'repository',
        target_identifier: 'org/repo',
        is_demo: false,
        commit_sha: '2222222',
        analyzer_version: '3.1.0',
        rubric_version: '3.0.0',
        ruleset_version: '1.0.0',
        overall_score: 8.5,
        total_repositories_found: 1,
        evaluation_date: '2026-12-22T00:00:00Z',
        job_status: 'COMPLETED',
        finding_count: 1,
      },
      {
        analysis_id: 's-1',
        target_type: 'repository',
        target_identifier: 'org/repo',
        is_demo: false,
        commit_sha: '1111111',
        analyzer_version: '3.1.0',
        rubric_version: '2.1.0',
        ruleset_version: '1.0.0',
        overall_score: 7.5,
        total_repositories_found: 1,
        evaluation_date: '2026-12-20T00:00:00Z',
        job_status: 'COMPLETED',
        finding_count: 2,
      },
    ]);

    vi.mocked(api.compareSnapshots).mockResolvedValue({
      from_snapshot: {
        analysis_id: 's-1', target_type: 'repository', target_identifier: 'org/repo',
        is_demo: false, analyzer_version: '3.1.0', rubric_version: '2.1.0', ruleset_version: '1.0.0',
        overall_score: 7.5, total_repositories_found: 1, evaluation_date: '2026-12-20T00:00:00Z',
        job_status: 'COMPLETED', finding_count: 2,
      },
      to_snapshot: {
        analysis_id: 's-2', target_type: 'repository', target_identifier: 'org/repo',
        is_demo: false, analyzer_version: '3.1.0', rubric_version: '3.0.0', ruleset_version: '1.0.0',
        overall_score: 8.5, total_repositories_found: 1, evaluation_date: '2026-12-22T00:00:00Z',
        job_status: 'COMPLETED', finding_count: 1,
      },
      same_repository: true,
      score_comparison_compatible: false,
      compatibility_warnings: ['Rubric version mismatch (v2.1.0 vs v3.0.0). Raw score deltas are suppressed.'],
      overall_score_previous: 7.5,
      overall_score_latest: 8.5,
      overall_trend: 'UNAVAILABLE',
      pillar_deltas: [{ pillar_id: 'security', name: 'Security', weight: 10, previous_score: 8, latest_score: 9, trend: 'UNAVAILABLE' }],
      findings_summary: { previous_total: 2, latest_total: 1, new: 0, resolved: 1, persistent: 1, severity_changed: 0, unverifiable: 0 },
      new_findings: [],
      resolved_findings: [
        {
          fingerprint: 'fp-res', change_type: 'RESOLVED', rule_id: 'SEC-002', title: 'Removed eval() call',
          pillar: 'security', category: 'security', file_path: 'app.py', start_line: 10,
          previous_severity: 'HIGH', confidence: 'HIGH', evidence_summary: 'No longer present.',
        },
      ],
      persistent_findings: [],
      severity_changed_findings: [],
      unverifiable_findings: [],
      architecture_diff: {
        added_files: ['new_module.py'], removed_files: [], added_symbols: [], removed_symbols: [],
        added_dependencies: [], removed_dependencies: [], summary: { added_files: 1, removed_files: 0, added_dependencies: 0, removed_dependencies: 0 },
      },
      metadata_changes: {},
    });

    render(<ComparisonDashboard initialFromId="s-1" initialToId="s-2" />);

    await waitFor(() => {
      expect(screen.getByText(/Rubric version mismatch/i)).toBeInTheDocument();
      expect(screen.getByText('N/A')).toBeInTheDocument();
      expect(screen.getByText('+ new_module.py')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Resolved (1)'));
    await waitFor(() => {
      expect(screen.getByText('Removed eval() call')).toBeInTheDocument();
    });
  });

  it('renders ArchitectureExplorer graph controls and layer switching', async () => {
    vi.mocked(api.getArchitectureGraph).mockResolvedValue({
      analysis_id: 'an-arch',
      repository_name: 'demo-repo',
      default_branch: 'main',
      commit_sha: 'abcdef123456',
      analyzer_version: '3.1.0',
      layer: 'full',
      available_repositories: ['demo-repo'],
      nodes: [
        { id: 'file:main.py', type: 'FILE', label: 'main.py', file_path: 'main.py', language: 'Python', metadata: {}, finding_count: 1 },
        { id: 'route:get', type: 'API_ROUTE', label: 'GET /health', file_path: 'main.py', language: 'Python', metadata: {}, finding_count: 0 },
      ],
      edges: [
        { id: 'e1', source: 'file:main.py', target: 'route:get', type: 'EXPOSES_ROUTE', confidence: 'HIGH', relationship_origin: 'FRAMEWORK_PATTERN', metadata: {} },
      ],
      stats: {
        total_nodes: 2,
        total_edges: 1,
        available_layers: ['full', 'structure', 'api_flow'],
        truncated: false,
      },
    });

    render(<ArchitectureExplorer analysisId="an-arch" />);

    await waitFor(() => {
      expect(screen.getByText('main.py')).toBeInTheDocument();
      expect(screen.getByText('GET /health')).toBeInTheDocument();
      expect(screen.getByText('abcdef12')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('API & Backend Flow'));
    await waitFor(() => {
      expect(api.getArchitectureGraph).toHaveBeenCalledWith(
        'an-arch',
        expect.objectContaining({ layer: 'api_flow' })
      );
    });
  });
});
