import React from 'react';
import { useSearchParams } from 'react-router-dom';
import { Layout } from '../components/layout/Layout';
import { ComparisonDashboard } from '../components/analyzer/ComparisonDashboard';
import { GitCompare } from 'lucide-react';

export const ComparePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const fromId = searchParams.get('from') || undefined;
  const toId = searchParams.get('to') || undefined;

  return (
    <Layout>
      <div className="py-12 md:py-20 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-8 bg-transparent min-h-screen">
        <div className="space-y-3">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#151D33]/90 border border-white/15 text-xs text-slate-100 shadow-lg backdrop-blur-md">
            <GitCompare className="w-3.5 h-3.5 text-cyan-400" />
            <span className="font-semibold">Historical Technical Intelligence</span>
          </div>
          <h1 className="text-3xl sm:text-5xl font-black text-[#1E1338] tracking-tight">
            Analysis Snapshot Comparison
          </h1>
          <p className="text-sm sm:text-base text-[#3D2E5E] font-medium max-w-3xl">
            Compare two persisted repository scans side by side to track pillar score changes, resolved and newly introduced findings, and structural architecture evolution.
          </p>
        </div>

        <ComparisonDashboard initialFromId={fromId} initialToId={toId} />
      </div>
    </Layout>
  );
};
