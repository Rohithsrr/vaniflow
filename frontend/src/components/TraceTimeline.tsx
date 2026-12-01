import { CheckCircle, XCircle, Clock, Zap, AlertTriangle, Pause } from 'lucide-react';
import type { TraceStep } from '../types';
import { clsx } from 'clsx';

interface Props {
  steps: TraceStep[];
}

const TOOL_LABELS: Record<string, string> = {
  lookup_customer: '👤 Customer Lookup',
  check_inventory: '📦 Stock Check',
  create_pending_order: '📋 Create Order',
  confirm_order: '✅ Confirm Order',
  reverse_order: '↩️ Reverse Order',
};

function getStepIcon(step: TraceStep) {
  if (step.type === 'interrupted') return <AlertTriangle className="w-4 h-4 text-yellow-400" />;
  if (step.type === 'turn_complete') return <CheckCircle className="w-4 h-4 text-green-400" />;
  if (step.type === 'hitl_required') return <Pause className="w-4 h-4 text-orange-400" />;
  if (step.type === 'tool_call_start') return <Clock className="w-4 h-4 text-blue-400 animate-spin" />;
  if (step.type === 'tool_call_result') {
    const isError = step.result?.status === 'ERROR';
    const isPaused = step.result?.status === 'PENDING_HITL';
    if (isError) return <XCircle className="w-4 h-4 text-red-400" />;
    if (isPaused) return <Pause className="w-4 h-4 text-orange-400" />;
    return <CheckCircle className="w-4 h-4 text-green-400" />;
  }
  return <Zap className="w-4 h-4 text-gray-400" />;
}

function getTraceResult(step: TraceStep): { label: string; color: string } | null {
  if (!step.result) return null;
  const status = step.result.status as string;
  if (status === 'ERROR') return { label: 'FAIL', color: 'text-red-400 bg-red-900/30' };
  if (status === 'PENDING_HITL') return { label: 'PAUSED FOR HITL', color: 'text-orange-400 bg-orange-900/30' };
  if (status === 'DUPLICATE') return { label: 'DUPLICATE (idempotent)', color: 'text-yellow-400 bg-yellow-900/30' };
  if (status === 'CONFIRMED') return { label: 'CONFIRMED', color: 'text-green-400 bg-green-900/30' };
  if (status === 'REVERSED') return { label: 'REVERSED', color: 'text-purple-400 bg-purple-900/30' };

  const trace = step.result.trace as Array<{ step: string; result: string }> | undefined;
  if (trace) {
    const paused = trace.find(t => t.result?.includes('PAUSED'));
    if (paused) return { label: 'PAUSED FOR HITL', color: 'text-orange-400 bg-orange-900/30' };
    const failed = trace.find(t => t.result === 'FAIL');
    if (failed) return { label: `FAIL @ ${failed.step}`, color: 'text-red-400 bg-red-900/30' };
    return { label: 'PASS', color: 'text-green-400 bg-green-900/30' };
  }
  return { label: 'PASS', color: 'text-green-400 bg-green-900/30' };
}

export function TraceTimeline({ steps }: Props) {
  if (steps.length === 0) {
    return (
      <div className="flex items-center justify-center h-32 text-gray-500 text-sm">
        <Zap className="w-4 h-4 mr-2" />
        Waiting for voice commands...
      </div>
    );
  }

  return (
    <div className="space-y-1.5 max-h-[32rem] overflow-y-auto scrollbar-thin pr-1">
      {[...steps].reverse().map((step) => {
        const result = getTraceResult(step);
        const traceList = Array.isArray(step.result?.trace)
          ? (step.result?.trace as Array<{ step: string; result: string; latency_ms?: number }>)
          : null;
        return (
          <div
            key={step.id}
            className={clsx(
              'flex items-start gap-2 p-2.5 rounded-lg text-xs border',
              step.type === 'hitl_required' ? 'border-orange-500/50 bg-orange-900/20' :
              step.type === 'interrupted' ? 'border-yellow-500/50 bg-yellow-900/20' :
              'border-gray-700/50 bg-gray-800/50'
            )}
          >
            <div className="mt-0.5 shrink-0">{getStepIcon(step)}</div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-medium text-gray-200">
                  {step.type === 'tool_call_start' || step.type === 'tool_call_result'
                    ? TOOL_LABELS[step.tool_name || ''] || step.tool_name
                    : step.type === 'interrupted' ? '⚡ Barge-In'
                    : step.type === 'turn_complete' ? '🔁 Turn Complete'
                    : step.type === 'hitl_required' ? '🛑 HITL Required'
                    : step.type}
                </span>
                {result && (
                  <span className={clsx('px-1.5 py-0.5 rounded text-xs font-mono font-bold', result.color)}>
                    {result.label}
                  </span>
                )}
                {step.backend_latency_ms !== undefined && (
                  <span className="text-gray-500 ml-auto font-mono">{step.backend_latency_ms.toFixed(1)}ms</span>
                )}
                {step.turn_latency_ms !== undefined && (
                  <span className="text-gray-500 ml-auto font-mono">{step.turn_latency_ms.toFixed(0)}ms turn</span>
                )}
              </div>
              {step.args && Object.keys(step.args).length > 0 && (
                <div className="text-gray-500 mt-0.5 font-mono truncate">
                  {JSON.stringify(step.args).slice(0, 120)}
                </div>
              )}
              {typeof step.result?.idempotency_key === 'string' && (
                <div className="text-gray-500 mt-0.5 font-mono truncate">
                  idempotency_key: {step.result.idempotency_key}
                </div>
              )}
              {Boolean(step.result?.error) && (
                <div className="text-red-400 mt-0.5">{String(step.result?.error)}</div>
              )}
              {traceList && (
                <div className="mt-1.5 space-y-0.5 border-t border-gray-700/40 pt-1">
                  {traceList.map((t, idx) => (
                    <div key={idx} className="flex items-center gap-1.5 text-gray-400">
                      <span className={clsx(
                        'w-1.5 h-1.5 rounded-full shrink-0',
                        t.result === 'PASS' ? 'bg-green-400' :
                        t.result?.includes('PAUSED') ? 'bg-orange-400' :
                        t.result === 'FAIL' ? 'bg-red-400' : 'bg-yellow-400'
                      )} />
                      <span>{t.step}</span>
                      <span className="font-mono text-gray-300">{t.result}</span>
                      {t.latency_ms !== undefined && <span className="ml-auto font-mono text-gray-500">{t.latency_ms.toFixed(1)}ms</span>}
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="text-gray-600 text-xs shrink-0">
              {new Date(step.timestamp).toLocaleTimeString()}
            </div>
          </div>
        );
      })}
    </div>
  );
}
