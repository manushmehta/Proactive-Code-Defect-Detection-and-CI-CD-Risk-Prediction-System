import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ShieldCheck,
  AlertTriangle,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Clock,
  Cpu,
  Layers,
  SearchCode,
  BarChart3,
  Lightbulb,
  FileCode,
  GitBranch,
  GitCommit,
  RefreshCw,
  ExternalLink,
  Filter,
  Search,
  Check,
  HelpCircle,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Code2,
  X,
  Loader2,
  Zap,
} from 'lucide-react';
import {
  getAnalysisReport,
  getAnalysisStatus,
  generateAutoFix,
  getLLMStatus,
  extractApiError,
  formatISTDate,
} from '../api/client';
import StatusBadge from '../components/StatusBadge';
import LoadingSpinner from '../components/LoadingSpinner';
import PatchCommitter, {
  BatchPatchCommitter,
  PatchDiffPreview,
  cleanRepoFilePath,
} from '../components/PatchCommitter';

function parseEvidenceEntry(ev) {
  if (!ev) return null;
  if (typeof ev === 'object') return ev;
  if (typeof ev === 'string') {
    const trimmed = ev.trim();
    if (trimmed.startsWith('{') && trimmed.endsWith('}')) {
      try {
        return JSON.parse(trimmed);
      } catch {
        return null;
      }
    }
  }
  return null;
}

