import React from 'react';
import { Outlet } from 'react-router-dom';
import Navbar from './Navbar';

export const Layout = () => {
  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-800">
      <Navbar />
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Outlet />
      </main>
      <footer className="border-t border-slate-200 bg-white py-6">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-500">
          <div>
            © {new Date().getFullYear()} Proactive Code Defect Detection and CI/CD Risk Prediction System.
          </div>
          <div className="flex items-center gap-6">
            <span>Powered by AST, Ruff, Mypy, Bandit, Radon & Machine Learning</span>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default Layout;
