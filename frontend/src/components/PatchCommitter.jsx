import React, { useState, useEffect, useMemo } from 'react';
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
  FileDiff,
} from 'lucide-react';
import { pushFixToGitHub, pushBatchFixesToGitHub, extractApiError } from '../api/client';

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
 * Generates a consistent default fix branch name so multiple fixes go into 1 PR.
 */
function defaultBranchName() {
  return 'ai-fix/remediation';
}

/**
 * Aligns fixedCode indentation with the starting target line, mirroring backend apply_patch_to_file.
 */
function alignSnippetIndentation(snippet, referenceLine = '') {
  const snippetLines = (snippet || '').split(/\r?\n/);
  const indentMatch = (referenceLine || '').match(/^[ \t]*/);
  const indent = indentMatch ? indentMatch[0] : '';
  const indentLen = indent.length;

  const nonEmpty = snippetLines.filter((l) => l.trim().length > 0);
  const firstNonEmpty = nonEmpty[0] || '';
  const firstIndent = (firstNonEmpty.match(/^[ \t]*/) || [''])[0].length;
  const restIndents = nonEmpty.slice(1).map((l) => (l.match(/^[ \t]*/) || [''])[0].length);

  const minRest = restIndents.length > 0 ? Math.min(...restIndents) : 0;
  const maxRest = restIndents.length > 0 ? Math.max(...restIndents) : 0;
  const lastRest = restIndents.length > 0 ? restIndents[restIndents.length - 1] : 0;
  const onlyFirstStripped =
    indentLen > 0 &&
    firstIndent === 0 &&
    restIndents.length > 0 &&
    (minRest > indentLen ||
      (minRest === indentLen && !firstNonEmpty.trimEnd().endsWith(':')) ||
      (restIndents.length >= 2 && minRest === indentLen && maxRest > indentLen && lastRest === indentLen));

  return snippetLines.map((line) => {
    if (!line.trim()) return '';
    const lineIndent = (line.match(/^[ \t]*/) || [''])[0].length;
    if (indentLen > 0 && firstIndent === 0) {
      if (onlyFirstStripped) {
        return lineIndent === 0 ? indent + line : line;
      }
      return indent + line;
    }
    return line;
  });
}

/**
 * Computes a before/after unified diff view for the selected [startLine..endLine] range.
 */