const SuggestedFixView = ({ fixedCode, finding }) => {
  const hasContext = Boolean(finding?.target_line || finding?.code_snippet);
  const [mode, setMode] = useState(hasContext ? 'diff' : 'code');

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <p className="font-bold text-slate-800 flex items-center gap-1.5">
          <Code2 className="w-3.5 h-3.5 text-emerald-600" />
          Suggested Fix
        </p>
        {hasContext && (
          <div className="inline-flex rounded-lg bg-slate-200/70 p-0.5 text-[10px] font-semibold">
            <button
              type="button"
              onClick={() => setMode('diff')}
              className={`px-2 py-0.5 rounded-md transition-colors cursor-pointer ${
                mode === 'diff' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Before / After Diff
            </button>
            <button
              type="button"
              onClick={() => setMode('code')}
              className={`px-2 py-0.5 rounded-md transition-colors cursor-pointer ${
                mode === 'code' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Fixed Code
            </button>
          </div>
        )}
      </div>

      {mode === 'diff' && hasContext ? (
        <PatchDiffPreview
          codeSnippet={finding.code_snippet || ''}
          targetLine={finding.target_line || ''}
          lineNumber={finding.line || null}
          fixedCode={fixedCode}
        />
      ) : (
        <pre className="bg-slate-900 text-emerald-300 rounded-lg p-4 text-[11px] leading-relaxed overflow-x-auto font-mono whitespace-pre-wrap">
          {fixedCode}
        </pre>
      )}
    </div>
  );
};

const AutoFixResultPanel = ({
  finding,
  fixState,
  llmStatus,
  repoUrl,
  fallbackRuleTitle = '',
  activePr = null,
  onPrCreated = null,
  onClose,
}) => {
  if (!fixState?.open) return null;

  return (
    <div className="border-t border-violet-100 rounded-b-xl overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2 bg-violet-50 border-b border-violet-100">
        <span className="flex flex-wrap items-center gap-1.5 text-[11px] font-bold text-violet-800">
          <Sparkles className="w-3.5 h-3.5" />
          SHAP-Informed AI Fix
          {finding?.file && (
            <span className="font-mono font-medium text-[10px] text-violet-700 bg-violet-100 px-1.5 py-0.5 rounded">
              {cleanRepoFilePath(finding.file)}:{finding.line}
            </span>
          )}
          <span className="ml-1 px-1.5 py-0.5 rounded bg-violet-200 text-violet-700 text-[10px]">
            {llmStatus?.provider || 'Gemini'}
          </span>
        </span>
        <button type="button" onClick={onClose} className="text-violet-400 hover:text-violet-700 cursor-pointer">
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="px-4 py-3.5 bg-violet-50/30 space-y-3.5 text-xs">
        {fixState.loading && (
          <div className="flex items-center gap-2 text-violet-700">
            <Loader2 className="w-4 h-4 animate-spin" />
            Generating SHAP-informed fix suggestion…
          </div>
        )}

        {fixState.result?.success === false && fixState.result?.error && (
          <div className="flex items-start gap-2 text-rose-700 bg-rose-50 rounded-lg p-3">
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">AI Fix Error</p>
              <p className="mt-0.5 text-rose-600">{fixState.result.error}</p>
            </div>
          </div>
        )}

        {fixState.error && (
          <div className="flex items-start gap-2 text-rose-700 bg-rose-50 rounded-lg p-3">
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">Error</p>
              <p className="mt-0.5">{fixState.error}</p>
            </div>
          </div>
        )}

        {fixState.result?.explanation && (
          <div className="space-y-1">
            <p className="font-bold text-slate-800 flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
              Why This Is Problematic
            </p>
            <p className="text-slate-600 leading-relaxed pl-5">{fixState.result.explanation}</p>
          </div>
        )}

        {fixState.result?.fixed_code && (
          <SuggestedFixView fixedCode={fixState.result.fixed_code} finding={finding} />
        )}

        {fixState.result?.risk_reduction_rationale && (
          <div className="space-y-1">
            <p className="font-bold text-slate-800 flex items-center gap-1.5">
              <Zap className="w-3.5 h-3.5 text-violet-600" />
              Why This Reduces Defect Risk
            </p>
            <p className="text-slate-600 leading-relaxed pl-5">{fixState.result.risk_reduction_rationale}</p>
          </div>
        )}

        {fixState.result?.shap_informed && (
          <div className="flex items-center gap-2 pt-1">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-violet-100 text-violet-700 text-[10px] font-semibold">
              <Sparkles className="w-2.5 h-2.5" />
              SHAP-informed
            </span>
            <span className="text-[10px] text-slate-400">
              Fix generated with awareness of ML defect risk features
            </span>
          </div>
        )}

        {fixState.result?.fixed_code && (
          <PatchCommitter
            filePath={finding.file}
            fixedCode={fixState.result.fixed_code}
            ruleId={finding.rule || fallbackRuleTitle}
            repoUrl={repoUrl}
            lineNumber={finding.line}
            targetLine={finding.target_line || ''}
            codeSnippet={finding.code_snippet || ''}
            activePr={activePr}
            onPrCreated={onPrCreated}
          />
        )}
      </div>
    </div>
  );
};

export const AnalysisReportPage = () => {
  const { runId } = useParams();
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [slowLoading, setSlowLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [polling, setPolling] = useState(false);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState('recommendations');

  // Filters & pagination for Static Analysis findings
  const [findingSearch, setFindingSearch] = useState('');
  const [toolFilter, setToolFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [findingsLimit, setFindingsLimit] = useState(100);
  const [metricsLimit, setMetricsLimit] = useState(100);

  // Recommendation filter
  const [recSourceFilter, setRecSourceFilter] = useState('all');
  const [recPriorityFilter, setRecPriorityFilter] = useState('all');

  // LLM Auto-Fix state
  const [llmStatus, setLlmStatus] = useState(null); // { available, provider } | null
  const [autofixStates, setAutofixStates] = useState({}); // { [findingId]: { loading, open, result, error } }
  const [activePr, setActivePr] = useState(null); // { pr_url, pr_number, branch_created }

  const pollIntervalRef = useRef(null);
  const isFetchingRef = useRef(false);

  const stopPolling = () => {
    setPolling(false);
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  };

  const fetchReport = async (isInitial = false, isManualRefresh = false) => {
    if (isFetchingRef.current && !isManualRefresh) return;
    isFetchingRef.current = true;
    try {
      if (isInitial) setLoading(true);
      if (isManualRefresh) setRefreshing(true);

      const data = await getAnalysisReport(runId);
      setReport(data);
      setError('');

      const isFinished = ['completed', 'failed', 'success', 'partial', 'error'].includes(data.status);
      if (isFinished) {
        stopPolling();
      } else {
        setPolling(true);
      }
    } catch (err) {
      console.error('Failed to load analysis report:', err);
      setError(
        extractApiError(
          err,
          'Could not load analysis report. Please verify the analysis ID.'
        )
      );
      stopPolling();
    } finally {
      isFetchingRef.current = false;
      if (isInitial) setLoading(false);
      if (isManualRefresh) setRefreshing(false);
    }
  };

  useEffect(() => {
    setReport(null);
    setError('');
    setAutofixStates({});
    setActivePr(null);
    setFindingsLimit(100);
    setMetricsLimit(100);
    setSlowLoading(false);

    const slowTimer = setTimeout(() => {
      setSlowLoading(true);
    }, 4000);

    fetchReport(true).finally(() => {
      clearTimeout(slowTimer);
      setSlowLoading(false);
    });

    // Lightweight status poll while running; fetches full report only once finished
    pollIntervalRef.current = setInterval(async () => {
      if (isFetchingRef.current) return;
      try {
        const statusRes = await getAnalysisStatus(runId);
        const isFinished = ['completed', 'failed', 'success', 'partial', 'error'].includes(statusRes.status);
        if (isFinished) {
          stopPolling();
          await fetchReport(false);
        } else {
          setPolling(true);
        }
      } catch {
        // Keep silent during background poll; initial load handles visible errors
      }
    }, 2500);

    return () => {
      clearTimeout(slowTimer);
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
    };
  }, [runId]);

  useEffect(() => {
    setFindingsLimit(100);
  }, [findingSearch, toolFilter, severityFilter]);

  const handleManualRefresh = async () => {
    await Promise.all([
      fetchReport(false, true),
      getLLMStatus()
        .then((data) => setLlmStatus(data))
        .catch(() => setLlmStatus({ available: false, provider: 'none' })),
    ]);
  };

  // Check LLM availability once on mount
  useEffect(() => {
    getLLMStatus()
      .then((data) => setLlmStatus(data))
      .catch(() => setLlmStatus({ available: false, provider: 'none' }));
  }, []);

  // Helper: trigger LLM auto-fix for a finding
  const handleAutoFix = async (finding, defectCtx) => {
    const id = finding.id;
    setAutofixStates((prev) => ({ ...prev, [id]: { loading: true, open: true, result: null, error: null } }));
    try {
      const payload = {
        finding_id: id,
        tool: finding.tool,
        rule_id: finding.rule,
        message: finding.message,
        file_path: finding.file,
        line_number: finding.line,
        severity: finding.severity,
        code_snippet: finding.code_snippet || '',
        target_line: finding.target_line || '',
        defect_probability: defectCtx?.probability,
        risk_category: defectCtx?.risk_category || 'unknown',
        shap_top_features: (defectCtx?.top_features || []).map((f) =>
          typeof f === 'object' ? f : { feature: String(f), value: 0 }
        ),
      };
      const result = await generateAutoFix(payload);
      setAutofixStates((prev) => ({ ...prev, [id]: { loading: false, open: true, result, error: null } }));
    } catch (err) {
      const msg = extractApiError(err, 'LLM request failed');
      setAutofixStates((prev) => ({ ...prev, [id]: { loading: false, open: true, result: null, error: msg } }));
    }
  };

  const closeAutoFix = (id) =>
    setAutofixStates((prev) => ({ ...prev, [id]: { ...prev[id], open: false } }));

  if (loading) {
    return (
      <div className="min-h-[50vh] flex flex-col items-center justify-center gap-3 px-4 text-center">
        <LoadingSpinner size="lg" text="Retrieving analysis report..." />
        {slowLoading && (
          <p className="text-xs text-slate-500 max-w-md">
            Server is waking up from idle/redeploy or loading a large repository report. This usually completes in a few seconds…
          </p>
        )}
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="max-w-2xl mx-auto py-12 text-center space-y-4">
        <div className="w-14 h-14 bg-rose-100 text-rose-600 rounded-full flex items-center justify-center mx-auto">
          <AlertCircle className="w-8 h-8" />
        </div>
        <h2 className="text-2xl font-bold text-slate-900">Analysis Report Error</h2>
        <p className="text-slate-600 text-sm">{error || 'Report could not be found.'}</p>
        <div className="flex items-center justify-center gap-3">
          <button
            type="button"
            onClick={() => fetchReport(true)}
            className="inline-flex items-center gap-2 px-4 py-2 bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 rounded-lg text-sm font-semibold cursor-pointer"
          >
            <RefreshCw className="w-4 h-4" />
            Retry
          </button>
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-semibold"
          >
            Return to Dashboard
          </Link>
        </div>
      </div>
    );
  }

  const isRunning = report.status === 'running' || report.status === 'pending';

  // Extract static analysis data
  const staticData = report.static_analysis || {};
  const staticSummary = staticData.summary || {};
  const lintFindings = staticData.linting?.findings || [];
  const typeFindings = staticData.type_checking?.findings || [];
  const securityFindings = staticData.security?.findings || [];
  const astSummaryDetails = staticData.ast_analysis?.summary?.syntax_errors_details || [];
  const astFileEntries = Object.entries(staticData.ast_analysis?.files || {})
    .filter(([, fdata]) => fdata && (fdata.status === 'error' || fdata.syntax_error))
    .map(([fpath, fdata]) => {
      const se = fdata.syntax_error || {};
      return {
        file: fpath,
        line: se.line || 1,
        error: se.message || 'Syntax parsing error',
        message: se.message || 'Syntax parsing error',
        code_snippet: se.code_snippet || '',
        target_line: se.target_line || '',
      };
    });

  // Merge AST summary details with per-file AST syntax errors (deduped by file:line)
  const astSeen = new Set();
  const astErrors = [...astSummaryDetails, ...astFileEntries].filter((item) => {
    const key = `${item.file || ''}:${item.line || 1}`;
    if (astSeen.has(key)) return false;
    astSeen.add(key);
    return true;
  });
  const metricsData = staticData.metrics || {};
  const gitChanges = staticData.git_changes;

  // Unify findings into a normalized list
  const unifiedFindings = [
    ...astErrors.map((item, idx) => ({
      id: `ast-${idx}`,
      tool: 'AST Syntax',
      file: item.file || 'Unknown',
      line: item.line || 1,
      rule: 'SYNTAX_ERROR',
      message: item.error || item.message || 'Syntax parsing error',
      severity: 'critical',
      code_snippet: item.code_snippet || '',
      target_line: item.target_line || '',
    })),
    ...securityFindings.map((item, idx) => ({
      id: `bandit-${idx}`,
      tool: 'Bandit Security',
      file: item.file || item.filename || 'Unknown',
      line: item.line || item.line_number || 1,
      rule: item.rule_id || item.test_id || 'SECURITY',
      message: item.message || item.issue_text || '',
      severity: (item.severity || item.issue_severity || 'medium').toLowerCase(),
      code_snippet: item.code_snippet || '',
      target_line: item.target_line || '',
    })),
    ...typeFindings.map((item, idx) => ({
      id: `mypy-${idx}`,
      tool: 'Mypy Types',
      file: item.file || 'Unknown',
      line: item.line || 1,
      rule: item.code || item.error_code || 'TYPE_CHECK',
      message: item.message || '',
      severity: item.severity === 'error' ? 'high' : 'medium',
      code_snippet: item.code_snippet || '',
      target_line: item.target_line || '',
    })),
    ...lintFindings.map((item, idx) => ({
      id: `ruff-${idx}`,
      tool: 'Ruff Linter',
      file: item.file || item.filename || 'Unknown',
      line: item.line || item.location?.row || 1,
      rule: item.rule_id || item.code || 'LINT',
      message: item.message || '',
      severity: (item.severity || 'warning').toLowerCase() === 'error' ? 'medium' : 'low',
      code_snippet: item.code_snippet || '',
      target_line: item.target_line || '',
    })),
  ];

  // Filter unified findings
  const filteredFindings = unifiedFindings.filter((f) => {
    const matchesSearch =
      findingSearch === '' ||
      f.file.toLowerCase().includes(findingSearch.toLowerCase()) ||
      f.message.toLowerCase().includes(findingSearch.toLowerCase()) ||
      f.rule.toLowerCase().includes(findingSearch.toLowerCase());

    const matchesTool = toolFilter === 'all' || f.tool.toLowerCase().includes(toolFilter.toLowerCase());
    const matchesSeverity = severityFilter === 'all' || f.severity === severityFilter;

    return matchesSearch && matchesTool && matchesSeverity;
  });

  // Extract ML predictions
  const defectData = report.defect_prediction || {};
  const cicdData = report.cicd_prediction || {};
  const explainabilityData = report.explainability || {};
  const recommendations = explainabilityData.recommendations || [];

  // Filter recommendations
  const filteredRecommendations = recommendations.filter((r) => {
    const matchesSource = recSourceFilter === 'all' || r.source === recSourceFilter;
    const matchesPriority = recPriorityFilter === 'all' || r.priority?.toLowerCase() === recPriorityFilter.toLowerCase();
    return matchesSource && matchesPriority;
  });

  return (
    <div className="space-y-8 pb-12">
      {/* ─── Header ──────────────────────────────────────────────────────────── */}
      <div className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200/80 shadow-2xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-3">
              <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
                {report.project_name}
              </h1>
              <StatusBadge status={report.status} />
              {polling && (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-50 text-indigo-700 animate-pulse border border-indigo-200">
                  <RefreshCw className="w-3 h-3 animate-spin" />
                  Live Polling
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
              <span className="capitalize">
                <strong>Mode:</strong> {report.analysis_mode || 'full'}
              </span>
              <span>•</span>
              <span>
                <strong>Started:</strong> {report.started_at ? formatISTDate(report.started_at) : '—'}
              </span>
              {report.duration_seconds !== null && report.duration_seconds !== undefined && (
                <>
                  <span>•</span>
                  <span>
                    <strong>Duration:</strong> {report.duration_seconds.toFixed(1)}s
                  </span>
                </>
              )}
              {report.git_url && (
                <>
                  <span>•</span>
                  <span className="font-mono">{report.git_url}</span>
                </>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={handleManualRefresh}
            disabled={refreshing}
            className="self-start sm:self-auto inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 bg-slate-50 hover:bg-slate-100 disabled:opacity-60 border border-slate-200 rounded-lg transition-colors cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            <span>{refreshing ? 'Refreshing...' : 'Refresh'}</span>
          </button>
        </div>

        {/* Revision info if compare mode */}
        {report.analysis_mode === 'compare' && (
          <div className="p-3 bg-purple-50/70 border border-purple-200/80 rounded-xl flex items-center gap-4 text-xs text-purple-900 font-mono">
            <div className="flex items-center gap-1.5">
              <GitCommit className="w-4 h-4 text-purple-600" />
              <span>Base: {report.base_commit || 'HEAD~1'}</span>
            </div>
            <span>→</span>
            <div className="flex items-center gap-1.5">
              <GitCommit className="w-4 h-4 text-purple-600" />
              <span>Head: {report.head_commit || 'HEAD'}</span>
            </div>
          </div>
        )}

        {/* Module Status Indicators (4 Modules) */}
        <div className="pt-2 border-t border-slate-100">
          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-2.5">
            Pipeline Modules Status
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { id: 'static_analysis', name: 'Static Analysis', icon: SearchCode },
              { id: 'defect_prediction', name: 'Defect Prediction', icon: Cpu },
              { id: 'cicd_prediction', name: 'CI/CD Risk', icon: BarChart3 },
              { id: 'explainability', name: 'Explainability & Recs', icon: Lightbulb },
            ].map((mod) => {
              const raw = report.module_statuses?.[mod.id];
              // Backend returns either a string or an object like {status: "...", error: "..."}
              const modStatus = typeof raw === 'object' && raw !== null
                ? (raw.status || 'unavailable')
                : (raw || (isRunning ? 'pending' : 'unavailable'));
              const modError = typeof raw === 'object' && raw !== null ? raw.error : null;
              const Icon = mod.icon;
              return (
                <div
                  key={mod.id}
                  className="p-3 rounded-xl bg-slate-50 border border-slate-200/70 flex items-center justify-between"
                  title={modError || ''}
                >
                  <div className="flex items-center gap-2">
                    <Icon className="w-4 h-4 text-slate-500" />
                    <span className="text-xs font-semibold text-slate-700">{mod.name}</span>
                  </div>
                  <StatusBadge status={modStatus} className="text-[10px] py-0.5 px-2" />
                </div>
              );
            })}
          </div>
        </div>

        {/* Global Errors if any */}
        {report.errors && report.errors.length > 0 && (
          <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl space-y-1 text-xs text-rose-700">
            <div className="font-bold flex items-center gap-1.5">
              <AlertCircle className="w-4 h-4" /> Pipeline Alerts:
            </div>
            <ul className="list-disc list-inside space-y-0.5 pl-1">
              {report.errors.map((err, i) => (
                <li key={i}>{err}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* ─── Navigation Tabs ─────────────────────────────────────────────────── */}
      <div className="border-b border-slate-200">
        <nav className="flex space-x-6 overflow-x-auto pb-1" aria-label="Tabs">
          {[
            {
              id: 'recommendations',
              name: 'Recommendations',
              count: recommendations.length,
              icon: Lightbulb,
            },
            {
              id: 'static',
              name: 'Static Analysis',
              count: unifiedFindings.length,
              icon: SearchCode,
            },
            {
              id: 'defect',
              name: 'Defect Prediction',
              badge: defectData?.risk_category,
              icon: Cpu,
            },
            {
              id: 'cicd',
              name: 'CI/CD Failure Prediction',
              badge: cicdData?.risk_category,
              icon: BarChart3,
            },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`py-3 px-1 border-b-2 font-semibold text-sm whitespace-nowrap flex items-center gap-2 transition-all ${
                  active
                    ? 'border-indigo-600 text-indigo-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                }`}
              >
                <Icon className={`w-4 h-4 ${active ? 'text-indigo-600' : 'text-slate-400'}`} />
                <span>{tab.name}</span>
                {tab.count !== undefined && (
                  <span
                    className={`ml-1 px-2 py-0.5 rounded-full text-xs font-bold ${
                      active ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {tab.count}
                  </span>
                )}
                {tab.badge && (
                  <StatusBadge
                    status={tab.badge}
                    type="risk"
                    className="ml-1 text-[10px] py-0 px-1.5"
                  />
                )}
              </button>
            );
          })}
        </nav>
      </div>

      {/* ─── Tab 1: Recommendations ─────────────────────────────────────────── */}
      {activeTab === 'recommendations' && (
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Actionable Remediation Guidance</h2>
              <p className="text-xs text-slate-500">
                Prioritized recommendations derived from multi-engine static scanning and explainable ML features.
              </p>
            </div>

            {/* Filter controls */}
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={recSourceFilter}
                onChange={(e) => setRecSourceFilter(e.target.value)}
                className="text-xs px-3 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-1 focus:ring-indigo-500"
              >
                <option value="all">All Sources</option>
                <option value="static_analysis">Static Analysis</option>
                <option value="defect_prediction">Defect Prediction</option>
                <option value="cicd_prediction">CI/CD Prediction</option>
              </select>

              <select
                value={recPriorityFilter}
                onChange={(e) => setRecPriorityFilter(e.target.value)}
                className="text-xs px-3 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-1 focus:ring-indigo-500"
              >
                <option value="all">All Priorities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>

          {activePr?.pr_url && (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900">
              <div>
                <span className="font-bold">Open PR #{activePr.pr_number}</span> on branch{' '}
                <code className="font-mono bg-emerald-100 px-1.5 py-0.5 rounded font-semibold">
                  {activePr.branch_created}
                </code>
                . Any additional commits reuse this PR (no duplicate PR created). Merge on GitHub before re-scanning{' '}
                <code className="font-mono">{report.branch || 'main'}</code>.
              </div>
              <a
                href={activePr.pr_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-semibold text-emerald-700 hover:text-emerald-900 flex-shrink-0"
              >
                View PR #{activePr.pr_number}
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            </div>
          )}

          {filteredRecommendations.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3">
              <div className="w-12 h-12 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto">
                <CheckCircle2 className="w-6 h-6" />
              </div>
              <h3 className="text-base font-bold text-slate-800">
                {recommendations.length === 0
                  ? 'No critical recommendations generated'
                  : 'No recommendations matching selected filter'}
              </h3>
              <p className="text-xs text-slate-500 max-w-md mx-auto">
                {recommendations.length === 0
                  ? 'The pipeline detected no high-priority anomalies, or the explainability engine completed with zero alerts.'
                  : 'Adjust your priority or source filter criteria above to see other recommendations.'}
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {filteredRecommendations.map((rec, idx) => {
                const recId = `rec-${idx}`;
                const defectCtx = {
                  probability: defectData.probability,
                  risk_category: defectData.risk_category,
                  top_features: defectData.explanation?.top_features,
                };

                const evidenceItems = (rec.evidence || []).map((ev, i) => {
                  const parsed = parseEvidenceEntry(ev);
                  if (!parsed || (!parsed.file && !parsed.filename && !parsed.message && !parsed.issue_text)) {
                    return { isStructured: false, raw: ev, index: i };
                  }
                  return {
                    isStructured: true,
                    index: i,
                    finding: {
                      id: `${recId}-ev-${i}`,
                      tool: parsed.tool || 'Static Analysis',
                      rule: parsed.rule_id || parsed.test_id || parsed.code || rec.rule_id || 'UNKNOWN',
                      message: parsed.message || parsed.issue_text || rec.description || '',
                      file: parsed.file || parsed.filename || rec.file_path || '',
                      line: parsed.line || parsed.line_number || rec.line_number || 1,
                      severity: (parsed.severity || parsed.issue_severity || rec.priority || 'medium').toLowerCase(),
                      code_snippet: parsed.code_snippet || '',
                      target_line: parsed.target_line || '',
                    },
                  };
                });

                const fixableItems = evidenceItems.filter((item) => item.isStructured).slice(0, 5);
                const canAIFix = llmStatus?.available && rec.source === 'static_analysis' && fixableItems.length > 0;
                const anyFixOpen = fixableItems.some((item) => autofixStates[item.finding.id]?.open);
                const anyFixLoading = fixableItems.some((item) => autofixStates[item.finding.id]?.loading);

                const handleRecAIFixAll = () => {
                  if (anyFixOpen) {
                    fixableItems.forEach((item) => closeAutoFix(item.finding.id));
                    return;
                  }
                  Promise.all(
                    fixableItems.map((item) => handleAutoFix(item.finding, defectCtx))
                  );
                };

                return (
                  <div
                    key={idx}
                    className="bg-white rounded-2xl border border-slate-200/80 shadow-2xs hover:border-slate-300 transition-all"
                  >
                    <div className="p-6 space-y-3">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5">
                          <StatusBadge status={rec.priority} type="priority" />
                          <span className="text-xs font-mono uppercase px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold">
                            {rec.source?.replace('_', ' ')}
                          </span>
                          {rec.category && (
                            <span className="text-xs text-slate-500">
                              Category: <span className="font-semibold text-slate-700">{rec.category}</span>
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          {(rec.file_path || rec.rule_id) && (
                            <div className="text-xs font-mono text-slate-500 flex items-center gap-2">
                              {rec.file_path && (
                                <span className="truncate max-w-xs" title={rec.file_path}>
                                  {cleanRepoFilePath(rec.file_path)}
                                  {rec.line_number ? `:${rec.line_number}` : ''}
                                </span>
                              )}
                              {rec.rule_id && (
                                <span className="bg-slate-100 px-1.5 py-0.5 rounded text-[11px] text-slate-600">
                                  {rec.rule_id}
                                </span>
                              )}
                            </div>
                          )}

                          {/* AI Fix button on recommendation card */}
                          {canAIFix && (
                            <button
                              type="button"
                              onClick={handleRecAIFixAll}
                              disabled={anyFixLoading}
                              title={
                                fixableItems.length > 1
                                  ? `Generate SHAP-informed AI fixes for all ${fixableItems.length} listed findings`
                                  : 'Get SHAP-informed AI fix for this finding'
                              }
                              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer ${
                                anyFixOpen
                                  ? 'bg-violet-100 text-violet-700 hover:bg-violet-200'
                                  : 'bg-violet-600 text-white hover:bg-violet-700'
                              } disabled:opacity-60`}
                            >
                              {anyFixLoading
                                ? <Loader2 className="w-3 h-3 animate-spin" />
                                : <Sparkles className="w-3 h-3" />}
                              {anyFixLoading
                                ? 'Thinking…'
                                : anyFixOpen
                                ? (fixableItems.length > 1 ? 'Hide All Fixes' : 'Hide AI Fix')
                                : (fixableItems.length > 1 ? `✨ AI Fix All (${fixableItems.length})` : '✨ AI Fix')}
                            </button>
                          )}
                        </div>
                      </div>

                      <div>
                        <h3 className="text-base font-bold text-slate-900">{rec.title}</h3>
                        <p className="text-sm text-slate-600 mt-1 leading-relaxed">{rec.description}</p>
                      </div>

                      <div className="p-3.5 bg-indigo-50/60 border border-indigo-100 rounded-xl space-y-1">
                        <div className="text-xs font-bold text-indigo-900 flex items-center gap-1.5">
                          <Lightbulb className="w-4 h-4 text-indigo-600" />
                          <span>Recommended Action</span>
                        </div>
                        <p className="text-xs text-indigo-950 font-medium leading-relaxed">{rec.action}</p>
                      </div>

                      {evidenceItems.length > 0 && (
                        <div className="pt-2 border-t border-slate-100">
                          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                            Supporting Evidence:
                          </div>
                          <div className="space-y-2">
                            {evidenceItems.map((item) => {
                              if (!item.isStructured) {
                                const parsedFeat = parseEvidenceEntry(item.raw);
                                if (parsedFeat && parsedFeat.feature) {
                                  return (
                                    <span
                                      key={item.index}
                                      className="inline-flex items-center gap-1.5 mr-2 mb-1 px-2.5 py-1 bg-slate-50 rounded border border-slate-200 text-xs font-mono text-slate-700"
                                    >
                                      <span className="font-semibold">{parsedFeat.feature}</span>
                                      <span className="text-slate-400">=</span>
                                      <span>{parsedFeat.value ?? '—'}</span>
                                      {parsedFeat.contribution !== undefined && (
                                        <span className="text-[10px] text-rose-600 font-semibold">
                                          (impact {Number(parsedFeat.contribution).toFixed(3)})
                                        </span>
                                      )}
                                    </span>
                                  );
                                }
                                return (
                                  <span
                                    key={item.index}
                                    className="inline-block mr-2 mb-1 px-2 py-1 bg-slate-50 rounded border border-slate-200 text-xs font-mono text-slate-600"
                                  >
                                    {typeof item.raw === 'object' ? JSON.stringify(item.raw) : String(item.raw)}
                                  </span>
                                );
                              }

                              const evFinding = item.finding;
                              const evFixState = autofixStates[evFinding.id] || {};
                              const evFile = cleanRepoFilePath(evFinding.file || '');
                              const evTarget = (evFinding.target_line || '').trim();
                              const canEvFix = llmStatus?.available && rec.source === 'static_analysis';

                              return (
                                <div
                                  key={item.index}
                                  className="rounded-lg border border-slate-200/80 bg-slate-50/90 overflow-hidden"
                                >
                                  <div className="px-3 py-2 text-xs space-y-1">
                                    <div className="flex items-center justify-between gap-2">
                                      <div className="flex flex-wrap items-center gap-2">
                                        {evFinding.rule && evFinding.rule !== 'UNKNOWN' && (
                                          <span className="font-mono font-bold text-[10px] px-1.5 py-0.5 rounded bg-slate-200/80 text-slate-700">
                                            {evFinding.rule}
                                          </span>
                                        )}
                                        {evFinding.severity && (
                                          <span className="font-semibold uppercase text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                                            {evFinding.severity}
                                          </span>
                                        )}
                                        {evFile && (
                                          <span className="font-mono text-[11px] text-slate-700 font-medium">
                                            {evFile}{evFinding.line ? `:${evFinding.line}` : ''}
                                          </span>
                                        )}
                                      </div>

                                      {canEvFix && (
                                        <button
                                          type="button"
                                          onClick={() => {
                                            if (evFixState.open) {
                                              closeAutoFix(evFinding.id);
                                            } else {
                                              handleAutoFix(evFinding, defectCtx);
                                            }
                                          }}
                                          disabled={evFixState.loading}
                                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-semibold transition-colors cursor-pointer flex-shrink-0 ${
                                            evFixState.open
                                              ? 'bg-violet-100 text-violet-700 hover:bg-violet-200'
                                              : 'bg-violet-600 text-white hover:bg-violet-700'
                                          } disabled:opacity-60`}
                                        >
                                          {evFixState.loading
                                            ? <Loader2 className="w-2.5 h-2.5 animate-spin" />
                                            : <Sparkles className="w-2.5 h-2.5" />}
                                          {evFixState.loading ? 'Thinking…' : evFixState.open ? 'Hide' : '✨ AI Fix'}
                                        </button>
                                      )}
                                    </div>
                                    {evFinding.message && (
                                      <p className="text-slate-600 text-[11px] leading-snug">{evFinding.message}</p>
                                    )}
                                    {evTarget && (
                                      <code className="block bg-slate-900/95 text-slate-200 px-2 py-1 rounded text-[10px] font-mono overflow-x-auto whitespace-pre">
                                        {evTarget}
                                      </code>
                                    )}
                                  </div>

                                  <AutoFixResultPanel
                                    finding={evFinding}
                                    fixState={evFixState}
                                    llmStatus={llmStatus}
                                    repoUrl={report.git_url || ''}
                                    fallbackRuleTitle={rec.title || ''}
                                    activePr={activePr}
                                    onPrCreated={setActivePr}
                                    onClose={() => closeAutoFix(evFinding.id)}
                                  />
                                </div>
                              );
                            })}
                          </div>
                          {(() => {
                            const seenKeys = new Set();
                            const readyRecPatches = [];
                            fixableItems.forEach((item) => {
                              const st = autofixStates[item.finding.id];
                              const fc = st?.result?.fixed_code;
                              if (!fc) return;
                              const key = `${cleanRepoFilePath(item.finding.file)}:${item.finding.line}`;
                              if (seenKeys.has(key)) return;
                              seenKeys.add(key);
                              readyRecPatches.push({
                                file_path: item.finding.file,
                                fixed_code: fc,
                                line_number: item.finding.line,
                                start_line: item.finding.line,
                                end_line: item.finding.line,
                                rule_id: item.finding.rule,
                                target_line: item.finding.target_line || '',
                                code_snippet: item.finding.code_snippet || '',
                              });
                            });
                            if (readyRecPatches.length < 2) return null;
                            return (
                              <div className="pt-2">
                                <BatchPatchCommitter
                                  patches={readyRecPatches}
                                  repoUrl={report.git_url || ''}
                                  defaultBaseBranch={report.branch || 'main'}
                                  activePr={activePr}
                                  onPrCreated={setActivePr}
                                />
                              </div>
                            );
                          })()}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ─── Tab 2: Static Analysis ─────────────────────────────────────────── */}
      {activeTab === 'static' && (
        <div className="space-y-8">
          {/* Summary Metric Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-2xs">
              <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Syntax Errors
              </span>
              <p className="text-2xl font-extrabold text-rose-600 mt-1">
                {staticSummary.syntax_errors || astErrors.length || 0}
              </p>
              <span className="text-[11px] text-slate-400">AST parser failures</span>
            </div>

            <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-2xs">
              <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Security Issues
              </span>
              <p className="text-2xl font-extrabold text-orange-600 mt-1">
                {staticSummary.security_issues?.total ?? securityFindings.length}
              </p>
              <span className="text-[11px] text-slate-400">
                High: {staticSummary.security_issues?.high ?? 0} • Med: {staticSummary.security_issues?.medium ?? 0}
              </span>
            </div>

            <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-2xs">
              <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Type Errors
              </span>
              <p className="text-2xl font-extrabold text-indigo-600 mt-1">
                {staticSummary.type_issues ?? typeFindings.length}
              </p>
              <span className="text-[11px] text-slate-400">Mypy type inconsistencies</span>
            </div>

            <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-2xs">
              <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Lint Issues
              </span>
              <p className="text-2xl font-extrabold text-slate-700 mt-1">
                {staticSummary.lint_issues ?? lintFindings.length}
              </p>
              <span className="text-[11px] text-slate-400">Ruff code style & hygiene</span>
            </div>
          </div>

          {/* Git Changes Comparison (if compare mode) */}
          {gitChanges && (
            <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-2xs space-y-3">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <GitBranch className="w-4 h-4 text-purple-600" />
                <span>Revision Diff Summary</span>
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
                <div className="p-3 bg-slate-50 rounded-xl">
                  <span className="text-slate-500">Files Changed</span>
                  <p className="text-base font-bold text-slate-800">
                    {gitChanges.files_changed?.length ?? gitChanges.churn?.files_changed_count ?? gitChanges.file_details?.length ?? 0}
                  </p>
                </div>
                <div className="p-3 bg-slate-50 rounded-xl">
                  <span className="text-slate-500">Insertions</span>
                  <p className="text-base font-bold text-emerald-600">
                    +{gitChanges.insertions ?? gitChanges.churn?.total_lines_added ?? 0}
                  </p>
                </div>
                <div className="p-3 bg-slate-50 rounded-xl">
                  <span className="text-slate-500">Deletions</span>
                  <p className="text-base font-bold text-rose-600">
                    -{gitChanges.deletions ?? gitChanges.churn?.total_lines_deleted ?? 0}
                  </p>
                </div>
                <div className="p-3 bg-slate-50 rounded-xl">
                  <span className="text-slate-500">Commits Ahead</span>
                  <p className="text-base font-bold text-indigo-600">
                    {gitChanges.commits_count ?? gitChanges.commits?.length ?? 1}
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Findings Filter Bar */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-2xs space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <SearchCode className="w-5 h-5 text-indigo-600" />
                <span>Static Inspection Findings ({filteredFindings.length})</span>
              </h3>

              <div className="flex flex-wrap items-center gap-2">
                {/* Search */}
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                  <input
                    type="text"
                    value={findingSearch}
                    onChange={(e) => setFindingSearch(e.target.value)}
                    placeholder="Search message, file, or rule..."
                    className="pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-1 focus:ring-indigo-500 w-48 sm:w-60"
                  />
                </div>

                {/* Tool filter */}
                <select
                  value={toolFilter}
                  onChange={(e) => setToolFilter(e.target.value)}
                  className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none"
                >
                  <option value="all">All Tools ({unifiedFindings.length})</option>
                  <option value="AST Syntax">AST Syntax ({astErrors.length})</option>
                  <option value="Bandit Security">Bandit Security ({securityFindings.length})</option>
                  <option value="Mypy Types">Mypy Types ({typeFindings.length})</option>
                  <option value="Ruff Linter">Ruff Linter ({lintFindings.length})</option>
                </select>

                {/* Severity filter */}
                <select
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none"
                >
                  <option value="all">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>
            </div>

            {/* Findings Table */}
            {filteredFindings.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500 bg-slate-50/50 rounded-xl">
                No findings match the selected criteria.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-slate-100">
                {/* LLM Status Banner */}
                {llmStatus && (
                  <div className={`px-4 py-2 flex items-center gap-2 text-[11px] font-medium border-b ${
                    llmStatus.available
                      ? 'bg-violet-50 text-violet-700 border-violet-100'
                      : 'bg-amber-50 text-amber-700 border-amber-100'
                  }`}>
                    <Sparkles className="w-3.5 h-3.5" />
                    {llmStatus.available
                      ? `AI Auto-Fix powered by ${llmStatus.provider || 'Gemini'} — click ✨ on any finding`
                      : 'AI Auto-Fix not configured — add GEMINI_API_KEY to .env to enable'}
                  </div>
                )}
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase font-semibold">
                    <tr>
                      <th className="px-4 py-3">Tool</th>
                      <th className="px-4 py-3">Severity</th>
                      <th className="px-4 py-3">Location</th>
                      <th className="px-4 py-3">Rule</th>
                      <th className="px-4 py-3">Description</th>
                      <th className="px-4 py-3 text-right">AI Fix</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredFindings.slice(0, findingsLimit).map((finding) => {
                      const fixState = autofixStates[finding.id] || {};
                      return (
                        <React.Fragment key={finding.id}>
                          <tr className="hover:bg-slate-50/70 transition-colors">
                            <td className="px-4 py-3 font-semibold text-slate-700 whitespace-nowrap">
                              {finding.tool}
                            </td>
                            <td className="px-4 py-3 whitespace-nowrap">
                              <StatusBadge status={finding.severity} type="severity" className="text-[10px] py-0.5 px-2" />
                            </td>
                            <td className="px-4 py-3 font-mono text-[11px] text-slate-600 max-w-xs truncate" title={finding.file}>
                              {cleanRepoFilePath(finding.file)}:{finding.line}
                            </td>
                            <td className="px-4 py-3 font-mono text-[11px] font-semibold text-slate-700 whitespace-nowrap">
                              {finding.rule}
                            </td>
                            <td className="px-4 py-3 text-slate-600 max-w-md">
                              {finding.message}
                            </td>
                            <td className="px-4 py-3 text-right whitespace-nowrap">
                              {llmStatus?.available ? (
                                <button
                                  onClick={() => {
                                    if (fixState.open) {
                                      closeAutoFix(finding.id);
                                    } else {
                                      handleAutoFix(finding, {
                                        probability: defectData.probability,
                                        risk_category: defectData.risk_category,
                                        top_features: defectData.explanation?.top_features,
                                      });
                                    }
                                  }}
                                  disabled={fixState.loading}
                                  title="Get SHAP-informed AI fix suggestion"
                                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors ${
                                    fixState.open
                                      ? 'bg-violet-100 text-violet-700 hover:bg-violet-200'
                                      : 'bg-violet-600 text-white hover:bg-violet-700'
                                  } disabled:opacity-60`}
                                >
                                  {fixState.loading ? (
                                    <Loader2 className="w-3 h-3 animate-spin" />
                                  ) : (
                                    <Sparkles className="w-3 h-3" />
                                  )}
                                  {fixState.loading ? 'Thinking…' : fixState.open ? 'Hide' : 'AI Fix'}
                                </button>
                              ) : (
                                <span
                                  title="Configure GEMINI_API_KEY in .env to enable AI fixes"
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-slate-100 text-slate-400 cursor-not-allowed"
                                >
                                  <Sparkles className="w-3 h-3" />
                                  AI Fix
                                </span>
                              )}
                            </td>
                          </tr>

                          {/* ── Expandable AI Fix Panel ── */}
                          {fixState.open && (
                            <tr>
                              <td colSpan={6} className="px-4 pb-4 pt-0 bg-violet-50/40">
                                <div className="border border-violet-200 rounded-xl overflow-hidden">
                                  {/* Header */}
                                  <div className="flex items-center justify-between px-4 py-2.5 bg-violet-100/70 border-b border-violet-200">
                                    <span className="flex items-center gap-1.5 text-[11px] font-bold text-violet-800">
                                      <Sparkles className="w-3.5 h-3.5" />
                                      SHAP-Informed AI Fix — {finding.rule}
                                      <span className="ml-2 px-1.5 py-0.5 rounded bg-violet-200 text-violet-700 text-[10px] font-semibold">
                                        {llmStatus?.provider || 'Gemini'}
                                      </span>
                                    </span>
                                    <button
                                      onClick={() => closeAutoFix(finding.id)}
                                      className="text-violet-500 hover:text-violet-800 transition-colors"
                                    >
                                      <X className="w-3.5 h-3.5" />
                                    </button>
                                  </div>

                                  {fixState.loading && (
                                    <div className="flex items-center gap-2 p-6 text-xs text-violet-700">
                                      <Loader2 className="w-4 h-4 animate-spin" />
                                      Generating SHAP-informed fix suggestion…
                                    </div>
                                  )}

                                  {fixState.error && (
                                    <div className="p-4 text-xs text-rose-700 bg-rose-50 flex items-start gap-2">
                                      <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                                      <div>
                                        <p className="font-semibold">LLM Error</p>
                                        <p className="mt-0.5 text-rose-600">{fixState.error}</p>
                                      </div>
                                    </div>
                                  )}

                                  {fixState.result && (
                                    <div className="p-4 space-y-4 text-xs">
                                      {/* Backend returned success:false — show its error */}
                                      {fixState.result.success === false && fixState.result.error && (
                                        <div className="flex items-start gap-2 text-rose-700 bg-rose-50 rounded-lg p-3">
                                          <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                                          <div>
                                            <p className="font-semibold">AI Fix Error</p>
                                            <p className="mt-0.5 text-rose-600">{fixState.result.error}</p>
                                          </div>
                                        </div>
                                      )}

                                      {/* Why problematic */}
                                      {fixState.result.explanation && (
                                        <div className="space-y-1">
                                          <p className="font-bold text-slate-800 flex items-center gap-1.5">
                                            <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                                            Why This Is Problematic
                                          </p>
                                          <p className="text-slate-600 leading-relaxed pl-5">
                                            {fixState.result.explanation}
                                          </p>
                                        </div>
                                      )}

                                      {/* Fixed code / Diff preview */}
                                      {fixState.result.fixed_code && (
                                        <SuggestedFixView fixedCode={fixState.result.fixed_code} finding={finding} />
                                      )}

                                      {/* Risk rationale */}
                                      {fixState.result.risk_reduction_rationale && (
                                        <div className="space-y-1">
                                          <p className="font-bold text-slate-800 flex items-center gap-1.5">
                                            <Zap className="w-3.5 h-3.5 text-violet-600" />
                                            Why This Reduces Defect Risk
                                          </p>
                                          <p className="text-slate-600 leading-relaxed pl-5">
                                            {fixState.result.risk_reduction_rationale}
                                          </p>
                                        </div>
                                      )}

                                      {/* Fallback: show raw text if sections didn't parse */}
                                      {fixState.result.success &&
                                        !fixState.result.explanation &&
                                        !fixState.result.fixed_code && (
                                        <div className="space-y-1">
                                          <p className="font-bold text-slate-800 flex items-center gap-1.5">
                                            <Sparkles className="w-3.5 h-3.5 text-violet-600" />
                                            AI Suggestion
                                          </p>
                                          <p className="text-slate-600 leading-relaxed whitespace-pre-wrap">
                                            {fixState.result.model_used
                                              ? 'Response received but sections could not be parsed. Please retry.'
                                              : 'No content returned.'}
                                          </p>
                                        </div>
                                      )}

                                      {/* SHAP badge */}
                                      {fixState.result.shap_informed && (
                                        <div className="flex items-center gap-2 pt-1">
                                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-violet-100 text-violet-700 text-[10px] font-semibold">
                                            <Sparkles className="w-2.5 h-2.5" />
                                            SHAP-informed
                                          </span>
                                          <span className="text-[10px] text-slate-400">
                                            Fix generated with awareness of ML defect risk features
                                          </span>
                                        </div>
                                      )}

                                      {/* One-Click Patch Committer to GitHub */}
                                      {fixState.result?.fixed_code && (
                                        <PatchCommitter
                                          filePath={finding.file || ''}
                                          fixedCode={fixState.result.fixed_code}
                                          ruleId={finding.rule || ''}
                                          repoUrl={report.git_url || ''}
                                          lineNumber={finding.line || null}
                                          targetLine={finding.target_line || ''}
                                          codeSnippet={finding.code_snippet || ''}
                                          activePr={activePr}
                                          onPrCreated={setActivePr}
                                        />
                                      )}
                                    </div>
                                  )}
                                </div>
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
                {filteredFindings.length > findingsLimit && (
                  <div className="flex items-center justify-between px-4 py-3 bg-slate-50 border-t border-slate-200 text-xs text-slate-600">
                    <span>
                      Showing {findingsLimit} of {filteredFindings.length} findings
                    </span>
                    <button
                      type="button"
                      onClick={() => setFindingsLimit((prev) => prev + 100)}
                      className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-semibold text-slate-700 cursor-pointer"
                    >
                      Show 100 more
                    </button>
                  </div>
                )}
              </div>
            )}

            {(() => {
              const seenStatic = new Set();
              const readyStaticPatches = [];
              unifiedFindings.forEach((f) => {
                const st = autofixStates[f.id];
                const fc = st?.result?.fixed_code;
                if (!fc) return;
                const key = `${cleanRepoFilePath(f.file)}:${f.line}`;
                if (seenStatic.has(key)) return;
                seenStatic.add(key);
                readyStaticPatches.push({
                  file_path: f.file,
                  fixed_code: fc,
                  line_number: f.line,
                  start_line: f.line,
                  end_line: f.line,
                  rule_id: f.rule,
                  target_line: f.target_line || '',
                  code_snippet: f.code_snippet || '',
                });
              });
              if (readyStaticPatches.length < 2) return null;
              return (
                <div className="pt-2 border-t border-slate-100">
                  <BatchPatchCommitter
                    patches={readyStaticPatches}
                    repoUrl={report.git_url || ''}
                    defaultBaseBranch={report.branch || 'main'}
                    activePr={activePr}
                    onPrCreated={setActivePr}
                  />
                </div>
              );
            })()}
          </div>

          {/* Complexity Metrics Table (Radon) */}
          {metricsData.files && Object.keys(metricsData.files).length > 0 && (
            <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-2xs space-y-4">
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <Layers className="w-5 h-5 text-indigo-600" />
                <span>Code Complexity & Maintainability Metrics (Radon)</span>
              </h3>

              <div className="overflow-x-auto rounded-xl border border-slate-100">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase font-semibold">
                    <tr>
                      <th className="px-4 py-3">File</th>
                      <th className="px-4 py-3">LOC</th>
                      <th className="px-4 py-3">Avg Complexity</th>
                      <th className="px-4 py-3">Max Complexity</th>
                      <th className="px-4 py-3">Maintainability Index</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {Object.entries(metricsData.files).slice(0, metricsLimit).map(([fileName, met]) => (
                      <tr key={fileName} className="hover:bg-slate-50/70 transition-colors font-mono">
                        <td className="px-4 py-3 font-semibold text-slate-800 truncate max-w-xs" title={fileName}>
                          {fileName}
                        </td>
                        <td className="px-4 py-3 text-slate-600">{met.loc ?? met.sloc ?? '—'}</td>
                        <td className="px-4 py-3 text-slate-600">{met.complexity_avg ?? met.average_complexity ?? '—'}</td>
                        <td className="px-4 py-3">
                          <span
                            className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                              (met.complexity_max || 0) > 10
                                ? 'bg-rose-50 text-rose-700'
                                : 'bg-emerald-50 text-emerald-700'
                            }`}
                          >
                            {met.complexity_max ?? met.max_complexity ?? '—'}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                              (met.maintainability_index || 100) < 65
                                ? 'bg-amber-50 text-amber-700'
                                : 'bg-emerald-50 text-emerald-700'
                            }`}
                          >
                            {typeof met.maintainability_index === 'number'
                              ? met.maintainability_index.toFixed(1)
                              : '—'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {Object.keys(metricsData.files).length > metricsLimit && (
                  <div className="flex items-center justify-between px-4 py-3 bg-slate-50 border-t border-slate-200 text-xs text-slate-600">
                    <span>
                      Showing {metricsLimit} of {Object.keys(metricsData.files).length} files
                    </span>
                    <button
                      type="button"
                      onClick={() => setMetricsLimit((prev) => prev + 100)}
                      className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-semibold text-slate-700 cursor-pointer"
                    >
                      Show 100 more
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ─── Tab 3: Defect Prediction ───────────────────────────────────────── */}
      {activeTab === 'defect' && (
        <div className="space-y-6">
          <div className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200/80 shadow-2xs space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-100">
              <div>
                <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
                  <Cpu className="w-5 h-5 text-indigo-600" />
                  <span>Defect Risk Prediction</span>
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  ML model estimate of latent bug probability within this repository commit.
                </p>
              </div>

              <StatusBadge status={defectData.risk_category || 'unavailable'} type="risk" />
            </div>

            {defectData.probability === null || defectData.probability === undefined ? (
              <div className="p-8 text-center space-y-3 bg-slate-50/70 rounded-2xl border border-dashed border-slate-200">
                <HelpCircle className="w-10 h-10 text-slate-400 mx-auto" />
                <h3 className="text-base font-semibold text-slate-800">
                  Defect Prediction Unavailable
                </h3>
                <p className="text-xs text-slate-500 max-w-md mx-auto">
                  {defectData.error ||
                    'Model weights have not been trained or extracted project features were insufficient to perform inference.'}
                </p>
              </div>
            ) : (
              <div className="space-y-8">
                {/* Risk Gauge & Summary */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6 items-center">
                  <div className="p-6 bg-slate-50/80 rounded-2xl border border-slate-200/70 text-center space-y-2">
                    <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Predicted Defect Likelihood
                    </span>
                    <div className="text-4xl sm:text-5xl font-extrabold text-slate-900 tracking-tight">
                      {defectData.probability > 0 && defectData.probability < 0.001
                        ? '< 0.1%'
                        : `${((defectData.probability || 0) * 100).toFixed(1)}%`}
                    </div>
                    <div className="w-full bg-slate-200 rounded-full h-2.5 overflow-hidden mt-2">
                      <div
                        className={`h-2.5 rounded-full ${
                          defectData.probability > 0.7
                            ? 'bg-rose-500'
                            : defectData.probability > 0.4
                            ? 'bg-amber-500'
                            : 'bg-emerald-500'
                        }`}
                        style={{ width: `${Math.min(100, Math.max(defectData.probability > 0 ? 3 : 0, (defectData.probability || 0) * 100))}%` }}
                      />
                    </div>
                  </div>

                  <div className="md:col-span-2 space-y-3 text-xs text-slate-600">
                    <div className="grid grid-cols-2 gap-3">
                      <div className="p-3 bg-white rounded-xl border border-slate-200">
                        <span className="text-slate-400 font-semibold block uppercase text-[10px]">Model Used</span>
                        <span className="font-bold text-slate-800 font-mono text-sm">
                          {defectData.model_name && defectData.model_name !== 'best_model'
                            ? defectData.model_name
                            : 'Random Forest'}
                        </span>
                      </div>
                      <div className="p-3 bg-white rounded-xl border border-slate-200">
                        <span className="text-slate-400 font-semibold block uppercase text-[10px]">Risk Tier</span>
                        <span className="font-bold text-slate-800 capitalize text-sm">
                          {defectData.risk_category || 'Moderate'}
                        </span>
                      </div>
                    </div>

                    <p className="text-slate-500 leading-relaxed pt-1">
                      This probability represents statistical risk calculated from churn metrics, code entropy, and AST patterns.
                    </p>
                  </div>
                </div>

                {/* Top Contributing Features */}
                {defectData.explanation?.top_features && defectData.explanation.top_features.length > 0 && (
                  <div className="space-y-4">
                    <h3 className="text-sm font-bold text-slate-900">
                      Top Contributing Predictive Features (SHAP / Feature Importance)
                    </h3>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {defectData.explanation.top_features.map((feat, i) => (
                        <div
                          key={i}
                          className="p-4 bg-white rounded-xl border border-slate-200/80 flex items-center justify-between"
                        >
                          <div>
                            <div className="text-xs font-bold text-slate-800 font-mono">
                              {feat.feature_name}
                            </div>
                            <div className="text-[11px] text-slate-500">
                              Value: <span className="font-semibold text-slate-700">{feat.feature_value ?? '—'}</span>
                            </div>
                          </div>

                          <div className="text-right">
                            <span
                              className={`text-xs font-bold px-2 py-0.5 rounded ${
                                feat.direction === 'increases_risk'
                                  ? 'bg-rose-50 text-rose-700'
                                  : 'bg-emerald-50 text-emerald-700'
                              }`}
                            >
                              {feat.direction === 'increases_risk' ? '+ Risk' : '- Risk'}
                            </span>
                            <div className="text-[10px] text-slate-400 mt-1 font-mono">
                              Impact: {feat.contribution ? feat.contribution.toFixed(3) : '—'}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Limitations Disclaimer */}
                <div className="p-4 bg-amber-50/80 border border-amber-200 rounded-xl text-amber-900 text-xs flex items-start gap-3">
                  <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <strong className="font-semibold">Model Limitations:</strong> ML defect prediction operates on
                    statistical correlations. A high score suggests prioritizing thorough unit testing and code review;
                    it does not guarantee that a defect is definitely present or that a low score is completely free of bugs.
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ─── Tab 4: CI/CD Failure Prediction ───────────────────────────────── */}
      {activeTab === 'cicd' && (
        <div className="space-y-6">
          <div className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200/80 shadow-2xs space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-100">
              <div>
                <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
                  <BarChart3 className="w-5 h-5 text-indigo-600" />
                  <span>CI/CD Pipeline Failure Prediction</span>
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Estimates the probability that automated CI/CD builds or unit tests will break for this revision.
                </p>
              </div>

              <StatusBadge status={cicdData.risk_category || 'unavailable'} type="risk" />
            </div>

            {cicdData.probability === null || cicdData.probability === undefined ? (
              <div className="p-8 text-center space-y-3 bg-slate-50/70 rounded-2xl border border-dashed border-slate-200">
                <HelpCircle className="w-10 h-10 text-slate-400 mx-auto" />
                <h3 className="text-base font-semibold text-slate-800">
                  CI/CD Risk Prediction Unavailable
                </h3>
                <p className="text-xs text-slate-500 max-w-md mx-auto">
                  {cicdData.error ||
                    'CI/CD model weights are not loaded or commit change history is insufficient for prediction.'}
                </p>
              </div>
            ) : (
              <div className="space-y-8">
                {/* Risk Gauge */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6 items-center">
                  <div className="p-6 bg-slate-50/80 rounded-2xl border border-slate-200/70 text-center space-y-2">
                    <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      CI/CD Build Failure Probability
                    </span>
                    <div className="text-4xl sm:text-5xl font-extrabold text-slate-900 tracking-tight">
                      {(cicdData.probability * 100).toFixed(1)}%
                    </div>
                    <div className="w-full bg-slate-200 rounded-full h-2.5 overflow-hidden mt-2">
                      <div
                        className={`h-2.5 rounded-full ${
                          cicdData.probability > 0.6
                            ? 'bg-rose-500'
                            : cicdData.probability > 0.3
                            ? 'bg-amber-500'
                            : 'bg-emerald-500'
                        }`}
                        style={{ width: `${Math.min(100, cicdData.probability * 100)}%` }}
                      />
                    </div>
                  </div>

                  <div className="md:col-span-2 space-y-3 text-xs text-slate-600">
                    <div className="grid grid-cols-2 gap-3">
                      <div className="p-3 bg-white rounded-xl border border-slate-200">
                        <span className="text-slate-400 font-semibold block uppercase text-[10px]">Model</span>
                        <span className="font-bold text-slate-800 font-mono text-sm">
                          {cicdData.model_name || 'GradientBoostingClassifier'}
                        </span>
                      </div>
                      <div className="p-3 bg-white rounded-xl border border-slate-200">
                        <span className="text-slate-400 font-semibold block uppercase text-[10px]">Failure Risk</span>
                        <span className="font-bold text-slate-800 capitalize text-sm">
                          {cicdData.risk_category || 'Low'}
                        </span>
                      </div>
                    </div>

                    <p className="text-slate-500 leading-relaxed pt-1">
                      Derived from historical build metrics, commit size, modified test suites, and dispersion of changes across modules.
                    </p>
                    {cicdData.ci_history_source === 'github_actions' ? (
                      <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-medium">
                        Live GitHub Actions history ({cicdData.ci_history_builds || 0} completed workflow runs)
                      </div>
                    ) : (
                      <div className="p-2.5 rounded-lg bg-amber-50/90 border border-amber-200 text-amber-900 text-[11px] leading-snug">
                        {(cicdData.warnings || []).find((w) =>
                          /historical ci|github actions|rate limit/i.test(String(w))
                        ) ||
                          'No live GitHub Actions history available for this run (using 0 defaults). If running on Render without GITHUB_TOKEN, GitHub API rate limits may apply.'}
                      </div>
                    )}
                  </div>
                </div>

                {/* Contributing Features */}
                {cicdData.explanation?.top_features && cicdData.explanation.top_features.length > 0 && (
                  <div className="space-y-4">
                    <h3 className="text-sm font-bold text-slate-900">
                      Predictive Features Driving CI/CD Risk
                    </h3>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {cicdData.explanation.top_features.map((feat, i) => (
                        <div
                          key={i}
                          className="p-4 bg-white rounded-xl border border-slate-200/80 flex items-center justify-between"
                        >
                          <div>
                            <div className="text-xs font-bold text-slate-800 font-mono">
                              {feat.feature_name}
                            </div>
                            <div className="text-[11px] text-slate-500">
                              Value: <span className="font-semibold text-slate-700">{feat.feature_value ?? '—'}</span>
                            </div>
                          </div>

                          <div className="text-right">
                            <span
                              className={`text-xs font-bold px-2 py-0.5 rounded ${
                                feat.direction === 'increases_risk'
                                  ? 'bg-rose-50 text-rose-700'
                                  : 'bg-emerald-50 text-emerald-700'
                              }`}
                            >
                              {feat.direction === 'increases_risk' ? '+ Risk' : '- Risk'}
                            </span>
                            <div className="text-[10px] text-slate-400 mt-1 font-mono">
                              Impact: {feat.contribution ? feat.contribution.toFixed(3) : '—'}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Recommended Actions to Fix Build Issues */}
                {(() => {
                  const featList = cicdData.explanation?.top_features || [];
                  const hasPrevFail = featList.some(
                    (f) =>
                      ['prev_build_failed', 'consecutive_failures'].includes(f.feature_name) &&
                      Number(f.feature_value) > 0
                  );
                  const hasRecentFails = featList.some(
                    (f) => f.feature_name === 'recent_failure_count' && Number(f.feature_value) > 0
                  );
                  const staticIssueFeat = featList.find(
                    (f) =>
                      ['static_quality_issues', 'syntax_errors'].includes(f.feature_name) &&
                      Number(f.feature_value) > 0
                  );
                  const failedRuns = cicdData.recent_failed_runs || [];
                  const actionSteps = [];

                  if (hasPrevFail) {
                    actionSteps.push(
                      'Inspect the failing GitHub Actions run logs below (e.g. broken PR branches, failed tests, or action_required checks) and fix or revert the breaking commit before pushing new changes.'
                    );
                  }
                  if (hasRecentFails) {
                    actionSteps.push(
                      'Audit flaky tests, outdated CI dependency pins, and workflow permissions/timeouts across recent workflow runs.'
                    );
                  }
                  if (staticIssueFeat) {
                    actionSteps.push(
                      `Resolve the ${staticIssueFeat.feature_value} flagged static quality/syntax issue(s) locally first using AI Auto-Fix in the Recommendations or Static Analysis tab.`
                    );
                  }

                  if (!cicdData.recommendation && actionSteps.length === 0 && failedRuns.length === 0) {
                    return null;
                  }

                  return (
                    <div className="p-5 bg-indigo-50/60 border border-indigo-200/80 rounded-2xl space-y-4">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <h3 className="text-sm font-bold text-indigo-950 flex items-center gap-2">
                          <Lightbulb className="w-4 h-4 text-indigo-600" />
                          <span>Recommended Actions to Fix Build Issues</span>
                        </h3>
                        {staticIssueFeat && (
                          <button
                            type="button"
                            onClick={() => setActiveTab('static')}
                            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-[11px] font-semibold cursor-pointer self-start sm:self-auto"
                          >
                            Review Static Issues ({staticIssueFeat.feature_value})
                          </button>
                        )}
                      </div>

                      {cicdData.recommendation && (
                        <p className="text-xs font-medium text-indigo-950 leading-relaxed">
                          {cicdData.recommendation}
                        </p>
                      )}

                      {actionSteps.length > 0 && (
                        <ul className="space-y-1.5 text-xs text-indigo-900 list-disc pl-5">
                          {actionSteps.map((step, i) => (
                            <li key={i} className="leading-relaxed">
                              {step}
                            </li>
                          ))}
                        </ul>
                      )}

                      {failedRuns.length > 0 && (
                        <div className="pt-2 border-t border-indigo-200/70 space-y-2">
                          <div className="text-[11px] font-semibold text-indigo-800 uppercase tracking-wider">
                            Recent Failing GitHub Actions Runs ({failedRuns.length})
                          </div>
                          <div className="space-y-1.5">
                            {failedRuns.map((run, i) => (
                              <div
                                key={i}
                                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-3 py-2 bg-white rounded-lg border border-indigo-100 text-xs"
                              >
                                <div className="min-w-0 space-y-0.5">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="font-semibold text-slate-800">{run.name || 'CI'}</span>
                                    <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase bg-rose-100 text-rose-700">
                                      {run.conclusion || 'failure'}
                                    </span>
                                    {run.branch && (
                                      <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 truncate max-w-xs">
                                        {run.branch}
                                      </span>
                                    )}
                                  </div>
                                  {run.title && run.title !== run.name && (
                                    <p className="text-[11px] text-slate-500 truncate">{run.title}</p>
                                  )}
                                </div>
                                {run.html_url && (
                                  <a
                                    href={run.html_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 flex-shrink-0"
                                  >
                                    View Logs
                                    <ExternalLink className="w-3 h-3" />
                                  </a>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })()}

                {/* Note */}
                <div className="p-4 bg-blue-50/70 border border-blue-200 rounded-xl text-blue-900 text-xs">
                  <strong className="font-semibold">Continuous Integration Context:</strong> Predictions should be used
                  to run fast local test subsets or prioritize pull request reviews before triggering expensive cloud CI runners.
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default AnalysisReportPage;
