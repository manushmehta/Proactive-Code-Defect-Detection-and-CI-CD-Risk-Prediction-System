import React, { useState, useEffect } from 'react';
import {
  GitPullRequest,
  GitBranch,
  Key,
  ExternalLink,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ChevronDown,
  ChevronUp,
  Sparkles,
} from 'lucide-react';
import { pushFixToGitHub } from '../api/client';

/**
 * Extracts "owner/repo" from a GitHub URL or returns the input if already in that format.
 */
function extractOwnerRepo(url) {
  if (!url) return '';
  const trimmed = url.trim();
  const match = trimmed.match(/github\.com[/:]([^/]+)\/([^/.]+)(?:\.git)?/);
  if (match) return `${match[1]}/${match[2]}`;
  if (/^[a-zA-Z0-9_.-]+\/[a-zA-Z0-9_.-]+$/.test(trimmed)) {
    return trimmed;
  }
  return '';
}

/**
 * Extracts clean, repository-relative file path from an absolute or temporary path.
 * e.g. "E:\...\temp_repos\repo_xxx\project\temp.py" -> "temp.py"
 */
export function cleanRepoFilePath(filePath) {
  if (!filePath) return 'code.py';
  let p = filePath.replace(/\\/g, '/').trim();

  // Match temp_repos/<something>/project/<relative_path>
  const matchProject = p.match(/temp_repos\/[^/]+\/project\/(.+)$/i);
  if (matchProject) return matchProject[1].replace(/^\/+/, '');

  // Match temp_repos/<something>/<relative_path>
  const matchTemp = p.match(/temp_repos\/[^/]+\/(.+)$/i);
  if (matchTemp) return matchTemp[1].replace(/^\/+/, '');

  // Match generic clone or project directories
  const matchGeneric = p.match(/\/(?:project|repo|clone)\/(.+)$/i);
  if (matchGeneric) return matchGeneric[1].replace(/^\/+/, '');

  // Strip Windows drive letter e.g. E:/ or C:/
  p = p.replace(/^[a-zA-Z]:\//, '');

  return p.replace(/^\.?\/+/, '') || 'code.py';
}

/**
 * Generates a clean git branch name from a file path.
 */
function defaultBranchName(filePath) {
  const clean = cleanRepoFilePath(filePath)
    .replace(/[^a-zA-Z0-9]/g, '-')
    .replace(/-+/g, '-')
    .slice(0, 30);
  return `ai-fix/${clean || 'patch'}`;
}

export const PatchCommitter = ({
  filePath = '',
  fixedCode = '',
  ruleId = '',
  repoUrl = '',
  defaultBaseBranch = 'main',
  lineNumber = null,
}) => {
  const cleanPath = cleanRepoFilePath(filePath);
  const [showForm, setShowForm] = useState(false);
  const [token, setToken] = useState(() => localStorage.getItem('github_pat') || '');
  const [rememberToken, setRememberToken] = useState(true);
  const [repo, setRepo] = useState(() => extractOwnerRepo(repoUrl));
  const [baseBranch, setBaseBranch] = useState(defaultBaseBranch);
  const [fixBranch, setFixBranch] = useState(() => defaultBranchName(cleanPath));
  const [prTitle, setPrTitle] = useState(
    () => `[AI Fix] Resolve ${ruleId || 'defect'} in ${cleanPath}`
  );

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  // Update repo if repoUrl changes
  useEffect(() => {
    if (!repo && repoUrl) {
      setRepo(extractOwnerRepo(repoUrl));
    }
  }, [repoUrl, repo]);

  const handleSubmit = async (e) => {
    e?.preventDefault();
    if (!token.trim()) {
      setError('Please provide a GitHub Personal Access Token.');
      return;
    }
    if (!repo.trim() || !repo.includes('/')) {
      setError('Please provide a valid GitHub repository in "owner/repo" format (e.g. psf/requests).');
      return;
    }
    if (!fixedCode.trim()) {
      setError('No fix code available to commit.');
      return;
    }

    if (rememberToken) {
      localStorage.setItem('github_pat', token.trim());
    } else {
      localStorage.removeItem('github_pat');
    }

    setLoading(true);
    setError('');
    setResult(null);

    try {
      const response = await pushFixToGitHub({
        github_token: token.trim(),
        repo: repo.trim(),
        file_path: cleanPath,
        fixed_code: fixedCode,
        base_branch: baseBranch.trim() || 'main',
        fix_branch: fixBranch.trim() || defaultBranchName(cleanPath),
        pr_title: prTitle.trim(),
        line_number: lineNumber,
      });

      setResult(response);
    } catch (err) {
      const detail =
        err.response?.data?.detail ||
        err.response?.data?.error ||
        err.message ||
        'Failed to push fix to GitHub';
      setError(detail);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="pt-2">
      {/* Toggle Button */}
      {!showForm ? (
        <button
          type="button"
          onClick={() => setShowForm(true)}
          className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white shadow-2xs transition-colors cursor-pointer"
        >
          <GitPullRequest className="w-3.5 h-3.5" />
          One-Click Patch Committer (Open PR)
          <ChevronDown className="w-3 h-3 ml-0.5" />
        </button>
      ) : (
        <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-4 space-y-3.5 text-xs text-slate-800 animate-fadeIn">
          {/* Header */}
          <div className="flex items-center justify-between border-b border-emerald-200/60 pb-2">
            <div className="flex items-center gap-2">
              <div className="p-1 rounded-md bg-emerald-100 text-emerald-800">
                <GitPullRequest className="w-4 h-4" />
              </div>
              <div>
                <h4 className="font-bold text-slate-900 text-xs flex items-center gap-1.5">
                  One-Click Patch Committer
                  <span className="px-1.5 py-0.5 rounded text-[10px] bg-emerald-200/80 text-emerald-800 font-medium">
                    GitHub REST API
                  </span>
                </h4>
                <p className="text-[11px] text-slate-500">
                  Target file:{' '}
                  <code className="font-mono text-emerald-800 bg-emerald-100 px-1 py-0.5 rounded font-semibold text-[11px]">
                    {cleanPath}
                  </code>
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="text-slate-400 hover:text-slate-600 text-xs font-medium px-2 py-1"
            >
              Close
            </button>
          </div>

          {/* Success Banner */}
          {result?.success && (
            <div className="bg-emerald-100/80 border border-emerald-300 rounded-lg p-3 space-y-1.5">
              <div className="flex items-center gap-1.5 font-bold text-emerald-900 text-xs">
                <CheckCircle2 className="w-4 h-4 text-emerald-700" />
                Pull Request Successfully Opened!
              </div>
              <p className="text-[11px] text-emerald-800">
                The patch has been committed to branch{' '}
                <code className="font-mono bg-emerald-200/60 px-1 py-0.5 rounded font-semibold">
                  {result.branch_created}
                </code>{' '}
                and submitted for review.
              </p>
              <div className="pt-1 flex items-center gap-3">
                <a
                  href={result.pr_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-md bg-emerald-700 hover:bg-emerald-800 text-white font-semibold text-xs shadow-2xs transition-colors"
                >
                  View PR #{result.pr_number} on GitHub
                  <ExternalLink className="w-3 h-3" />
                </a>
                {result.commit_sha && (
                  <span className="text-[10px] text-emerald-700 font-mono">
                    Commit: {result.commit_sha.slice(0, 7)}
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Error Banner */}
          {error && (
            <div className="bg-rose-50 border border-rose-200 rounded-lg p-3 text-rose-800 space-y-1">
              <div className="flex items-center gap-1.5 font-bold text-xs">
                <AlertCircle className="w-4 h-4 text-rose-600 flex-shrink-0" />
                GitHub Push Failed
              </div>
              <p className="text-[11px] pl-5">{error}</p>
            </div>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {/* Repo */}
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                  Target Repository <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  value={repo}
                  onChange={(e) => setRepo(e.target.value)}
                  placeholder="owner/repo (e.g. psf/requests)"
                  required
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px] focus:outline-hidden focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
                />
              </div>

              {/* GitHub PAT */}
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-[11px] font-semibold text-slate-700">
                    GitHub Personal Access Token <span className="text-rose-500">*</span>
                  </label>
                  <a
                    href="https://github.com/settings/tokens/new?scopes=repo"
                    target="_blank"
                    rel="noreferrer"
                    className="text-[10px] text-emerald-700 hover:underline inline-flex items-center gap-0.5"
                  >
                    Generate <ExternalLink className="w-2.5 h-2.5" />
                  </a>
                </div>
                <div className="relative">
                  <input
                    type="password"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    placeholder="ghp_xxxxxxxxxxxxxxxxxxxx"
                    required
                    className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px] focus:outline-hidden focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
                  />
                  <Key className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {/* Base Branch */}
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                  Base Branch
                </label>
                <div className="relative">
                  <input
                    type="text"
                    value={baseBranch}
                    onChange={(e) => setBaseBranch(e.target.value)}
                    placeholder="main"
                    className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px] focus:outline-hidden focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
                  />
                  <GitBranch className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
                </div>
              </div>

              {/* Fix Branch */}
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                  New Fix Branch
                </label>
                <div className="relative">
                  <input
                    type="text"
                    value={fixBranch}
                    onChange={(e) => setFixBranch(e.target.value)}
                    placeholder="ai-fix/my-patch"
                    className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px] focus:outline-hidden focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
                  />
                  <GitPullRequest className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
                </div>
              </div>
            </div>

            {/* PR Title */}
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Pull Request Title
              </label>
              <input
                type="text"
                value={prTitle}
                onChange={(e) => setPrTitle(e.target.value)}
                placeholder="[AI Fix] Patch description"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 text-[11px] focus:outline-hidden focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
              />
            </div>

            {/* Actions & Remember Toggle */}
            <div className="flex items-center justify-between pt-1">
              <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer">
                <input
                  type="checkbox"
                  checked={rememberToken}
                  onChange={(e) => setRememberToken(e.target.checked)}
                  className="rounded text-emerald-600 focus:ring-emerald-500 border-slate-300"
                />
                Remember token locally in this browser
              </label>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 text-slate-600 hover:bg-slate-100 text-xs font-medium cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading || !token.trim() || !repo.trim()}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white shadow-2xs transition-colors cursor-pointer"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Committing & Opening PR…
                    </>
                  ) : (
                    <>
                      <GitPullRequest className="w-3.5 h-3.5" />
                      Submit Pull Request
                    </>
                  )}
                </button>
              </div>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export default PatchCommitter;