function buildPatchDiffPreview({ codeSnippet, targetLine, lineNumber, startLine, endLine, fixedCode }) {
  const snippetLines = codeSnippet ? codeSnippet.split(/\r?\n/) : [];
  const anchorLine = Number(lineNumber) > 0 ? Number(lineNumber) : 1;

  // Recover 1-based starting line of codeSnippet (backend extractor uses window=6)
  let snippetStartLine = Math.max(1, anchorLine - 6);
  if (snippetLines.length > 0 && targetLine) {
    const expectedIdx = anchorLine - snippetStartLine;
    if (snippetLines[expectedIdx] !== targetLine) {
      let bestIdx = -1;
      let bestDist = Infinity;
      snippetLines.forEach((l, idx) => {
        if (l === targetLine || l.trim() === targetLine.trim()) {
          const dist = Math.abs(idx - expectedIdx);
          if (dist < bestDist) {
            bestDist = dist;
            bestIdx = idx;
          }
        }
      });
      if (bestIdx !== -1) {
        snippetStartLine = Math.max(1, anchorLine - bestIdx);
      }
    }
  }

  const snippetMap = new Map();
  snippetLines.forEach((text, idx) => {
    snippetMap.set(snippetStartLine + idx, text);
  });

  const parsedStart = Number(startLine) > 0 ? Number(startLine) : anchorLine;
  const rawEnd = Number(endLine) > 0 ? Number(endLine) : parsedStart;
  let rangeStart = Math.min(parsedStart, rawEnd);
  let rangeEnd = Math.max(parsedStart, rawEnd);

  // Mirror backend overlap guards inside the available snippet window
  const rawFixLines = (fixedCode || '').split(/\r?\n/);
  const nonEmptyFix = rawFixLines.filter((l) => l.trim().length > 0);
  if (nonEmptyFix.length >= 2 && snippetMap.size > 0) {
    const defHdr = nonEmptyFix[0].match(/^\s*(?:async\s+)?(?:def|class)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b/);
    if (defHdr) {
      const hdrName = defHdr[1];
      const hdrRegex = new RegExp(`^\\s*(?:async\\s+)?(?:def|class)\\s+${hdrName}\\b`);
      for (let ln = rangeStart; ln >= snippetStartLine; ln -= 1) {
        const lineText = snippetMap.get(ln) || '';
        if (hdrRegex.test(lineText)) {
          const hdrIndent = (lineText.match(/^[ \t]*/) || [''])[0].length;
          let bEnd = ln;
          for (let k = ln + 1; k < snippetStartLine + snippetLines.length; k += 1) {
            const kText = snippetMap.get(k) || '';
            if (!kText.trim()) continue;
            const kIndent = (kText.match(/^[ \t]*/) || [''])[0].length;
            if (kIndent <= hdrIndent) break;
            bEnd = k;
          }
          rangeStart = ln;
          rangeEnd = Math.max(rangeEnd, bEnd);
          break;
        }
      }
    } else {
      const firstS = nonEmptyFix[0].trim();
      if ((snippetMap.get(rangeStart) || '').trim() !== firstS) {
        for (let k = 1; k <= 4; k += 1) {
          if (snippetMap.has(rangeStart - k) && snippetMap.get(rangeStart - k).trim() === firstS) {
            rangeStart -= k;
            break;
          }
        }
      }
      const lastS = nonEmptyFix[nonEmptyFix.length - 1].trim();
      if ((snippetMap.get(rangeEnd) || '').trim() !== lastS) {
        for (let m = 1; m <= 4; m += 1) {
          if (snippetMap.has(rangeEnd + m) && snippetMap.get(rangeEnd + m).trim() === lastS) {
            rangeEnd += m;
            break;
          }
        }
      }
    }
  }

  const contextBefore = [];
  for (let ln = rangeStart - 2; ln < rangeStart; ln += 1) {
    if (ln >= 1 && snippetMap.has(ln)) {
      contextBefore.push({ lineNum: ln, text: snippetMap.get(ln) });
    }
  }

  const removedLines = [];
  for (let ln = rangeStart; ln <= rangeEnd; ln += 1) {
    if (snippetMap.has(ln)) {
      removedLines.push({ lineNum: ln, text: snippetMap.get(ln) });
    } else if (ln === anchorLine && targetLine) {
      removedLines.push({ lineNum: ln, text: targetLine });
    }
  }

  const contextAfter = [];
  for (let ln = rangeEnd + 1; ln <= rangeEnd + 2; ln += 1) {
    if (snippetMap.has(ln)) {
      contextAfter.push({ lineNum: ln, text: snippetMap.get(ln) });
    }
  }

  const refLine = removedLines[0]?.text || targetLine || '';
  const addedLines = alignSnippetIndentation(fixedCode, refLine);

  return {
    rangeStart,
    rangeEnd,
    contextBefore,
    removedLines,
    addedLines,
    contextAfter,
    hasOriginalContext: removedLines.length > 0,
  };
}

/**
 * Reusable red/green unified diff viewer for before/after patch previews.
 */
