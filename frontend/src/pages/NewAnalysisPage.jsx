import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  GitBranch,
  Upload,
  FileArchive,
  Layers,
  ArrowRight,
  AlertCircle,
  CheckCircle2,
  GitCommit,
  Loader2,
  FolderPlus,
  Info,
} from 'lucide-react';
import { createProject, uploadZipProject, startAnalysis, getProjects } from '../api/client';

export const NewAnalysisPage = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const preselectedProjectId = searchParams.get('projectId');

  const [existingProjects, setExistingProjects] = useState([]);
  const [useExisting, setUseExisting] = useState(Boolean(preselectedProjectId));
  const [selectedProjectId, setSelectedProjectId] = useState(preselectedProjectId || '');

  // Form State
  const [projectName, setProjectName] = useState('');
  const [sourceType, setSourceType] = useState('git_url'); // 'git_url' | 'zip_upload'
  const [gitUrl, setGitUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [zipFile, setZipFile] = useState(null);

  // Analysis mode
  const [analysisMode, setAnalysisMode] = useState('full'); // 'full' | 'compare'
  const [baseCommit, setBaseCommit] = useState('');
  const [headCommit, setHeadCommit] = useState('');

  // UI state
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [dragActive, setDragActive] = useState(false);

  useEffect(() => {
    const fetchExisting = async () => {
      try {
        const list = await getProjects();
        setExistingProjects(list || []);
        if (preselectedProjectId) {
          const match = (list || []).find((p) => p.id === preselectedProjectId);
          if (match) {
            setSelectedProjectId(match.id);
            setProjectName(match.project_name);
            setUseExisting(true);
          }
        }
      } catch (err) {
        console.warn('Failed to load existing projects:', err);
      }
    };
    fetchExisting();
  }, [preselectedProjectId]);

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      if (file.name.endsWith('.zip')) {
        setZipFile(file);
        if (!projectName) {
          setProjectName(file.name.replace(/\.zip$/i, ''));
        }
        setError('');
      } else {
        setError('Please drop a valid .zip file archive containing Python source code.');
      }
    }
  };

  const handleFileInput = (e) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      if (file.name.endsWith('.zip')) {
        setZipFile(file);
        if (!projectName) {
          setProjectName(file.name.replace(/\.zip$/i, ''));
        }
        setError('');
      } else {
        setError('Please upload a valid .zip file archive.');
      }
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    // Validation
    if (!useExisting && !projectName.trim()) {
      setError('Please provide a Project Name.');
      return;
    }

    if (useExisting && !selectedProjectId) {
      setError('Please select an existing project.');
      return;
    }

    if (!useExisting && sourceType === 'git_url') {
      if (!gitUrl.trim()) {
        setError('Please provide a Git repository URL.');
        return;
      }
      if (
        !gitUrl.startsWith('https://') &&
        !gitUrl.startsWith('http://') &&
        !gitUrl.startsWith('git@')
      ) {
        setError('Git repository URL must start with https://, http://, or git@.');
        return;
      }
    }

    if (!useExisting && sourceType === 'zip_upload' && !zipFile) {
      setError('Please select or drop a ZIP archive to upload.');
      return;
    }

    if (analysisMode === 'compare') {
      if (!baseCommit.trim() || !headCommit.trim()) {
        setError('Both Base Commit and Head Commit hashes/revisions are required for revision comparison.');
        return;
      }
    }

    setSubmitting(true);

    try {
      let targetProjectId = selectedProjectId;

      // 1. Create or upload project if not using existing
      if (!useExisting) {
        if (sourceType === 'git_url') {
          const newProj = await createProject({
            project_name: projectName.trim(),
            source_type: 'git_url',
            git_url: gitUrl.trim(),
            branch: branch.trim() || 'main',
          });
          targetProjectId = newProj.id;
        } else {
          const zipProj = await uploadZipProject(projectName.trim(), zipFile);
          targetProjectId = zipProj.id;
        }
      }

      // 2. Start the analysis run (all 4 modules execute automatically)
      const analysisPayload = {
        project_id: targetProjectId,
        analysis_mode: analysisMode,
        base_commit: analysisMode === 'compare' ? baseCommit.trim() : null,
        head_commit: analysisMode === 'compare' ? headCommit.trim() : null,
      };

      const startRes = await startAnalysis(analysisPayload);
      const runId = startRes.id;

      // Redirect immediately to the report view for polling and monitoring
      navigate(`/report/${runId}`);
    } catch (err) {
      console.error('Submission failed:', err);
      const message =
        err.response?.data?.detail ||
        (typeof err.response?.data === 'string' ? err.response?.data : null) ||
        'Failed to start analysis. Please review your settings and try again.';
      setError(message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-8 py-4">
      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
          New Analysis Run
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Submit your Python codebase to perform static analysis, predict defect likelihood, and calculate CI/CD risk.
        </p>
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl flex items-start gap-3 text-rose-700 text-sm">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* ─── Project Selection / Creation ───────────────────────────────────── */}
        <div className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200/80 shadow-2xs space-y-6">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <FolderPlus className="w-5 h-5 text-indigo-600" />
              <span>Project Source</span>
            </h2>

            {existingProjects.length > 0 && (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setUseExisting(false)}
                  className={`text-xs px-3 py-1.5 rounded-lg font-medium transition-colors ${
                    !useExisting ? 'bg-indigo-50 text-indigo-700' : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  New Project
                </button>
                <button
                  type="button"
                  onClick={() => setUseExisting(true)}
                  className={`text-xs px-3 py-1.5 rounded-lg font-medium transition-colors ${
                    useExisting ? 'bg-indigo-50 text-indigo-700' : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  Existing Project
                </button>
              </div>
            )}
          </div>

          {useExisting ? (
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-2">
                Select Registered Project
              </label>
              <select
                value={selectedProjectId}
                onChange={(e) => setSelectedProjectId(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">-- Choose a project --</option>
                {existingProjects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.project_name} ({p.source_type === 'git_url' ? p.git_url : 'ZIP Archive'})
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div className="space-y-5">
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                  Project Name
                </label>
                <input
                  type="text"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  placeholder="e.g., fastapi-microservice"
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-slate-50/50"
                />
              </div>

              {/* Source Type Toggle */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-2">
                  Source Type
                </label>
                <div className="grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => setSourceType('git_url')}
                    className={`p-3.5 rounded-xl border text-left flex items-center gap-3 transition-all ${
                      sourceType === 'git_url'
                        ? 'border-indigo-600 bg-indigo-50/50 text-indigo-900 shadow-2xs'
                        : 'border-slate-200 hover:border-slate-300 text-slate-600 bg-white'
                    }`}
                  >
                    <GitBranch className={`w-5 h-5 ${sourceType === 'git_url' ? 'text-indigo-600' : 'text-slate-400'}`} />
                    <div>
                      <div className="text-sm font-semibold">Git Repository</div>
                      <div className="text-[11px] text-slate-500">GitHub, GitLab, or remote git URL</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setSourceType('zip_upload')}
                    className={`p-3.5 rounded-xl border text-left flex items-center gap-3 transition-all ${
                      sourceType === 'zip_upload'
                        ? 'border-indigo-600 bg-indigo-50/50 text-indigo-900 shadow-2xs'
                        : 'border-slate-200 hover:border-slate-300 text-slate-600 bg-white'
                    }`}
                  >
                    <Upload className={`w-5 h-5 ${sourceType === 'zip_upload' ? 'text-indigo-600' : 'text-slate-400'}`} />
                    <div>
                      <div className="text-sm font-semibold">Upload ZIP</div>
                      <div className="text-[11px] text-slate-500">Local project archive (.zip)</div>
                    </div>
                  </button>
                </div>
              </div>

              {/* Git URL Inputs */}
              {sourceType === 'git_url' ? (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-1">
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                      Git Repository URL
                    </label>
                    <input
                      type="url"
                      value={gitUrl}
                      onChange={(e) => setGitUrl(e.target.value)}
                      placeholder="https://github.com/org/repo.git"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-slate-50/50 font-mono text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                      Branch / Tag
                    </label>
                    <input
                      type="text"
                      value={branch}
                      onChange={(e) => setBranch(e.target.value)}
                      placeholder="main"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-slate-50/50"
                    />
                  </div>
                </div>
              ) : (
                /* ZIP Drop Zone */
                <div
                  onDragEnter={handleDrag}
                  onDragLeave={handleDrag}
                  onDragOver={handleDrag}
                  onDrop={handleDrop}
                  className={`border-2 border-dashed rounded-xl p-8 text-center transition-all ${
                    dragActive
                      ? 'border-indigo-600 bg-indigo-50/60'
                      : zipFile
                      ? 'border-emerald-500 bg-emerald-50/30'
                      : 'border-slate-300 hover:border-slate-400 bg-slate-50/50'
                  }`}
                >
                  <input
                    type="file"
                    id="zip-upload-input"
                    accept=".zip"
                    onChange={handleFileInput}
                    className="hidden"
                  />
                  <label htmlFor="zip-upload-input" className="cursor-pointer block space-y-2">
                    {zipFile ? (
                      <div className="space-y-1">
                        <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
                        <p className="text-sm font-semibold text-slate-800">{zipFile.name}</p>
                        <p className="text-xs text-slate-500">
                          {(zipFile.size / (1024 * 1024)).toFixed(2)} MB • Click or drag to replace
                        </p>
                      </div>
                    ) : (
                      <div className="space-y-2">
                        <FileArchive className="w-10 h-10 text-indigo-600 mx-auto" />
                        <div>
                          <p className="text-sm font-semibold text-slate-800">
                            Drop your project ZIP file here, or{' '}
                            <span className="text-indigo-600 underline">browse</span>
                          </p>
                          <p className="text-xs text-slate-500 mt-1">
                            Must contain Python (.py) source files (Max 100MB)
                          </p>
                        </div>
                      </div>
                    )}
                  </label>
                </div>
              )}
            </div>
          )}
        </div>

        {/* ─── Analysis Mode ──────────────────────────────────────────────────── */}
        <div className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200/80 shadow-2xs space-y-5">
          <div className="pb-3 border-b border-slate-100">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Layers className="w-5 h-5 text-indigo-600" />
              <span>Analysis Mode</span>
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Choose between inspecting the entire repository or comparing two git commit revisions.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <button
              type="button"
              onClick={() => setAnalysisMode('full')}
              className={`p-4 rounded-xl border text-left flex items-start gap-3 transition-all ${
                analysisMode === 'full'
                  ? 'border-indigo-600 bg-indigo-50/50 text-indigo-900 shadow-2xs'
                  : 'border-slate-200 hover:border-slate-300 text-slate-600 bg-white'
              }`}
            >
              <div className="p-2 bg-indigo-100 text-indigo-700 rounded-lg shrink-0 mt-0.5">
                <Layers className="w-4 h-4" />
              </div>
              <div>
                <div className="text-sm font-bold">Full Analysis (Default)</div>
                <div className="text-xs text-slate-500 mt-1">
                  Comprehensive audit across all Python files in the current repository revision.
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setAnalysisMode('compare')}
              className={`p-4 rounded-xl border text-left flex items-start gap-3 transition-all ${
                analysisMode === 'compare'
                  ? 'border-indigo-600 bg-indigo-50/50 text-indigo-900 shadow-2xs'
                  : 'border-slate-200 hover:border-slate-300 text-slate-600 bg-white'
              }`}
            >
              <div className="p-2 bg-purple-100 text-purple-700 rounded-lg shrink-0 mt-0.5">
                <GitCommit className="w-4 h-4" />
              </div>
              <div>
                <div className="text-sm font-bold">Compare Revisions</div>
                <div className="text-xs text-slate-500 mt-1">
                  Analyze delta between two commits (Base vs Head) to predict PR impact.
                </div>
              </div>
            </button>
          </div>

          {/* Compare Revisions Commit Hashes */}
          {analysisMode === 'compare' && (
            <div className="pt-2 p-4 bg-slate-50 rounded-xl border border-slate-200/80 space-y-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                <GitCommit className="w-4 h-4 text-purple-600" />
                <span>Specify Revision Hashes or Branches</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">
                    Base Commit (e.g., HEAD~1 or origin/main)
                  </label>
                  <input
                    type="text"
                    value={baseCommit}
                    onChange={(e) => setBaseCommit(e.target.value)}
                    placeholder="e.g., main or commit-hash-1"
                    className="w-full px-3 py-2 text-xs font-mono rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">
                    Head Commit (e.g., HEAD or feature-branch)
                  </label>
                  <input
                    type="text"
                    value={headCommit}
                    onChange={(e) => setHeadCommit(e.target.value)}
                    placeholder="e.g., feature/pr-branch or commit-hash-2"
                    className="w-full px-3 py-2 text-xs font-mono rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
                  />
                </div>
              </div>
            </div>
          )}

          {/* Module execution notice: all modules run automatically */}
          <div className="p-3.5 bg-blue-50/70 border border-blue-200/80 rounded-xl flex items-start gap-3 text-blue-900 text-xs">
            <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
            <span>
              All 4 analysis engines (Static AST/Ruff/Mypy/Bandit/Radon, ML Defect Prediction, CI/CD Failure Prediction, and SHAP Explainability) will run automatically.
            </span>
          </div>
        </div>

        {/* ─── Submit Button ──────────────────────────────────────────────────── */}
        <div className="flex justify-end pt-2">
          <button
            type="submit"
            disabled={submitting}
            className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-8 py-3.5 rounded-xl font-semibold text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:opacity-60 disabled:cursor-not-allowed shadow-md hover:shadow-lg transition-all"
          >
            {submitting ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                <span>Initializing Pipeline...</span>
              </>
            ) : (
              <>
                <span>Analyze Project</span>
                <ArrowRight className="w-5 h-5" />
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
};

export default NewAnalysisPage;
