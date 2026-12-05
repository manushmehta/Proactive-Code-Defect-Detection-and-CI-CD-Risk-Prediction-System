import React from 'react';
import { CheckCircle2, XCircle, Clock, AlertTriangle, AlertCircle, HelpCircle } from 'lucide-react';

export const StatusBadge = ({ status, type = 'status', className = '' }) => {
  // Defensive: extract .status from objects, coerce to string
  const rawStatus = typeof status === 'object' && status !== null
    ? (status.status || 'unknown')
    : (status || 'unknown');
  const norm = String(rawStatus).toLowerCase();

  let style = 'bg-slate-100 text-slate-700 border-slate-200';
  let Icon = HelpCircle;
  let label = String(rawStatus) || 'Unknown';

  if (type === 'risk') {
    switch (norm) {
      case 'low':
        style = 'bg-emerald-50 text-emerald-700 border-emerald-200';
        Icon = CheckCircle2;
        label = 'Low Risk';
        break;
      case 'medium':
        style = 'bg-amber-50 text-amber-700 border-amber-200';
        Icon = AlertTriangle;
        label = 'Medium Risk';
        break;
      case 'high':
        style = 'bg-orange-50 text-orange-700 border-orange-200';
        Icon = AlertCircle;
        label = 'High Risk';
        break;
      case 'critical':
        style = 'bg-rose-50 text-rose-700 border-rose-200';
        Icon = XCircle;
        label = 'Critical Risk';
        break;
      case 'unavailable':
      default:
        style = 'bg-slate-100 text-slate-600 border-slate-200';
        Icon = HelpCircle;
        label = 'Unavailable';
        break;
    }
  } else if (type === 'severity' || type === 'priority') {
    switch (norm) {
      case 'critical':
        style = 'bg-rose-50 text-rose-700 border-rose-200';
        Icon = XCircle;
        label = 'Critical';
        break;
      case 'high':
        style = 'bg-orange-50 text-orange-700 border-orange-200';
        Icon = AlertCircle;
        label = 'High';
        break;
      case 'medium':
        style = 'bg-amber-50 text-amber-700 border-amber-200';
        Icon = AlertTriangle;
        label = 'Medium';
        break;
      case 'low':
        style = 'bg-blue-50 text-blue-700 border-blue-200';
        Icon = CheckCircle2;
        label = 'Low';
        break;
      default:
        style = 'bg-slate-100 text-slate-700 border-slate-200';
        Icon = HelpCircle;
        label = status || 'Info';
        break;
    }
  } else {
    // Pipeline / run status
    switch (norm) {
      case 'completed':
      case 'success':
        style = 'bg-emerald-50 text-emerald-700 border-emerald-200';
        Icon = CheckCircle2;
        label = norm === 'completed' ? 'Completed' : 'Success';
        break;
      case 'running':
        style = 'bg-blue-50 text-blue-700 border-blue-200 animate-pulse';
        Icon = Clock;
        label = 'Running';
        break;
      case 'pending':
        style = 'bg-amber-50 text-amber-700 border-amber-200';
        Icon = Clock;
        label = 'Pending';
        break;
      case 'failed':
      case 'error':
        style = 'bg-rose-50 text-rose-700 border-rose-200';
        Icon = XCircle;
        label = norm === 'failed' ? 'Failed' : 'Error';
        break;
      case 'unavailable':
        style = 'bg-slate-100 text-slate-600 border-slate-200';
        Icon = HelpCircle;
        label = 'Unavailable';
        break;
      default:
        style = 'bg-slate-100 text-slate-700 border-slate-200';
        Icon = HelpCircle;
        label = status || 'Unknown';
        break;
    }
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${style} ${className}`}
    >
      <Icon className="w-3.5 h-3.5 shrink-0" />
      <span>{label}</span>
    </span>
  );
};

export default StatusBadge;
