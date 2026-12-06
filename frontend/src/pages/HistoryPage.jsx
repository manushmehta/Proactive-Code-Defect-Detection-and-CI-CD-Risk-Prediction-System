import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  History,
  Filter,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Clock,
  PlayCircle,
  RefreshCw,
  AlertCircle,
  FolderGit2,
} from 'lucide-react';
import { getAnalysisHistory, getProjects, formatISTDate } from '../api/client';
import StatusBadge from '../components/StatusBadge';
import LoadingSpinner from '../components/LoadingSpinner';

export const HistoryPage = () => {
  const [runs, setRuns] = useState([]);
  const [projects, setProjects] = useState([]);
  const [selectedProject, setSelectedProject] = useState('all');
  const [page, setPage] = useState(1);
  const [pageSize] = useState(15);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const loadData = async (currentPage = page, projectId = selectedProject, isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError('');

    try {
      const params = {
        page: currentPage,
        page_size: pageSize,
      };
      if (projectId && projectId !== 'all') {
        params.project_id = projectId;
      }

      const [historyRes, projectsRes] = await Promise.all([
        getAnalysisHistory(params),
        getProjects(),
      ]);

      setRuns(historyRes.runs || []);
      setTotal(historyRes.total || 0);
      setProjects(projectsRes || []);
    } catch (err) {
      console.error('Failed to load history:', err);
      setError('Failed to retrieve analysis history.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadData(page, selectedProject);
  }, [page, selectedProject]);

  const handleProjectFilterChange = (e) => {
    const val = e.target.value;
    setSelectedProject(val);
    setPage(1);
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
            Analysis History
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Review past static scans, defect forecasts, and CI/CD evaluations across all your projects.
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Project Filter */}
          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-slate-400" />
            <select
              value={selectedProject}
              onChange={handleProjectFilterChange}
              className="text-xs px-3 py-2 rounded-lg border border-slate-300 bg-white font-medium text-slate-700 focus:outline-none focus:ring-1 focus:ring-indigo-500 shadow-2xs"
            >
              <option value="all">All Projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.project_name}
                </option>
              ))}
            </select>
          </div>

          <button
            onClick={() => loadData(page, selectedProject, true)}
            disabled={refreshing}
            className="p-2 text-slate-600 hover:text-slate-900 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors shadow-2xs"
            title="Refresh History"
          >
            <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl flex items-center justify-between text-rose-700 text-sm">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-5 h-5 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            onClick={() => loadData(page, selectedProject)}
            className="text-xs font-bold underline hover:no-underline"
          >
            Retry
          </button>
        </div>
      )}

      {loading ? (
        <div className="min-h-[40vh] flex items-center justify-center">
          <LoadingSpinner size="lg" text="Loading historical runs..." />
        </div>
      ) : runs.length === 0 ? (
        <div className="bg-white rounded-2xl border border-dashed border-slate-300 p-12 text-center space-y-4">
          <div className="w-12 h-12 rounded-full bg-indigo-50 text-indigo-600 flex items-center justify-center mx-auto">
            <History className="w-6 h-6" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-bold text-slate-800">No analysis runs found</h3>
            <p className="text-xs text-slate-500 max-w-sm mx-auto">
              {selectedProject !== 'all'
                ? 'No analysis runs matching the selected project filter.'
                : 'You have not executed any code analysis runs yet.'}
            </p>
          </div>
          <Link
            to="/new-analysis"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 transition-colors shadow-xs"
          >
            <span>Start an Analysis</span>
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-2xs overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50/80 border-b border-slate-200 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  <tr>
                    <th className="px-6 py-3.5">Project</th>
                    <th className="px-6 py-3.5">Status</th>
                    <th className="px-6 py-3.5">Mode</th>
                    <th className="px-6 py-3.5">Started At</th>
                    <th className="px-6 py-3.5">Duration</th>
                    <th className="px-6 py-3.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {runs.map((run) => (
                    <tr key={run.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="px-6 py-4 font-semibold text-slate-900">
                        <Link
                          to={`/report/${run.id}`}
                          className="hover:text-indigo-600 transition-colors"
                        >
                          {run.project_name}
                        </Link>
                      </td>
                      <td className="px-6 py-4">
                        <StatusBadge status={run.status} />
                      </td>
                      <td className="px-6 py-4">
                        <span className="capitalize px-2 py-0.5 rounded text-xs bg-slate-100 text-slate-700 font-medium">
                          {run.analysis_mode || 'full'}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-500">
                        {run.started_at ? formatISTDate(run.started_at) : '—'}
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-500">
                        {run.duration_seconds !== null && run.duration_seconds !== undefined
                          ? `${run.duration_seconds.toFixed(1)}s`
                          : '—'}
                      </td>
                      <td className="px-6 py-4 text-right">
                        <Link
                          to={`/report/${run.id}`}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                        >
                          <span>View Report</span>
                          <ArrowRight className="w-3.5 h-3.5" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Pagination Controls */}
          <div className="flex items-center justify-between px-2 pt-2 text-xs text-slate-500">
            <div>
              Showing <span className="font-semibold text-slate-700">{(page - 1) * pageSize + 1}</span> to{' '}
              <span className="font-semibold text-slate-700">
                {Math.min(page * pageSize, total)}
              </span>{' '}
              of <span className="font-semibold text-slate-700">{total}</span> runs
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page <= 1}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 bg-white font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed shadow-2xs"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Previous</span>
              </button>

              <span className="font-semibold text-slate-700 px-2">
                Page {page} of {totalPages}
              </span>

              <button
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page >= totalPages}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 bg-white font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed shadow-2xs"
              >
                <span>Next</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default HistoryPage;
