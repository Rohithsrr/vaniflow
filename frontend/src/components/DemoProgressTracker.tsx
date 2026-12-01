import { CheckCircle2, Circle } from 'lucide-react';
import { clsx } from 'clsx';
import type { DashboardData, TraceStep } from '../types';

interface Props {
  traceSteps: TraceStep[];
  dashboard: DashboardData | null;
}

export function DemoProgressTracker({ traceSteps, dashboard }: Props) {
  const orders = dashboard?.orders ?? [];
  const audits = dashboard?.audit_logs ?? [];

  const hasOrder = traceSteps.some(s => s.tool_name === 'create_pending_order') || orders.length > 0;
  const hasBargeIn = traceSteps.some(s => s.type === 'interrupted');
  const hasTrace = traceSteps.some(s => s.type === 'tool_call_result' && Array.isArray(s.result?.trace));
  const hasHitlPause = traceSteps.some(s => s.type === 'hitl_required' || s.result?.status === 'PENDING_HITL')
    || orders.some(o => o.status === 'PENDING_APPROVAL')
    || audits.some(a => a.event_type.startsWith('HITL_'));
  const hasHitlApprove = audits.some(a => a.event_type === 'HITL_APPROVE' || a.event_type === 'HITL_MODIFY');
  const hasConfirmed = traceSteps.some(s => s.tool_name === 'confirm_order' && s.result?.status === 'CONFIRMED')
    || orders.some(o => o.status === 'CONFIRMED' || o.status === 'REVERSED');
  const hasReversed = traceSteps.some(s => s.tool_name === 'reverse_order' && s.result?.status === 'REVERSED')
    || orders.some(o => o.status === 'REVERSED');

  const steps = [
    { num: 1, label: 'Order', done: hasOrder },
    { num: 2, label: 'Barge-In', done: hasBargeIn },
    { num: 3, label: 'Trace', done: hasTrace },
    { num: 4, label: 'HITL Pause', done: hasHitlPause },
    { num: 5, label: 'Approved', done: hasHitlApprove },
    { num: 6, label: 'Confirmed', done: hasConfirmed },
    { num: 7, label: 'Reversed', done: hasReversed },
  ];

  const completedCount = steps.filter(s => s.done).length;

  return (
    <div className="px-4 py-2 border-b border-gray-800 bg-gray-900/60 flex items-center gap-2 overflow-x-auto scrollbar-thin">
      <span className="text-[11px] font-semibold uppercase tracking-wider text-gray-400 shrink-0">
        7-Step Demo ({completedCount}/7)
      </span>
      <div className="flex items-center gap-1.5">
        {steps.map((s) => (
          <div
            key={s.num}
            className={clsx(
              'flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium border transition shrink-0',
              s.done
                ? 'bg-emerald-900/40 border-emerald-500/50 text-emerald-300'
                : 'bg-gray-800/60 border-gray-700/60 text-gray-500'
            )}
          >
            {s.done ? (
              <CheckCircle2 className="w-3 h-3 text-emerald-400" />
            ) : (
              <Circle className="w-3 h-3 text-gray-600" />
            )}
            <span>{s.num}. {s.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
