import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  MarkerType,
  Handle,
  Position,
  useNodesState,
  useEdgesState,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  ArchitectureGraphResponse,
  ArchitectureNode,
  ArchitectureNodeDetail,
  ArchNodeType,
} from '../../types';
import { getArchitectureGraph, getArchitectureNodeDetail } from '../../services/api';
import {
  Search,
  Layers,
  Loader2,
  AlertTriangle,
  ExternalLink,
  X,
  RotateCcw,
  GitBranch,
  FileCode,
  Database,
  Globe,
  Box,
  Folder,
  Code2,
  Package,
} from 'lucide-react';

interface ArchitectureExplorerProps {
  analysisId: string;
}

const NODE_STYLE: Record<ArchNodeType, { bg: string; border: string; text: string; badge: string }> = {
  PROJECT: { bg: '#1e1b4b', border: '#8b5cf6', text: '#ede9fe', badge: 'bg-purple-500/30 text-purple-200' },
  DIRECTORY: { bg: '#0f172a', border: '#475569', text: '#cbd5e1', badge: 'bg-slate-600/40 text-slate-200' },
  FILE: { bg: '#0c1f35', border: '#38bdf8', text: '#e0f2fe', badge: 'bg-cyan-500/20 text-cyan-200' },
  MODULE: { bg: '#0c1f35', border: '#60a5fa', text: '#dbeafe', badge: 'bg-blue-500/20 text-blue-200' },
  CLASS: { bg: '#27143a', border: '#c084fc', text: '#f3e8ff', badge: 'bg-purple-500/20 text-purple-200' },
  FUNCTION: { bg: '#112628', border: '#2dd4bf', text: '#ccfbf1', badge: 'bg-teal-500/20 text-teal-200' },
  API_ROUTE: { bg: '#0b2b22', border: '#10b981', text: '#d1fae5', badge: 'bg-emerald-500/20 text-emerald-200' },
  DATABASE_MODEL: { bg: '#2e1d0a', border: '#f59e0b', text: '#fef3c7', badge: 'bg-amber-500/20 text-amber-200' },
  EXTERNAL_PACKAGE: { bg: '#231524', border: '#ec4899', text: '#fce7f3', badge: 'bg-pink-500/20 text-pink-200' },
};

const NODE_ICON: Record<ArchNodeType, React.ReactNode> = {
  PROJECT: <Layers className="w-3.5 h-3.5" />,
  DIRECTORY: <Folder className="w-3.5 h-3.5" />,
  FILE: <FileCode className="w-3.5 h-3.5" />,
  MODULE: <Box className="w-3.5 h-3.5" />,
  CLASS: <Box className="w-3.5 h-3.5" />,
  FUNCTION: <Code2 className="w-3.5 h-3.5" />,
  API_ROUTE: <Globe className="w-3.5 h-3.5" />,
  DATABASE_MODEL: <Database className="w-3.5 h-3.5" />,
  EXTERNAL_PACKAGE: <Package className="w-3.5 h-3.5" />,
};

const LAYER_ORDER: Record<ArchNodeType, number> = {
  PROJECT: 0,
  DIRECTORY: 1,
  API_ROUTE: 2,
  FILE: 3,
  MODULE: 3,
  CLASS: 4,
  FUNCTION: 5,
  DATABASE_MODEL: 5,
  EXTERNAL_PACKAGE: 6,
};

const LAYER_LABELS: Record<string, string> = {
  full: 'Full Graph',
  structure: 'Directory & Files',
  dependencies: 'Module Dependencies',
  api_flow: 'API & Backend Flow',
  symbols: 'Classes & Functions',
};