export const PatchDiffPreview = ({
  codeSnippet = '',
  targetLine = '',
  lineNumber = null,
  startLine = '',
  endLine = '',
  fixedCode = '',
}) => {
  const diffPreview = useMemo(
    () =>
      buildPatchDiffPreview({
        codeSnippet,
        targetLine,
        lineNumber,
        startLine: startLine || lineNumber,
        endLine: endLine || startLine || lineNumber,
        fixedCode,
      }),
    [codeSnippet, targetLine, lineNumber, startLine, endLine, fixedCode]
  );

  return (
    <div className="rounded-xl border border-slate-800 overflow-hidden bg-slate-950">
      <div className="flex items-center justify-between px-3 py-2 bg-slate-900 border-b border-slate-800 text-[11px]">
        <div className="flex items-center gap-2 text-slate-200 font-semibold">
          <FileDiff className="w-3.5 h-3.5 text-emerald-400" />
          <span>Before / After Diff Preview</span>
          <span className="font-mono text-[10px] text-slate-400 bg-slate-800 px-1.5 py-0.5 rounded">
            {diffPreview.rangeEnd > diffPreview.rangeStart
              ? `Lines ${diffPreview.rangeStart}–${diffPreview.rangeEnd}`
              : `Line ${diffPreview.rangeStart}`}
          </span>
        </div>
        <div className="flex items-center gap-2 font-mono text-[10px]">
          <span className="px-1.5 py-0.5 rounded bg-rose-950 text-rose-300 border border-rose-800/60">
            -{diffPreview.removedLines.length}
          </span>
          <span className="px-1.5 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-800/60">
            +{diffPreview.addedLines.length}
          </span>
        </div>
      </div>

      <div className="p-2 font-mono text-[11px] leading-relaxed overflow-x-auto max-h-64 overflow-y-auto space-y-0.5">
        {!diffPreview.hasOriginalContext && (
          <div className="px-2 py-1 text-[10px] text-slate-400 italic">
            Original line context unavailable for this finding; previewing lines to insert:
          </div>
        )}

        {diffPreview.contextBefore.map((ctx) => (
          <div key={`before-${ctx.lineNum}`} className="flex items-start px-2 py-0.5 text-slate-400">
            <span className="w-9 flex-shrink-0 text-right pr-2 select-none text-slate-600">
              {ctx.lineNum}
            </span>
            <span className="w-4 flex-shrink-0 select-none"> </span>
            <span className="whitespace-pre">{ctx.text}</span>
          </div>
        ))}

        {diffPreview.removedLines.map((rem) => (
          <div
            key={`rem-${rem.lineNum}`}
            className="flex items-start px-2 py-0.5 bg-rose-950/60 text-rose-200 border-l-2 border-rose-500"
          >
            <span className="w-9 flex-shrink-0 text-right pr-2 select-none text-rose-400/80">
              {rem.lineNum}
            </span>
            <span className="w-4 flex-shrink-0 select-none text-rose-400 font-bold">-</span>
            <span className="whitespace-pre">{rem.text}</span>
          </div>
        ))}

        {diffPreview.addedLines.map((addLine, idx) => (
          <div
            key={`add-${idx}`}
            className="flex items-start px-2 py-0.5 bg-emerald-950/60 text-emerald-200 border-l-2 border-emerald-500"
          >
            <span className="w-9 flex-shrink-0 text-right pr-2 select-none text-emerald-500/70">
              +
            </span>
            <span className="w-4 flex-shrink-0 select-none text-emerald-400 font-bold">+</span>
            <span className="whitespace-pre">{addLine}</span>
          </div>
        ))}

        {diffPreview.contextAfter.map((ctx) => (
          <div key={`after-${ctx.lineNum}`} className="flex items-start px-2 py-0.5 text-slate-400">
            <span className="w-9 flex-shrink-0 text-right pr-2 select-none text-slate-600">
              {ctx.lineNum}
            </span>
            <span className="w-4 flex-shrink-0 select-none"> </span>
            <span className="whitespace-pre">{ctx.text}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

export const PatchCommitter = ({
  filePath = '',
  fixedCode = '',
  ruleId = '',
  repoUrl = '',
  defaultBaseBranch = 'main',
  lineNumber = null,
  targetLine = '',
  codeSnippet = '',
  activePr = null,
  onPrCreated = null,
}) => {
  const cleanPath = cleanRepoFilePath(filePath);
  const [showForm, setShowForm] = useState(false);
  const [token, setToken] = useState(() => localStorage.getItem('github_pat') || '');
  const [rememberToken, setRememberToken] = useState(true);
  const [repo, setRepo] = useState(() => extractOwnerRepo(repoUrl));
  const [baseBranch, setBaseBranch] = useState(defaultBaseBranch);
  const [fixBranch, setFixBranch] = useState(() => activePr?.branch_created || defaultBranchName());
  const [prTitle, setPrTitle] = useState(
    () => `[AI Fix] Resolve ${ruleId || 'defect'} in ${cleanPath}`
  );
  const [startLine, setStartLine] = useState(() =>
    Number(lineNumber) > 0 ? String(Number(lineNumber)) : ''
  );
  const [endLine, setEndLine] = useState(() =>
    Number(lineNumber) > 0 ? String(Number(lineNumber)) : ''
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

  useEffect(() => {
    if (activePr?.branch_created) {
      setFixBranch(activePr.branch_created);
    }
  }, [activePr]);

  useEffect(() => {
    if (Number(lineNumber) > 0 && !startLine && !endLine) {
      const lnStr = String(Number(lineNumber));
      setStartLine(lnStr);
      setEndLine(lnStr);
    }
  }, [lineNumber, startLine, endLine]);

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

    const parsedStart = startLine.trim() ? parseInt(startLine, 10) : null;
    const parsedEnd = endLine.trim() ? parseInt(endLine, 10) : parsedStart;

    if (parsedStart !== null && (Number.isNaN(parsedStart) || parsedStart < 1)) {
      setError('Start line must be 1 or greater.');
      return;
    }
    if (parsedEnd !== null && (Number.isNaN(parsedEnd) || parsedEnd < 1)) {
      setError('End line must be 1 or greater.');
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
        fix_branch: fixBranch.trim() || activePr?.branch_created || defaultBranchName(),
        pr_title: prTitle.trim(),
        line_number: parsedStart || lineNumber,
        start_line: parsedStart,
        end_line: parsedEnd,
        target_line: targetLine || '',
      });

      setResult(response);
      if (response?.success && onPrCreated) {
        onPrCreated(response);
      }
    } catch (err) {
      setError(extractApiError(err, 'Failed to push fix to GitHub'));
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

            {/* Target Line Range (Multi-Line Patching) */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                  Start Line (1-based)
                </label>
                <input
                  type="number"
                  min={1}
                  value={startLine}
                  onChange={(e) => {
                    const val = e.target.value;
                    setStartLine(val);
                    if (val && (!endLine || Number(endLine) < Number(val))) {
                      setEndLine(val);
                    }
                  }}
                  placeholder={lineNumber ? String(lineNumber) : 'Auto'}
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px] focus:outline-hidden focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                  End Line (inclusive)
                </label>
                <input
                  type="number"
                  min={Number(startLine) > 0 ? Number(startLine) : 1}
                  value={endLine}
                  onChange={(e) => setEndLine(e.target.value)}
                  placeholder={startLine || (lineNumber ? String(lineNumber) : 'Auto')}
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px] focus:outline-hidden focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500"
                />
              </div>
            </div>

            {/* Before / After Diff Preview */}
            <PatchDiffPreview
              codeSnippet={codeSnippet}
              targetLine={targetLine}
              lineNumber={lineNumber}
              startLine={startLine}
              endLine={endLine}
              fixedCode={fixedCode}
            />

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

export const BatchPatchCommitter = ({
  patches = [],
  repoUrl = '',
  defaultBaseBranch = 'main',
  activePr = null,
  onPrCreated = null,
}) => {
  const [showForm, setShowForm] = useState(false);
  const [token, setToken] = useState(() => localStorage.getItem('github_pat') || '');
  const [rememberToken, setRememberToken] = useState(true);
  const [repo, setRepo] = useState(() => extractOwnerRepo(repoUrl));
  const [baseBranch, setBaseBranch] = useState(defaultBaseBranch);
  const [fixBranch, setFixBranch] = useState(() => activePr?.branch_created || defaultBranchName());
  const [prTitle, setPrTitle] = useState(
    () => `[AI Fix] Batch remediation (${patches.length} fixes)`
  );
  const [previewIdx, setPreviewIdx] = useState(0);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!repo && repoUrl) {
      setRepo(extractOwnerRepo(repoUrl));
    }
  }, [repoUrl, repo]);

  useEffect(() => {
    if (activePr?.branch_created) {
      setFixBranch(activePr.branch_created);
    }
  }, [activePr]);

  useEffect(() => {
    setPrTitle(`[AI Fix] Batch remediation (${patches.length} fixes)`);
    if (previewIdx >= patches.length) {
      setPreviewIdx(0);
    }
  }, [patches.length, previewIdx]);

  if (!patches || patches.length < 2) return null;

  const uniqueFiles = Array.from(new Set(patches.map((p) => cleanRepoFilePath(p.file_path))));
  const activePatch = patches[previewIdx] || patches[0];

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

    if (rememberToken) {
      localStorage.setItem('github_pat', token.trim());
    } else {
      localStorage.removeItem('github_pat');
    }

    setLoading(true);
    setError('');
    setResult(null);

    try {
      const response = await pushBatchFixesToGitHub({
        github_token: token.trim(),
        repo: repo.trim(),
        patches: patches.map((p) => ({
          file_path: cleanRepoFilePath(p.file_path),
          fixed_code: p.fixed_code,
          line_number: p.line_number || null,
          start_line: p.start_line || p.line_number || null,
          end_line: p.end_line || p.start_line || p.line_number || null,
          rule_id: p.rule_id || '',
          target_line: p.target_line || '',
        })),
        base_branch: baseBranch.trim() || 'main',
        fix_branch: fixBranch.trim() || activePr?.branch_created || defaultBranchName(),
        pr_title: prTitle.trim(),
      });
      setResult(response);
      if (response?.success && onPrCreated) {
        onPrCreated(response);
      }
    } catch (err) {
      setError(extractApiError(err, 'Failed to push batch fixes to GitHub'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="pt-2">
      {!showForm ? (
        <button
          type="button"
          onClick={() => setShowForm(true)}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold bg-emerald-700 hover:bg-emerald-800 text-white shadow-2xs transition-colors cursor-pointer"
        >
          <GitPullRequest className="w-3.5 h-3.5" />
          Commit All {patches.length} Fixes in One PR ({uniqueFiles.length}{' '}
          {uniqueFiles.length === 1 ? 'file' : 'files'})
          <ChevronDown className="w-3 h-3 ml-0.5" />
        </button>
      ) : (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50/60 p-4 space-y-3.5 text-xs text-slate-800">
          <div className="flex items-center justify-between border-b border-emerald-200/70 pb-2">
            <div className="flex items-center gap-2">
              <div className="p-1 rounded-md bg-emerald-100 text-emerald-800">
                <GitPullRequest className="w-4 h-4" />
              </div>
              <div>
                <h4 className="font-bold text-slate-900 text-xs">
                  Batch Patch Committer — {patches.length} Fixes in 1 Pull Request
                </h4>
                <p className="text-[11px] text-slate-600">
                  Files: {uniqueFiles.join(', ')}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="text-slate-400 hover:text-slate-600 text-xs font-medium px-2 py-1 cursor-pointer"
            >
              Close
            </button>
          </div>

          {result?.success && (
            <div className="bg-emerald-100/80 border border-emerald-300 rounded-lg p-3 space-y-1.5">
              <div className="flex items-center gap-1.5 font-bold text-emerald-900 text-xs">
                <CheckCircle2 className="w-4 h-4 text-emerald-700" />
                Batch Pull Request Opened!
              </div>
              <p className="text-[11px] text-emerald-800">
                All {patches.length} fixes were committed to{' '}
                <code className="font-mono bg-emerald-200/60 px-1 py-0.5 rounded font-semibold">
                  {result.branch_created}
                </code>
                .
              </p>
              <a
                href={result.pr_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-md bg-emerald-700 hover:bg-emerald-800 text-white font-semibold text-xs shadow-2xs transition-colors"
              >
                View PR #{result.pr_number} on GitHub
                <ExternalLink className="w-3 h-3" />
              </a>
            </div>
          )}

          {error && (
            <div className="bg-rose-50 border border-rose-200 rounded-lg p-3 text-rose-800 space-y-1">
              <div className="flex items-center gap-1.5 font-bold text-xs">
                <AlertCircle className="w-4 h-4 text-rose-600 flex-shrink-0" />
                Batch GitHub Push Failed
              </div>
              <p className="text-[11px] pl-5">{error}</p>
            </div>
          )}

          {/* Patch selector tabs for previewing each patch in the batch */}
          <div className="space-y-2">
            <div className="flex flex-wrap gap-1.5">
              {patches.map((p, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setPreviewIdx(idx)}
                  className={`px-2 py-1 rounded-md text-[10px] font-mono border cursor-pointer transition-colors ${
                    idx === previewIdx
                      ? 'bg-emerald-700 text-white border-emerald-700 font-semibold'
                      : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  {cleanRepoFilePath(p.file_path)}:{p.line_number || '?'}
                </button>
              ))}
            </div>
            {activePatch && (
              <PatchDiffPreview
                codeSnippet={activePatch.code_snippet || ''}
                targetLine={activePatch.target_line || ''}
                lineNumber={activePatch.line_number || null}
                startLine={activePatch.start_line || activePatch.line_number || null}
                endLine={activePatch.end_line || activePatch.start_line || activePatch.line_number || null}
                fixedCode={activePatch.fixed_code}
              />
            )}
          </div>

          <form onSubmit={handleSubmit} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                  Target Repository <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  value={repo}
                  onChange={(e) => setRepo(e.target.value)}
                  placeholder="owner/repo"
                  required
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px]"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                  GitHub Personal Access Token <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <input
                    type="password"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    placeholder="ghp_xxxxxxxxxxxxxxxxxxxx"
                    required
                    className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px]"
                  />
                  <Key className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">Base Branch</label>
                <input
                  type="text"
                  value={baseBranch}
                  onChange={(e) => setBaseBranch(e.target.value)}
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px]"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 mb-1">Fix Branch</label>
                <input
                  type="text"
                  value={fixBranch}
                  onChange={(e) => setFixBranch(e.target.value)}
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 font-mono text-[11px]"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">Pull Request Title</label>
              <input
                type="text"
                value={prTitle}
                onChange={(e) => setPrTitle(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 text-[11px]"
              />
            </div>

            <div className="flex items-center justify-between pt-1">
              <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer">
                <input
                  type="checkbox"
                  checked={rememberToken}
                  onChange={(e) => setRememberToken(e.target.checked)}
                  className="rounded text-emerald-600 border-slate-300"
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
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg text-xs font-semibold bg-emerald-700 hover:bg-emerald-800 disabled:opacity-60 text-white shadow-2xs transition-colors cursor-pointer"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Committing Batch PR…
                    </>
                  ) : (
                    <>
                      <GitPullRequest className="w-3.5 h-3.5" />
                      Submit 1 PR for All {patches.length} Fixes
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
