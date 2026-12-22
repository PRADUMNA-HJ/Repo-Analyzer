import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { SharedReportPage } from '../pages/SharedReportPage';
import { ShareReportModal } from '../components/analyzer/ShareReportModal';
import { PullRequestsPage } from '../pages/PullRequestsPage';
import { AuthProvider } from '../context/AuthContext';
import * as api from '../services/api';

vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api');
  return {
    ...actual,
    checkHealth: vi.fn().mockResolvedValue({ status: 'ok' }),
    getPublicSharedReport: vi.fn(),
    createShareableReport: vi.fn(),
    revokeShareableReport: vi.fn(),
    listPullRequests: vi.fn(),
    getPullRequestDetail: vi.fn(),
    getQualityGatePolicy: vi.fn(),
    updateQualityGatePolicy: vi.fn(),
  };
});

describe('Part 3 Platform UI (Hackathons, PR Gate & Shared Reports)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders public SharedReportPage without login and shows permitted sections', async () => {
    vi.mocked(api.getPublicSharedReport).mockResolvedValue({
      title: 'RepoScope Public Showcase',
      report_version: 1,
      rubric_version: '2.1.0',
      analyzer_version: '3.1.0',
      commit_sha: '1234567890abcdef',
      is_demo: false,
      visible_sections: { overview: true, projects: true, scores: true, findings: false },
      overview: {
        target_type: 'repository',
        target_identifier: 'acme/api',
        total_repositories_found: 1,
        overall_score: 8.6,
      },
      projects: [
        {
          name: 'acme/api',
          repo_url: 'https://github.com/acme/api',
          rank: 1,
          overall_score: 8.6,
          primary_language: 'Python',
          criteria_breakdown: [{ name: 'Code Quality', score: 8.5, weight: 20 }],
        },
      ],
    });

    render(
      <MemoryRouter initialEntries={['/shared/abc123']}>
        <Routes>
          <Route path="/shared/:token" element={<SharedReportPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('RepoScope Public Showcase')).toBeInTheDocument();
      expect(screen.getByText('READ-ONLY SNAPSHOT')).toBeInTheDocument();
      expect(screen.getByText('12345678')).toBeInTheDocument();
    });
  });

  it('renders ShareReportModal and generates local QR code', async () => {
    vi.mocked(api.createShareableReport).mockResolvedValue({
      id: 'rep-1',
      token_prefix: 'abcd1234',
      analysis_id: 'ana-1',
      title: 'RepoScope Evaluation — acme/api',
      visibility: 'LINK_ONLY',
      visible_sections: { overview: true },
      include_reviewer_comments: false,
      rubric_version: '2.1.0',
      report_version: 1,
      status: 'ACTIVE',
      access_count: 0,
      share_token: 'abcd1234secret',
      share_url: 'http://localhost:5173/shared/abcd1234secret',
    });

    render(
      <ShareReportModal
        isOpen={true}
        onClose={vi.fn()}
        analysisId="ana-1"
        targetIdentifier="acme/api"
      />
    );

    fireEvent.click(screen.getByText('Generate Share Link & QR Code'));
    await waitFor(() => {
      expect(screen.getByLabelText('Share report QR code')).toBeInTheDocument();
      expect(screen.getByDisplayValue('http://localhost:5173/shared/abcd1234secret')).toBeInTheDocument();
    });
  });

  it('renders PullRequestsPage with gate badges and policy panel', async () => {
    vi.mocked(api.listPullRequests).mockResolvedValue({
      total: 1,
      pull_requests: [
        {
          id: 'pr-1',
          repository_full_name: 'acme/api',
          pr_number: 42,
          title: 'Harden JWT verification',
          base_branch: 'main',
          base_sha: '1111111',
          head_branch: 'feat/jwt',
          head_sha: '2222222',
          is_fork: false,
          pr_state: 'open',
          latest_gate_status: 'PASS',
        },
      ],
    });
    vi.mocked(api.getPullRequestDetail).mockResolvedValue({
      id: 'pr-1',
      repository_full_name: 'acme/api',
      pr_number: 42,
      title: 'Harden JWT verification',
      base_branch: 'main',
      base_sha: '1111111',
      head_branch: 'feat/jwt',
      head_sha: '2222222',
      is_fork: false,
      pr_state: 'open',
      latest_gate_status: 'PASS',
      analyses: [
        {
          id: 'pa-1',
          base_sha: '1111111',
          head_sha: '2222222',
          gate_outcome: 'PASS',
          is_stale: false,
          policy_snapshot: {
            scope: 'PLATFORM',
            min_score: 6.0,
            max_new_high_findings: 0,
            block_new_critical: true,
            max_security_regression: 0.5,
            mode: 'WARNING',
            require_completed_analysis: true,
          },
          summary: { reasons: ['All configured RepoScope quality gate checks passed.'] },
        },
      ],
    });
    vi.mocked(api.getQualityGatePolicy).mockResolvedValue({
      scope: 'PLATFORM',
      min_score: 6.0,
      max_new_high_findings: 0,
      block_new_critical: true,
      max_security_regression: 0.5,
      mode: 'WARNING',
      require_completed_analysis: true,
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <PullRequestsPage />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('#42 Harden JWT verification')).toBeInTheDocument();
      expect(screen.getAllByText('PASS').length).toBeGreaterThan(0);
      expect(screen.getByText('Platform Quality Gate Policy')).toBeInTheDocument();
    });
  });
});
