import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ImprovementPlanner } from '../components/analyzer/ImprovementPlanner';
import { AiMentorPanel } from '../components/analyzer/AiMentorPanel';
import { DependencySecurityPanel } from '../components/analyzer/DependencySecurityPanel';
import * as api from '../services/api';

vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api');
  return {
    ...actual,
    listImprovementPlans: vi.fn(),
    createImprovementPlan: vi.fn(),
    updateImprovementTask: vi.fn(),
    getSnapshots: vi.fn(),
    getMentorStatus: vi.fn(),
    listMentorConversations: vi.fn(),
    createMentorConversation: vi.fn(),
    sendMentorMessage: vi.fn(),
    getDependencies: vi.fn(),
    scanDependencies: vi.fn(),
  };
});

describe('Part 2 Developer Intelligence UI Components', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders ImprovementPlanner Kanban board and generates a plan', async () => {
    vi.mocked(api.listImprovementPlans).mockResolvedValue([]);
    vi.mocked(api.getSnapshots).mockResolvedValue([]);
    vi.mocked(api.createImprovementPlan).mockResolvedValue({
      id: 'p-1',
      analysis_id: 'a-1',
      repository_name: 'demo-repo',
      title: 'Full Improvement Plan',
      strategy: 'FULL',
      created_at: '2026-12-22T00:00:00Z',
      updated_at: '2026-12-22T00:00:00Z',
      progress: {
        total_tasks: 1,
        by_status: { TODO: 1, IN_PROGRESS: 0, BLOCKED: 0, COMPLETED: 0, VERIFIED: 0 },
        by_priority: { CRITICAL: 1, HIGH: 0, MEDIUM: 0, LOW: 0 },
        by_complexity: { SMALL: 0, MEDIUM: 1, LARGE: 0, UNKNOWN: 0 },
        completion_percent: 0,
        verified_percent: 0,
        critical_and_high_count: 1,
      },
      tasks: [
        {
          id: 't-1', plan_id: 'p-1', analysis_id: 'a-1', repository_name: 'demo-repo',
          title: 'Centralize application secrets', description: 'desc', problem_explanation: 'p',
          proposed_solution: 's', affected_files: ['config.py'], source_references: [],
          priority: 'CRITICAL', priority_score: 87, priority_reasoning: 'High security impact',
          complexity: 'MEDIUM', category: 'security', prerequisites: [], steps: ['Step 1'],
          acceptance_criteria: ['AC 1'], verification_instructions: 'Re-run',
          status: 'TODO', user_edited: false, position: 0, linked_finding_count: 2,
          activities: [], verifications: [], created_at: '2026-12-22T00:00:00Z', updated_at: '2026-12-22T00:00:00Z',
        },
      ],
    });

    render(<ImprovementPlanner analysisId="a-1" />);
    await waitFor(() => {
      expect(screen.getByText('No Improvement Plan Yet')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Generate Plan'));
    await waitFor(() => {
      expect(screen.getByText('Centralize application secrets')).toBeInTheDocument();
      expect(screen.getByText('CRITICAL')).toBeInTheDocument();
    });
  });

  it('renders AiMentorPanel unconfigured notice honestly and shows citations', async () => {
    vi.mocked(api.getMentorStatus).mockResolvedValue({
      provider: 'gemini', model: 'gemini-2.0-flash', configured: false, privacy_note: 'note', read_only: true,
    });
    vi.mocked(api.listMentorConversations).mockResolvedValue([]);
    vi.mocked(api.createMentorConversation).mockResolvedValue({
      id: 'c-1', analysis_id: 'a-1', repository_name: 'demo-repo', title: 'Chat', ai_provider: 'gemini',
      created_at: '2026-12-22T00:00:00Z', updated_at: '2026-12-22T00:00:00Z',
    });
    vi.mocked(api.sendMentorMessage).mockResolvedValue({
      id: 'm-1', conversation_id: 'c-1', role: 'assistant',
      content: 'AI provider is not configured on backend.', status: 'UNCONFIGURED',
      provider_used: 'gemini', created_at: '2026-12-22T00:00:00Z',
      citations: [{ file_path: 'backend/main.py', start_line: 12 }],
    });

    render(<AiMentorPanel analysisId="a-1" repositoryName="demo-repo" />);
    await waitFor(() => {
      expect(screen.getByText(/is not configured on the backend/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('Ask AI Repository Mentor'), { target: { value: 'Explain auth' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => {
      expect(screen.getByText('backend/main.py:12')).toBeInTheDocument();
    });
  });

  it('renders DependencySecurityPanel UNAVAILABLE banner and package details', async () => {
    vi.mocked(api.getDependencies).mockResolvedValue({
      snapshot_id: 'ds-1', analysis_id: 'a-1', repository_name: 'demo-repo',
      scan_status: 'UNAVAILABLE', error_message: 'OSV.dev unreachable',
      manifests_detected: ['requirements.txt'], lockfiles_detected: [],
      total_count: 1, direct_count: 1, transitive_count: 0, outdated_count: 0, unknown_version_count: 0,
      vuln_counts: { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0, UNKNOWN: 0 },
      license_summary: { disclaimer: 'Not legal advice.' },
      last_checked_at: '2026-12-22T00:00:00Z',
      items: [
        {
          id: 'd-1', package_name: 'fastapi', ecosystem: 'PyPI', resolved_version: '0.115.0',
          is_direct: true, license_risk: 'PERMISSIVE', license_spdx: 'MIT', update_type: 'UNKNOWN',
          extraction_confidence: 'HIGH', vulnerabilities: [],
        },
      ],
    });

    render(<DependencySecurityPanel analysisId="a-1" />);
    await waitFor(() => {
      expect(screen.getByText(/Do not interpret as zero vulnerabilities/i)).toBeInTheDocument();
      expect(screen.getByText('fastapi')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('fastapi'));
    await waitFor(() => {
      expect(screen.getByText(/Known Advisories/i)).toBeInTheDocument();
    });
  });
});