const CustomArchNode: React.FC<{ data: { archNode: ArchitectureNode; highlighted: boolean; dimmed: boolean } }> = ({
  data,
}) => {
  const { archNode, highlighted, dimmed } = data;
  const st = NODE_STYLE[archNode.type] || NODE_STYLE.FILE;
  return (
    <div
      style={{
        backgroundColor: st.bg,
        borderColor: highlighted ? '#22d3ee' : st.border,
        color: st.text,
        opacity: dimmed ? 0.25 : 1,
      }}
      className={`px-3 py-2 rounded-xl border-2 min-w-[140px] max-w-[220px] shadow-lg transition-all ${
        highlighted ? 'ring-2 ring-cyan-400 scale-[1.03]' : ''
      }`}
    >
      <Handle type="target" position={Position.Top} className="!bg-slate-400 !w-2 !h-2" />
      <div className="flex items-center justify-between gap-2 text-[9px] font-mono uppercase tracking-wider mb-1">
        <span className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded ${st.badge}`}>
          {NODE_ICON[archNode.type]}
          {archNode.type.replace('_', ' ')}
        </span>
        {archNode.finding_count > 0 && (
          <span className="px-1.5 py-0.5 rounded bg-rose-500/30 text-rose-200 font-bold">
            {archNode.finding_count}!
          </span>
        )}
      </div>
      <div className="text-xs font-bold truncate" title={archNode.label}>
        {archNode.label}
      </div>
      {archNode.language && (
        <div className="text-[10px] font-mono opacity-70 truncate mt-0.5">{archNode.language}</div>
      )}
      <Handle type="source" position={Position.Bottom} className="!bg-slate-400 !w-2 !h-2" />
    </div>
  );
};

const nodeTypesMap = { archNode: CustomArchNode };

function computeLayeredLayout(nodes: ArchitectureNode[]): Map<string, { x: number; y: number }> {
  const buckets = new Map<number, ArchitectureNode[]>();
  nodes.forEach((n) => {
    const rank = LAYER_ORDER[n.type] ?? 3;
    const arr = buckets.get(rank) || [];
    arr.push(n);
    buckets.set(rank, arr);
  });

  const positions = new Map<string, { x: number; y: number }>();
  const sortedRanks = Array.from(buckets.keys()).sort((a, b) => a - b);
  sortedRanks.forEach((rank, rowIdx) => {
    const row = buckets.get(rank) || [];
    const perRow = Math.max(4, Math.min(8, Math.ceil(Math.sqrt(row.length * 2))));
    row.forEach((node, idx) => {
      const subRow = Math.floor(idx / perRow);
      const col = idx % perRow;
      const colWidth = 250;
      const offsetX = -((Math.min(row.length, perRow) - 1) * colWidth) / 2;
      positions.set(node.id, {
        x: offsetX + col * colWidth,
        y: rowIdx * 170 + subRow * 110,
      });
    });
  });
  return positions;
}

export const ArchitectureExplorer: React.FC<ArchitectureExplorerProps> = ({ analysisId }) => {
  const [graph, setGraph] = useState<ArchitectureGraphResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [layer, setLayer] = useState<string>('full');
  const [selectedRepo, setSelectedRepo] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set());

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [nodeDetail, setNodeDetail] = useState<ArchitectureNodeDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);

  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<Node>([]);
  const [rfEdges, setRfEdges, onEdgesChange] = useEdgesState<Edge>([]);

  const loadGraph = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getArchitectureGraph(analysisId, {
        layer,
        repository: selectedRepo || undefined,
      });
      setGraph(data);
      if (!selectedRepo && data.repository_name) {
        setSelectedRepo(data.repository_name);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Architecture graph unavailable.');
    } finally {
      setLoading(false);
    }
  }, [analysisId, layer, selectedRepo]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const connectedToSelected = useMemo(() => {
    const s = new Set<string>();
    if (!selectedNodeId || !graph) return s;
    s.add(selectedNodeId);
    graph.edges.forEach((e) => {
      if (e.source === selectedNodeId) s.add(e.target);
      if (e.target === selectedNodeId) s.add(e.source);
    });
    return s;
  }, [selectedNodeId, graph]);

  const rebuildElements = useCallback(() => {
    if (!graph) {
      setRfNodes([]);
      setRfEdges([]);
      return;
    }
    const visibleNodes = graph.nodes.filter((n) => !hiddenTypes.has(n.type));
    const visibleIds = new Set(visibleNodes.map((n) => n.id));
    const positions = computeLayeredLayout(visibleNodes);
    const term = searchQuery.trim().toLowerCase();

    const mappedNodes: Node[] = visibleNodes.map((n) => {
      const matchesSearch =
        !term ||
        n.label.toLowerCase().includes(term) ||
        (n.file_path || '').toLowerCase().includes(term) ||
        n.type.toLowerCase().includes(term);

      const isDimmed =
        (term.length > 0 && !matchesSearch) ||
        (selectedNodeId !== null && !connectedToSelected.has(n.id));

      return {
        id: n.id,
        type: 'archNode',
        position: positions.get(n.id) || { x: 0, y: 0 },
        data: {
          archNode: n,
          highlighted: n.id === selectedNodeId || (term.length > 0 && matchesSearch),
          dimmed: isDimmed,
        },
      };
    });

    const mappedEdges: Edge[] = graph.edges
      .filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target))
      .map((e) => {
        const isInferred = e.relationship_origin === 'INFERRED' || e.confidence === 'LOW';
        const isRelated = !selectedNodeId || e.source === selectedNodeId || e.target === selectedNodeId;
        return {
          id: e.id,
          source: e.source,
          target: e.target,
          label: e.type,
          animated: e.type === 'IMPORTS' && isRelated && Boolean(selectedNodeId),
          style: {
            stroke: isInferred ? '#f59e0b' : e.type === 'IMPORTS' ? '#38bdf8' : e.type === 'MAPS_TO_MODEL' ? '#10b981' : '#64748b',
            strokeWidth: isRelated && selectedNodeId ? 2.5 : 1.4,
            strokeDasharray: isInferred ? '6 4' : undefined,
            opacity: isRelated ? 0.9 : 0.15,
          },
          labelStyle: { fill: '#cbd5e1', fontSize: 9, fontFamily: 'monospace' },
          markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: isInferred ? '#f59e0b' : '#64748b' },
        };
      });

    setRfNodes(mappedNodes);
    setRfEdges(mappedEdges);
  }, [graph, hiddenTypes, searchQuery, selectedNodeId, connectedToSelected, setRfNodes, setRfEdges]);

  useEffect(() => {
    rebuildElements();
  }, [rebuildElements]);

  const handleNodeClick = async (_: React.MouseEvent, node: Node) => {
    setSelectedNodeId(node.id);
    setDetailLoading(true);
    try {
      const detail = await getArchitectureNodeDetail(analysisId, node.id, selectedRepo || undefined);
      setNodeDetail(detail);
    } catch {
      setNodeDetail(null);
    } finally {
      setDetailLoading(false);
    }
  };

  const toggleType = (type: string) => {
    setHiddenTypes((prev) => {
      const next = new Set(prev);
      if (next.has(type)) next.delete(type);
      else next.add(type);
      return next;
    });
  };

  const availableLayers = (graph?.stats?.available_layers as string[]) || ['full', 'structure'];
  const presentNodeTypes = useMemo(() => {
    if (!graph) return [];
    return Array.from(new Set(graph.nodes.map((n) => n.type)));
  }, [graph]);

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="p-4 rounded-2xl bg-[#101629] border border-white/10 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            <span className="text-sm font-bold text-white">Architecture Explorer</span>
            {graph?.stats?.is_demo_illustrative && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-amber-500/20 text-amber-300 border border-amber-500/30">
                DEMO ILLUSTRATIVE GRAPH
              </span>
            )}
            {graph?.commit_sha && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-purple-500/15 text-purple-300 border border-purple-500/30 inline-flex items-center gap-1">
                <GitBranch className="w-3 h-3" />
                {graph.commit_sha.slice(0, 8)}
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {graph && graph.available_repositories.length > 1 && (
              <select
                aria-label="Select repository"
                value={selectedRepo}
                onChange={(e) => {
                  setSelectedRepo(e.target.value);
                  setSelectedNodeId(null);
                  setNodeDetail(null);
                }}
                className="px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200"
              >
                {graph.available_repositories.map((repo) => (
                  <option key={repo} value={repo}>
                    {repo}
                  </option>
                ))}
              </select>
            )}

            <button
              type="button"
              onClick={() => {
                setSelectedNodeId(null);
                setNodeDetail(null);
                setHiddenTypes(new Set());
                setSearchQuery('');
                rebuildElements();
              }}
              className="px-3 py-1.5 rounded-xl bg-[#080B16] hover:bg-white/5 border border-white/10 text-xs text-slate-200 inline-flex items-center gap-1.5 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Reset Layout
            </button>
          </div>
        </div>

        {/* Layer Switcher & Search */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {availableLayers.map((l) => (
              <button
                key={l}
                type="button"
                onClick={() => {
                  setLayer(l);
                  setSelectedNodeId(null);
                  setNodeDetail(null);
                }}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition-colors cursor-pointer ${
                  layer === l
                    ? 'bg-gradient-to-r from-purple-600/30 to-blue-600/30 text-white border-purple-400/50'
                    : 'bg-[#080B16] text-slate-400 border-white/10 hover:text-white'
                }`}
              >
                {LAYER_LABELS[l] || l}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search nodes, files, routes..."
              aria-label="Search architecture nodes"
              className="w-full pl-8 pr-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500"
            />
          </div>
        </div>

        {/* Node type filters */}
        {presentNodeTypes.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-white/5">
            <span className="text-[10px] font-mono uppercase text-slate-500 mr-1">Filter:</span>
            {presentNodeTypes.map((nt) => {
              const hidden = hiddenTypes.has(nt);
              return (
                <button
                  key={nt}
                  type="button"
                  onClick={() => toggleType(nt)}
                  className={`px-2 py-0.5 rounded-md border text-[10px] font-mono transition-opacity cursor-pointer ${
                    hidden ? 'opacity-40 line-through bg-[#080B16] text-slate-400 border-white/10' : 'bg-white/5 text-slate-200 border-white/15'
                  }`}
                >
                  {nt.replace('_', ' ')} ({graph?.nodes.filter((n) => n.type === nt).length ?? 0})
                </button>
              );
            })}
          </div>
        )}

        {graph?.stats?.truncated && (
          <div className="px-3 py-2 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>
              Large repository graph capped at {graph.stats.visible_nodes} nodes / {graph.stats.visible_edges} edges (of{' '}
              {graph.stats.raw_nodes} raw nodes) to maintain smooth rendering. Switch layers to inspect focused slices.
            </span>
          </div>
        )}
      </div>

      {/* Canvas + Details Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className={`${selectedNodeId ? 'lg:col-span-8' : 'lg:col-span-12'} rounded-2xl border border-white/10 bg-[#080B16] overflow-hidden h-[560px] relative`}>
          {loading ? (
            <div className="h-full flex flex-col items-center justify-center gap-3 text-slate-400">
              <Loader2 className="w-7 h-7 animate-spin text-cyan-400" />
              <span className="text-sm">Loading architecture graph...</span>
            </div>
          ) : error ? (
            <div className="h-full flex flex-col items-center justify-center gap-2 p-6 text-center text-slate-300">
              <AlertTriangle className="w-8 h-8 text-amber-400" />
              <p className="text-sm font-semibold">{error}</p>
              <p className="text-xs text-slate-500">Re-run analysis on this repository to extract an architecture graph snapshot.</p>
            </div>
          ) : rfNodes.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center gap-2 p-6 text-center text-slate-400">
              <Layers className="w-8 h-8 text-slate-600" />
              <p className="text-sm font-semibold">No nodes extracted for this layer.</p>
              <p className="text-xs text-slate-500">Try selecting &ldquo;Full Graph&rdquo; or resetting filters.</p>
            </div>
          ) : (
            <ReactFlow
              nodes={rfNodes}
              edges={rfEdges}
              nodeTypes={nodeTypesMap}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeClick={handleNodeClick}
              onPaneClick={() => {
                setSelectedNodeId(null);
                setNodeDetail(null);
              }}
              fitView
              proOptions={{ hideAttribution: true }}
            >
              <Background color="#1e293b" gap={24} />
              <Controls className="!bg-[#101629] !border-white/10" />
              <MiniMap
                nodeColor={(n) => NODE_STYLE[(n.data?.archNode as ArchitectureNode)?.type]?.border || '#38bdf8'}
                maskColor="rgba(8, 11, 22, 0.8)"
                className="!bg-[#101629] !border !border-white/10"
              />
            </ReactFlow>
          )}
        </div>

        {/* Node Details Side Panel */}
        {selectedNodeId && (
          <div className="lg:col-span-4 p-4 rounded-2xl bg-[#101629] border border-cyan-500/30 h-[560px] overflow-y-auto space-y-4">
            <div className="flex items-start justify-between gap-2">
              <h3 className="text-sm font-extrabold text-white">Node Inspector</h3>
              <button
                type="button"
                aria-label="Close node inspector"
                onClick={() => {
                  setSelectedNodeId(null);
                  setNodeDetail(null);
                }}
                className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {detailLoading ? (
              <div className="py-12 flex items-center justify-center text-slate-400 gap-2 text-xs">
                <Loader2 className="w-4 h-4 animate-spin text-cyan-400" />
                <span>Inspecting node metadata...</span>
              </div>
            ) : nodeDetail ? (
              <div className="space-y-4 text-xs">
                <div className="p-3 rounded-xl bg-[#080B16] border border-white/10 space-y-1.5">
                  <div className="text-[10px] font-mono uppercase text-cyan-400">{nodeDetail.node.type}</div>
                  <div className="text-sm font-bold text-white break-all">{nodeDetail.node.label}</div>
                  {nodeDetail.node.file_path && (
                    <div className="font-mono text-slate-400 break-all">
                      {nodeDetail.node.file_path}
                      {nodeDetail.node.start_line ? `:${nodeDetail.node.start_line}` : ''}
                    </div>
                  )}
                  {nodeDetail.node.language && (
                    <div className="text-slate-400">Language: {nodeDetail.node.language}</div>
                  )}
                  {typeof nodeDetail.node.metadata?.parser_mode === 'string' && (
                    <div className="text-[10px] font-mono text-purple-300">
                      Source: {nodeDetail.node.metadata.parser_mode}
                    </div>
                  )}
                  {nodeDetail.node.source_url && (
                    <a
                      href={nodeDetail.node.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-purple-300 hover:text-cyan-300 pt-1"
                    >
                      <span>Open on GitHub</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>

                {/* Metadata details for classes / routes / models */}
                {Array.isArray(nodeDetail.node.metadata?.methods) && nodeDetail.node.metadata.methods.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10px] font-mono uppercase text-slate-400">Methods</div>
                    <div className="flex flex-wrap gap-1">
                      {(nodeDetail.node.metadata.methods as string[]).map((m) => (
                        <span key={m} className="px-2 py-0.5 rounded bg-purple-500/15 text-purple-200 font-mono text-[10px]">
                          {m}()
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {Array.isArray(nodeDetail.node.metadata?.fields) && nodeDetail.node.metadata.fields.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10px] font-mono uppercase text-slate-400">Model Fields</div>
                    <div className="flex flex-wrap gap-1">
                      {(nodeDetail.node.metadata.fields as string[]).map((f) => (
                        <span key={f} className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-200 font-mono text-[10px]">
                          {f}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {nodeDetail.imports.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10px] font-mono uppercase text-slate-400">
                      Imports / Uses ({nodeDetail.imports.length})
                    </div>
                    <ul className="space-y-1">
                      {nodeDetail.imports.map((imp) => (
                        <li key={imp.id} className="p-2 rounded-lg bg-[#080B16] border border-white/5 font-mono text-[11px] text-cyan-200 truncate">
                          {imp.label}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {nodeDetail.dependents.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10px] font-mono uppercase text-slate-400">
                      Dependents ({nodeDetail.dependents.length})
                    </div>
                    <ul className="space-y-1">
                      {nodeDetail.dependents.map((dep) => (
                        <li key={dep.id} className="p-2 rounded-lg bg-[#080B16] border border-white/5 font-mono text-[11px] text-slate-200 truncate">
                          {dep.label}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {nodeDetail.findings.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10px] font-mono uppercase text-rose-400">
                      Associated Findings ({nodeDetail.findings.length})
                    </div>
                    <ul className="space-y-1.5">
                      {nodeDetail.findings.map((f) => (
                        <li key={f.id} className="p-2 rounded-lg bg-rose-500/10 border border-rose-500/20 space-y-0.5">
                          <div className="text-[10px] font-mono text-rose-300">
                            {f.severity} • {f.rule_id}
                          </div>
                          <div className="text-[11px] text-white font-semibold">{f.title}</div>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : (
              <div className="text-xs text-slate-400">Details unavailable for this node.</div>
            )}
          </div>
        )}
      </div>

      {/* Legend */}
      <div className="p-3 rounded-xl bg-[#101629] border border-white/5 flex flex-wrap items-center gap-4 text-[11px] text-slate-400">
        <span className="font-mono uppercase text-slate-500">Edge Legend:</span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-6 h-0.5 bg-cyan-400 inline-block" /> Static Import
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-6 h-0.5 bg-slate-500 inline-block" /> Contains / Defines
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-6 h-0.5 border-t-2 border-dashed border-amber-400 inline-block" /> Inferred / Low Confidence
        </span>
      </div>
    </div>
  );
};
