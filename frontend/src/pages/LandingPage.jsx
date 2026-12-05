import React from 'react';
import { Link } from 'react-router-dom';
import {
  ShieldAlert,
  SearchCode,
  Cpu,
  GitBranch,
  Lightbulb,
  ArrowRight,
  CheckCircle,
  FileCode,
  Terminal,
  Database,
  Layers,
  Sparkles,
  BarChart3,
  AlertTriangle,
} from 'lucide-react';

export const LandingPage = () => {
  return (
    <div className="space-y-24 py-6">
      {/* ─── Hero Section ──────────────────────────────────────────────────────── */}
      <section className="relative overflow-hidden pt-8 pb-12 text-center lg:text-left">
        <div className="absolute inset-0 -z-10 bg-radial-[at_top_right] from-indigo-100/70 via-transparent to-transparent opacity-70" />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-indigo-50 border border-indigo-200 text-xs font-semibold text-indigo-700 shadow-xs">
              <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
              <span>Intelligent CI/CD & Code Risk Intelligence</span>
            </div>

            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold text-slate-900 tracking-tight leading-tight">
              Proactive Code Defect & <br />
              <span className="bg-gradient-to-r from-indigo-600 to-blue-600 bg-clip-text text-transparent">
                CI/CD Risk Prediction
              </span>
            </h1>

            <p className="text-lg sm:text-xl text-slate-600 max-w-2xl font-normal leading-relaxed">
              Detect latent code defects, evaluate security vulnerabilities, and forecast CI/CD build failures
              before merging. Combining multi-engine static analysis with machine learning and explainable AI.
            </p>

            <div className="p-4 bg-amber-50/80 border border-amber-200/80 rounded-xl flex items-start gap-3 text-amber-900 text-sm max-w-2xl">
              <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              <p>
                <strong className="font-semibold">Decision-Support System:</strong> Designed to prioritize inspection
                and flag high-risk code changes. While it significantly reduces undetected defects and failed builds,
                it does not claim to guarantee bug-free software.
              </p>
            </div>

            <div className="flex flex-col sm:flex-row items-center gap-4 pt-2">
              <Link
                to="/signup"
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl font-semibold text-white bg-indigo-600 hover:bg-indigo-700 shadow-md hover:shadow-lg transition-all"
              >
                <span>Get Started Free</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
              <Link
                to="/login"
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl font-semibold text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 transition-colors shadow-xs"
              >
                <span>Sign In to Dashboard</span>
              </Link>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="relative mx-auto max-w-md lg:max-w-none rounded-2xl bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 p-6 text-white shadow-2xl border border-slate-800">
              <div className="flex items-center justify-between pb-4 border-b border-slate-800">
                <div className="flex items-center gap-2">
                  <span className="w-3 h-3 rounded-full bg-rose-500" />
                  <span className="w-3 h-3 rounded-full bg-amber-500" />
                  <span className="w-3 h-3 rounded-full bg-emerald-500" />
                </div>
                <span className="text-xs font-mono text-slate-400">analysis-orchestrator.py</span>
              </div>

              <div className="mt-4 space-y-3 font-mono text-xs">
                <div className="flex items-center justify-between text-slate-300">
                  <span>[1/4] Static Analysis</span>
                  <span className="text-emerald-400 flex items-center gap-1">
                    <CheckCircle className="w-3.5 h-3.5" /> Passed (AST+Ruff+Bandit)
                  </span>
                </div>
                <div className="flex items-center justify-between text-slate-300">
                  <span>[2/4] Defect Prediction</span>
                  <span className="text-amber-400 font-semibold">Risk: 0.72 (High)</span>
                </div>
                <div className="flex items-center justify-between text-slate-300">
                  <span>[3/4] CI/CD Risk Estimator</span>
                  <span className="text-blue-400 font-semibold">Build Risk: 0.38 (Medium)</span>
                </div>
                <div className="flex items-center justify-between text-slate-300">
                  <span>[4/4] Explainability (SHAP)</span>
                  <span className="text-emerald-400">Features Ranked</span>
                </div>

                <div className="mt-4 pt-4 border-t border-slate-800/80 bg-slate-950/60 p-3 rounded-lg text-slate-300 space-y-1.5">
                  <div className="text-[11px] text-indigo-300 font-semibold flex items-center gap-1.5">
                    <Lightbulb className="w-3.5 h-3.5 text-amber-400" /> Key Recommendation:
                  </div>
                  <p className="text-[11px] text-slate-400 leading-normal">
                    High cyclomatic complexity in <code>auth_routes.py</code> and missing type annotations increase risk by 42%.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ─── Problem Statement ─────────────────────────────────────────────────── */}
      <section className="rounded-3xl bg-white border border-slate-200/80 p-8 sm:p-12 shadow-sm">
        <div className="max-w-3xl mx-auto text-center space-y-4 mb-12">
          <h2 className="text-xs font-bold uppercase tracking-wider text-indigo-600">The Problem</h2>
          <h3 className="text-3xl font-extrabold text-slate-900 tracking-tight">
            Late Defect Discovery Costs Engineering Teams Thousands of Hours
          </h3>
          <p className="text-slate-600 text-base leading-relaxed">
            Conventional CI pipelines only catch errors after code is pushed or when builds fail unexpectedly,
            leading to prolonged cycle times, broken main branches, and tedious debugging sessions.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="p-6 rounded-2xl bg-rose-50/50 border border-rose-100 flex flex-col justify-between">
            <div>
              <div className="p-3 bg-rose-100 text-rose-700 w-fit rounded-xl mb-4">
                <ShieldAlert className="w-6 h-6" />
              </div>
              <h4 className="text-lg font-bold text-slate-900 mb-2">Silent Runtime Defects</h4>
              <p className="text-sm text-slate-600 leading-relaxed">
                Subtle logic bugs and anti-patterns slip past manual peer reviews into production deployments.
              </p>
            </div>
          </div>

          <div className="p-6 rounded-2xl bg-amber-50/50 border border-amber-100 flex flex-col justify-between">
            <div>
              <div className="p-3 bg-amber-100 text-amber-700 w-fit rounded-xl mb-4">
                <GitBranch className="w-6 h-6" />
              </div>
              <h4 className="text-lg font-bold text-slate-900 mb-2">Unpredicted CI Failures</h4>
              <p className="text-sm text-slate-600 leading-relaxed">
                Build and test suites unexpectedly fail after long wait times, stalling delivery and blocking team merges.
              </p>
            </div>
          </div>

          <div className="p-6 rounded-2xl bg-blue-50/50 border border-blue-100 flex flex-col justify-between">
            <div>
              <div className="p-3 bg-blue-100 text-blue-700 w-fit rounded-xl mb-4">
                <Cpu className="w-6 h-6" />
              </div>
              <h4 className="text-lg font-bold text-slate-900 mb-2">Opaque Black-Box Feedback</h4>
              <p className="text-sm text-slate-600 leading-relaxed">
                Generic linters or ML scores don't explain why a module is risky or what specific refactoring is needed.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* ─── Core Features ────────────────────────────────────────────────────── */}
      <section className="space-y-12">
        <div className="max-w-3xl mx-auto text-center space-y-4">
          <h2 className="text-xs font-bold uppercase tracking-wider text-indigo-600">Core Capabilities</h2>
          <h3 className="text-3xl font-extrabold text-slate-900 tracking-tight">
            Integrated Intelligence Across the Software Lifecycle
          </h3>
          <p className="text-slate-600 text-base">
            Everything your team needs to evaluate Python repositories and commit revisions with confidence.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
          <div className="bg-white rounded-2xl p-8 border border-slate-200/80 shadow-xs hover:shadow-md transition-shadow">
            <div className="w-12 h-12 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-600 flex items-center justify-center mb-6">
              <SearchCode className="w-6 h-6" />
            </div>
            <h4 className="text-xl font-bold text-slate-900 mb-3">Multi-Engine Static Code Analysis</h4>
            <p className="text-slate-600 text-sm leading-relaxed mb-4">
              Comprehensive inspection aggregating Python AST parsers, Ruff linter, Mypy type-checking, Bandit security scanner, and Radon complexity metrics.
            </p>
            <ul className="text-xs text-slate-500 space-y-2">
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Detects syntax errors, security flaws, and code smells
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Computes cyclomatic complexity and maintainability index
              </li>
            </ul>
          </div>

          <div className="bg-white rounded-2xl p-8 border border-slate-200/80 shadow-xs hover:shadow-md transition-shadow">
            <div className="w-12 h-12 rounded-xl bg-purple-50 border border-purple-200 text-purple-600 flex items-center justify-center mb-6">
              <Cpu className="w-6 h-6" />
            </div>
            <h4 className="text-xl font-bold text-slate-900 mb-3">ML-Based Defect Prediction</h4>
            <p className="text-slate-600 text-sm leading-relaxed mb-4">
              Supervised machine learning algorithms trained on repository churn and code complexity to predict the probability of latent bugs.
            </p>
            <ul className="text-xs text-slate-500 space-y-2">
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Stratified risk categories: Low, Medium, High, Critical
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Flags high-risk components before staging
              </li>
            </ul>
          </div>

          <div className="bg-white rounded-2xl p-8 border border-slate-200/80 shadow-xs hover:shadow-md transition-shadow">
            <div className="w-12 h-12 rounded-xl bg-blue-50 border border-blue-200 text-blue-600 flex items-center justify-center mb-6">
              <BarChart3 className="w-6 h-6" />
            </div>
            <h4 className="text-xl font-bold text-slate-900 mb-3">CI/CD Failure Prediction</h4>
            <p className="text-slate-600 text-sm leading-relaxed mb-4">
              Evaluates commit diffs, change dispersion, and test coverage indicators to forecast whether the current revision will fail downstream CI pipelines.
            </p>
            <ul className="text-xs text-slate-500 space-y-2">
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Prevents broken continuous integration runs
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Saves compute minutes and developer review bandwidth
              </li>
            </ul>
          </div>

          <div className="bg-white rounded-2xl p-8 border border-slate-200/80 shadow-xs hover:shadow-md transition-shadow">
            <div className="w-12 h-12 rounded-xl bg-amber-50 border border-amber-200 text-amber-600 flex items-center justify-center mb-6">
              <Lightbulb className="w-6 h-6" />
            </div>
            <h4 className="text-xl font-bold text-slate-900 mb-3">Explainability & Actionable Advice</h4>
            <p className="text-slate-600 text-sm leading-relaxed mb-4">
              Uses SHAP and feature contribution analysis to transparently unpack why a prediction was made, offering concrete remediation instructions.
            </p>
            <ul className="text-xs text-slate-500 space-y-2">
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Top contributing features with direction and impact
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" /> Prioritized recommendations linked to code files
              </li>
            </ul>
          </div>
        </div>
      </section>

      {/* ─── How It Works ──────────────────────────────────────────────────────── */}
      <section className="rounded-3xl bg-slate-900 text-white p-8 sm:p-14 shadow-xl">
        <div className="max-w-3xl mx-auto text-center space-y-4 mb-16">
          <h2 className="text-xs font-bold uppercase tracking-wider text-indigo-400">Workflow</h2>
          <h3 className="text-3xl font-extrabold tracking-tight">How It Works in 4 Steps</h3>
          <p className="text-slate-400 text-base">
            From submitting repository code to receiving explainable risk predictions in minutes.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-8 relative">
          <div className="space-y-3">
            <div className="w-10 h-10 rounded-full bg-indigo-600/30 border border-indigo-500 text-indigo-300 font-bold flex items-center justify-center">
              1
            </div>
            <h4 className="text-lg font-semibold text-white">Submit Source</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Provide a Git repository URL (GitHub/GitLab) or upload a ZIP archive of your Python application.
            </p>
          </div>

          <div className="space-y-3">
            <div className="w-10 h-10 rounded-full bg-indigo-600/30 border border-indigo-500 text-indigo-300 font-bold flex items-center justify-center">
              2
            </div>
            <h4 className="text-lg font-semibold text-white">Static Inspection</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Automated scanners run AST validation, Ruff, Mypy, Bandit, and Radon to catalog syntax, security, and complexity.
            </p>
          </div>

          <div className="space-y-3">
            <div className="w-10 h-10 rounded-full bg-indigo-600/30 border border-indigo-500 text-indigo-300 font-bold flex items-center justify-center">
              3
            </div>
            <h4 className="text-lg font-semibold text-white">ML Risk Inference</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Feature extraction feeds project metrics into trained Defect and CI/CD prediction pipelines to estimate probabilities.
            </p>
          </div>

          <div className="space-y-3">
            <div className="w-10 h-10 rounded-full bg-indigo-600/30 border border-indigo-500 text-indigo-300 font-bold flex items-center justify-center">
              4
            </div>
            <h4 className="text-lg font-semibold text-white">Actionable Report</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Review SHAP feature explanations and prioritized recommendations to fix risks before merging.
            </p>
          </div>
        </div>
      </section>

      {/* ─── Technology Stack ──────────────────────────────────────────────────── */}
      <section className="text-center space-y-8">
        <div className="space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-indigo-600">Built With</h2>
          <h3 className="text-2xl font-bold text-slate-900">Modern, Robust Tech Stack</h3>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-4 max-w-4xl mx-auto">
          <div className="p-4 bg-white rounded-xl border border-slate-200/80 shadow-2xs flex flex-col items-center gap-2">
            <Terminal className="w-6 h-6 text-indigo-600" />
            <span className="text-sm font-semibold text-slate-800">Python & FastAPI</span>
            <span className="text-[11px] text-slate-500">Backend API</span>
          </div>

          <div className="p-4 bg-white rounded-xl border border-slate-200/80 shadow-2xs flex flex-col items-center gap-2">
            <Layers className="w-6 h-6 text-blue-500" />
            <span className="text-sm font-semibold text-slate-800">React & Vite</span>
            <span className="text-[11px] text-slate-500">Frontend SPA</span>
          </div>

          <div className="p-4 bg-white rounded-xl border border-slate-200/80 shadow-2xs flex flex-col items-center gap-2">
            <Cpu className="w-6 h-6 text-purple-600" />
            <span className="text-sm font-semibold text-slate-800">scikit-learn & SHAP</span>
            <span className="text-[11px] text-slate-500">ML & Explainability</span>
          </div>

          <div className="p-4 bg-white rounded-xl border border-slate-200/80 shadow-2xs flex flex-col items-center gap-2">
            <Database className="w-6 h-6 text-emerald-600" />
            <span className="text-sm font-semibold text-slate-800">MongoDB</span>
            <span className="text-[11px] text-slate-500">Document Store</span>
          </div>

          <div className="p-4 bg-white rounded-xl border border-slate-200/80 shadow-2xs flex flex-col items-center gap-2">
            <FileCode className="w-6 h-6 text-cyan-600" />
            <span className="text-sm font-semibold text-slate-800">Tailwind CSS</span>
            <span className="text-[11px] text-slate-500">Design System</span>
          </div>
        </div>
      </section>

      {/* ─── Bottom CTA ────────────────────────────────────────────────────────── */}
      <section className="bg-gradient-to-r from-indigo-600 to-blue-600 rounded-3xl p-10 text-center text-white space-y-6 shadow-xl">
        <h3 className="text-3xl font-extrabold tracking-tight">Ready to Inspect Your Python Projects?</h3>
        <p className="max-w-xl mx-auto text-indigo-100 text-sm sm:text-base">
          Sign up to run comprehensive static scans, predict defects, and optimize your CI/CD pipelines.
        </p>
        <div className="flex flex-col sm:flex-row justify-center gap-4 pt-2">
          <Link
            to="/signup"
            className="px-8 py-3.5 rounded-xl font-semibold text-indigo-900 bg-white hover:bg-indigo-50 shadow-md transition-all"
          >
            Create Your Account
          </Link>
          <Link
            to="/login"
            className="px-8 py-3.5 rounded-xl font-semibold text-white border border-white/30 hover:bg-white/10 transition-colors"
          >
            Sign In
          </Link>
        </div>
      </section>
    </div>
  );
};

export default LandingPage;
