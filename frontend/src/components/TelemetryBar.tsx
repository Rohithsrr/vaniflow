import { Zap, Mic, Volume2, IndianRupee, Activity, CheckCircle, AlertTriangle } from 'lucide-react';
import type { Telemetry } from '../types';

interface Props {
  telemetry: Telemetry | null;
  currentTurnLatency: number | null;
  currentBackendLatency: number | null;
}

function Metric({ icon, label, value, unit, color = 'text-white' }: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  unit?: string;
  color?: string;
}) {
  return (
    <div className="bg-gray-800/60 rounded-xl p-3 flex flex-col gap-1 border border-gray-800">
      <div className="flex items-center gap-1 text-gray-400 text-xs">
        {icon}
        {label}
      </div>
      <div className={`font-mono font-bold text-lg ${color}`}>
        {value}
        {unit && <span className="text-xs text-gray-400 ml-1">{unit}</span>}
      </div>
    </div>
  );
}

export function TelemetryBar({ telemetry, currentTurnLatency, currentBackendLatency }: Props) {
  const costINR = telemetry ? telemetry.estimated_cost_usd * 84 : 0;
  const completedOrders = telemetry?.orders_completed ?? 0;
  const costPerOrderUSD = telemetry && completedOrders > 0
    ? telemetry.estimated_cost_usd / completedOrders
    : telemetry?.estimated_cost_usd ?? 0;

  return (
    <div className="space-y-3">
      <div className="text-xs text-gray-400 font-semibold uppercase tracking-wide">
        Live Latency & Unit Economics (Measured)
      </div>
      <div className="grid grid-cols-2 gap-2">
        <Metric
          icon={<Zap className="w-3 h-3" />}
          label="Turn-Taking Latency"
          value={currentTurnLatency !== null ? currentTurnLatency.toFixed(0) : '—'}
          unit="ms"
          color={currentTurnLatency !== null && currentTurnLatency < 600 ? 'text-green-400' : currentTurnLatency !== null && currentTurnLatency < 1200 ? 'text-yellow-400' : 'text-gray-200'}
        />
        <Metric
          icon={<Activity className="w-3 h-3" />}
          label="Backend Latency"
          value={currentBackendLatency !== null ? currentBackendLatency.toFixed(1) : '—'}
          unit="ms"
          color={currentBackendLatency !== null && currentBackendLatency < 100 ? 'text-green-400' : 'text-yellow-400'}
        />
        <Metric
          icon={<Mic className="w-3 h-3" />}
          label="Audio Input"
          value={telemetry?.audio_input_seconds?.toFixed(1) ?? '0.0'}
          unit="sec"
        />
        <Metric
          icon={<Volume2 className="w-3 h-3" />}
          label="Audio Output"
          value={telemetry?.audio_output_seconds?.toFixed(1) ?? '0.0'}
          unit="sec"
        />
        <Metric
          icon={<Zap className="w-3 h-3" />}
          label="Tool Calls"
          value={telemetry?.tool_call_count ?? 0}
        />
        <Metric
          icon={<IndianRupee className="w-3 h-3" />}
          label="Cost / Order"
          value={completedOrders > 0 ? `₹${(costPerOrderUSD * 84).toFixed(3)}` : `₹${costINR.toFixed(3)}`}
          unit={completedOrders > 0 ? 'per order' : 'session'}
          color="text-emerald-400"
        />
        <Metric
          icon={<CheckCircle className="w-3 h-3 text-green-400" />}
          label="Completed Orders"
          value={completedOrders}
          color="text-green-400"
        />
        <Metric
          icon={<AlertTriangle className="w-3 h-3 text-red-400" />}
          label="Failed / Abandoned"
          value={telemetry?.orders_failed ?? 0}
          color="text-red-400"
        />
      </div>
      {telemetry && (
        <div className="text-xs text-gray-500 font-mono bg-gray-900 rounded-lg p-2.5 border border-gray-800">
          avg turn: {telemetry.avg_turn_latency_ms.toFixed(0)}ms |
          avg backend: {telemetry.avg_backend_latency_ms.toFixed(1)}ms |
          turns: {telemetry.turn_count} |
          USD: ${telemetry.estimated_cost_usd.toFixed(6)}
        </div>
      )}
    </div>
  );
}
