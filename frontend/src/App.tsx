import { useState, useEffect, useCallback, useRef } from 'react';
import {
  Mic, MicOff, Wifi, WifiOff, Volume2, Languages,
  Zap, AlertCircle, MessageSquare, Settings, Database,
  RefreshCw, Radio, ChevronRight, Receipt
} from 'lucide-react';
import { clsx } from 'clsx';
import { WaveformVisualizer } from './components/WaveformVisualizer';
import { TraceTimeline } from './components/TraceTimeline';
import { HITLQueue } from './components/HITLQueue';
import { TelemetryBar } from './components/TelemetryBar';
import { DatabaseInspector } from './components/DatabaseInspector';
import { DemoProgressTracker } from './components/DemoProgressTracker';
import { ReceiptModal } from './components/ReceiptModal';
import { useVoiceSession } from './hooks/useVoiceSession';
import { fetchDashboard, restockInventory } from './lib/api';
import type { DashboardData, LanguageMode, NoisePreset, Order } from './types';

type RightTab = 'trace' | 'hitl' | 'telemetry' | 'db';

function generateSessionId() {
  return 'vf-' + Math.random().toString(36).slice(2, 10) + '-' + Date.now().toString(36);
}

export default function App() {
  const [sessionId] = useState(generateSessionId);
  const [language, setLanguageState] = useState<LanguageMode>('auto');
  const [rightTab, setRightTab] = useState<RightTab>('trace');
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [textInput, setTextInput] = useState('');
  const [receiptOrder, setReceiptOrder] = useState<Order | null>(null);
  const [dismissedToastId, setDismissedToastId] = useState<string | null>(null);

  const transcriptEndRef = useRef<HTMLDivElement>(null);

  const refreshDashboard = useCallback(async () => {
    setDashboardLoading(true);
    try {
      const data = await fetchDashboard();
      setDashboard(data);
    } catch (e) {
      console.error('Dashboard refresh failed:', e);
    } finally {
      setDashboardLoading(false);
    }
  }, []);

  const [voiceState, voiceActions] = useVoiceSession(refreshDashboard);

  useEffect(() => {
    refreshDashboard();
    const interval = setInterval(refreshDashboard, 5000);
    return () => clearInterval(interval);
  }, [refreshDashboard]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [voiceState.transcript]);

  useEffect(() => {
    if (!voiceState.isConnected) return;
    const interval = setInterval(() => voiceActions.requestTelemetry(), 3000);
    return () => clearInterval(interval);
  }, [voiceState.isConnected, voiceActions]);

  const handleConnect = () => {
    if (voiceState.isConnected) {
      voiceActions.disconnect();
    } else {
      voiceActions.connect(sessionId, language);
    }
  };

  const handleMic = () => {
    if (voiceState.isRecording) {
      voiceActions.stopRecording();
    } else {
      voiceActions.startRecording();
    }
  };

  const handleLanguageChange = (lang: LanguageMode) => {
    setLanguageState(lang);
    voiceActions.setLanguage(lang);
  };

  const handleSendText = (e: React.FormEvent) => {
    e.preventDefault();
    if (textInput.trim() && voiceState.isConnected) {
      voiceActions.sendText(textInput.trim());
      setTextInput('');
    }
  };

  const pendingApprovals = dashboard?.pending_approvals ?? [];
  const lowStockItems = (dashboard?.inventory ?? []).filter(i => i.quantity_in_stock <= i.reorder_level);

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden bg-gray-950 text-gray-100 flex flex-col">
      {/* Header */}
      <header className="border-b border-gray-800 px-6 py-3 flex items-center justify-between bg-gray-900/80 backdrop-blur">
        <div className="flex items-center gap-3">
          <div className="bg-brand-500 rounded-xl p-2">
            <Radio className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white tracking-tight">VaniFlow</h1>
            <p className="text-xs text-gray-400">by VaaniX • PS 02: Voice-Driven Agentic Workflow</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {voiceState.isConnected && (
            <span className="flex items-center gap-1.5 text-xs text-green-400 bg-green-900/30 px-2.5 py-1 rounded-full">
              <span className="w-1.5 h-1.5 bg-green-400 rounded-full animate-pulse" />
              Live Session Active
            </span>
          )}
          {voiceState.isConnected && voiceState.agentStatus !== 'idle' && (
            <span className={clsx(
              'text-xs px-2.5 py-1 rounded-full font-medium',
              voiceState.agentStatus === 'speaking' ? 'bg-brand-900/50 text-brand-300 animate-pulse' :
              voiceState.agentStatus === 'validating' ? 'bg-blue-900/50 text-blue-300 animate-pulse' :
              'bg-emerald-900/40 text-emerald-300'
            )}>
              {voiceState.agentStatus === 'speaking' ? '🔊 Speaking...' :
               voiceState.agentStatus === 'validating' ? '⚙️ Validating Policy...' :
               '🎙️ Listening...'}
            </span>
          )}
          {pendingApprovals.length > 0 && (
            <button
              onClick={() => setRightTab('hitl')}
              className="flex items-center gap-1.5 text-xs text-orange-300 bg-orange-900/40 border border-orange-500/40 px-2.5 py-1 rounded-full animate-pulse-slow"
            >
              <AlertCircle className="w-3.5 h-3.5" />
              {pendingApprovals.length} Awaiting Approval
            </button>
          )}
          {lowStockItems.length > 0 && (
            <button
              onClick={() => setRightTab('db')}
              className="flex items-center gap-1.5 text-xs text-amber-300 bg-amber-900/40 border border-amber-500/40 px-2.5 py-1 rounded-full"
            >
              ⚠️ {lowStockItems.length} Low Stock
            </button>
          )}
          <span className="text-xs text-gray-500 font-mono hidden sm:inline">{sessionId}</span>
        </div>
      </header>

      {/* Main Split Layout */}
      <div className="flex flex-1 flex-col lg:flex-row overflow-hidden">
        {/* LEFT PANEL — Voice App */}
        <div className="w-full lg:w-[420px] shrink-0 flex flex-col border-b lg:border-b-0 lg:border-r border-gray-800 bg-gray-900/40">
          <div className="px-4 py-3 border-b border-gray-800">
            <div className="text-sm font-semibold text-gray-300 flex items-center gap-2">
              <Mic className="w-4 h-4 text-brand-500" />
              Field Voice App — Hands-Free Mode
            </div>
          </div>

          <div className="flex-1 overflow-y-auto scrollbar-thin p-4 space-y-4">
            {/* Language Selector */}
            <div className="space-y-1.5">
              <label className="text-xs text-gray-400 font-semibold uppercase tracking-wide flex items-center gap-1">
                <Languages className="w-3 h-3" /> Agent Reply Language
              </label>
              <div className="grid grid-cols-2 gap-1.5">
                {([
                  { id: 'auto', label: 'Auto (Match User)' },
                  { id: 'tenglish', label: 'Tenglish' },
                  { id: 'hinglish', label: 'Hinglish' },
                  { id: 'english', label: 'English Only' },
                ] as { id: LanguageMode; label: string }[]).map(l => (
                  <button
                    key={l.id}
                    onClick={() => handleLanguageChange(l.id)}
                    className={clsx(
                      'py-1.5 px-2 rounded-lg text-xs font-semibold transition',
                      language === l.id
                        ? 'bg-brand-600 text-white'
                        : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
                    )}
                  >
                    {l.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Street Noise Simulator */}
            <div className="bg-gray-800/60 rounded-xl p-3 space-y-2">
              <div className="flex items-center justify-between">
                <div className="text-xs font-semibold text-gray-300 flex items-center gap-1.5">
                  <Settings className="w-3.5 h-3.5 text-yellow-400" />
                  Street Noise Simulator
                </div>
                <button
                  onClick={voiceActions.toggleNoise}
                  className={clsx(
                    'relative w-10 h-5 rounded-full transition-colors',
                    voiceState.isNoiseMixEnabled ? 'bg-yellow-500' : 'bg-gray-600'
                  )}
                >
                  <span className={clsx(
                    'absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform',
                    voiceState.isNoiseMixEnabled ? 'translate-x-5' : 'translate-x-0'
                  )} />
                </button>
              </div>
              {voiceState.isNoiseMixEnabled && (
                <div className="space-y-2">
                  <div className="grid grid-cols-3 gap-1">
                    {([
                      { id: 'quiet', label: 'Quiet Shop' },
                      { id: 'counter', label: 'Busy Counter' },
                      { id: 'traffic', label: 'Van Traffic' },
                    ] as { id: NoisePreset; label: string }[]).map(p => (
                      <button
                        key={p.id}
                        onClick={() => voiceActions.setNoisePreset(p.id)}
                        className={clsx(
                          'py-1 px-1.5 rounded text-[11px] font-medium transition',
                          voiceState.noisePreset === p.id
                            ? 'bg-yellow-600/80 text-white'
                            : 'bg-gray-900 text-gray-400 hover:bg-gray-700'
                        )}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                  <div className="flex justify-between text-xs text-gray-400">
                    <span>Noise Intensity</span>
                    <span className="font-mono">
                      {Math.round(voiceState.noiseLevel * 100)}%
                      {voiceState.estimatedSnrDb !== null && ` • ~${voiceState.estimatedSnrDb} dB SNR`}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={voiceState.noiseLevel}
                    onChange={e => voiceActions.setNoiseLevel(parseFloat(e.target.value))}
                    className="w-full accent-yellow-400"
                  />
                  <div className="text-[11px] text-yellow-500 flex justify-between">
                    <span>Simulating {voiceState.noisePreset} acoustic environment</span>
                    {voiceState.isRecording && (
                      <span className="font-mono text-gray-400">Mic {(voiceState.micRms * 100).toFixed(1)}%</span>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Waveform + Connect/Mic */}
            <div className="bg-gray-800/40 rounded-xl p-4 space-y-3">
              <WaveformVisualizer isActive={voiceState.isRecording} />

              <div className="flex gap-2">
                <button
                  onClick={handleConnect}
                  className={clsx(
                    'flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-semibold transition',
                    voiceState.isConnected
                      ? 'bg-gray-700 hover:bg-gray-600 text-gray-300'
                      : 'bg-blue-700 hover:bg-blue-600 text-white'
                  )}
                >
                  {voiceState.isConnected ? <WifiOff className="w-4 h-4" /> : <Wifi className="w-4 h-4" />}
                  {voiceState.isConnected ? 'Disconnect' : 'Connect'}
                </button>

                <button
                  onClick={handleMic}
                  disabled={!voiceState.isConnected}
                  className={clsx(
                    'flex-1 flex items-center justify-center gap-2 py-2 rounded-lg text-sm font-bold transition',
                    !voiceState.isConnected ? 'bg-gray-800 text-gray-600 cursor-not-allowed' :
                    voiceState.isRecording
                      ? 'bg-red-600 hover:bg-red-500 text-white animate-pulse'
                      : 'bg-brand-600 hover:bg-brand-500 text-white'
                  )}
                >
                  {voiceState.isRecording ? (
                    <>
                      <MicOff className="w-4 h-4" /> Stop Recording
                    </>
                  ) : (
                    <>
                      <Mic className="w-4 h-4" /> Start Recording
                    </>
                  )}
                </button>
              </div>

              {voiceState.error && (
                <div className="text-xs text-red-400 bg-red-900/20 border border-red-700/40 rounded-lg p-2">
                  ⚠️ {voiceState.error}
                </div>
              )}
            </div>

            {/* Quick fallback actions */}
            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={() => voiceActions.sendText('Confirm the pending order')}
                disabled={!voiceState.isConnected}
                className="text-xs bg-green-900/40 border border-green-700/40 hover:border-green-500 text-green-300 rounded-lg px-3 py-2 disabled:opacity-40 transition"
              >
                ✅ Confirm Pending
              </button>
              <button
                onClick={() => voiceActions.sendText('Cancel that order')}
                disabled={!voiceState.isConnected}
                className="text-xs bg-red-900/40 border border-red-700/40 hover:border-red-500 text-red-300 rounded-lg px-3 py-2 disabled:opacity-40 transition"
              >
                ↩️ Cancel / Reverse
              </button>
            </div>

            {/* Text fallback input */}
            <form onSubmit={handleSendText} className="flex gap-2">
              <input
                type="text"
                value={textInput}
                onChange={e => setTextInput(e.target.value)}
                placeholder="Type a command (text fallback)..."
                disabled={!voiceState.isConnected}
                className="flex-1 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-brand-500 disabled:opacity-40"
              />
              <button
                type="submit"
                disabled={!voiceState.isConnected || !textInput.trim()}
                className="px-3 py-2 bg-brand-600 hover:bg-brand-500 text-white rounded-lg text-sm disabled:opacity-40 transition"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </form>

            {/* Transcript */}
            <div className="space-y-1.5">
              <div className="text-xs text-gray-400 font-semibold uppercase tracking-wide flex items-center gap-1">
                <MessageSquare className="w-3 h-3" /> Live Transcript
              </div>
              <div className="bg-gray-900 rounded-xl p-3 max-h-64 overflow-y-auto scrollbar-thin space-y-2 text-sm">
                {voiceState.transcript.length === 0 ? (
                  <div className="text-gray-600 text-center py-4 text-xs">
                    Connect and start speaking in Hinglish or Tenglish...
                    <br />
                    <span className="text-gray-700 mt-1 block">"Raju Kirana ki 10 crate oil order cheyyi"</span>
                  </div>
                ) : (
                  voiceState.transcript.map(entry => (
                    <div key={entry.id} className={clsx(
                      'p-2 rounded-lg',
                      entry.role === 'user' ? 'bg-blue-900/30 border border-blue-700/30' : 'bg-gray-800/60',
                      entry.is_barge_in && 'border-yellow-500/40 bg-yellow-900/20'
                    )}>
                      <div className={clsx(
                        'text-xs font-semibold mb-0.5',
                        entry.role === 'user' ? 'text-blue-400' : 'text-brand-400',
                        entry.is_barge_in && 'text-yellow-400'
                      )}>
                        {entry.is_barge_in ? '⚡ BARGE-IN' : entry.role === 'user' ? '🎙️ You' : '🤖 VaniFlow'}
                      </div>
                      <div className="text-gray-200">{entry.text}</div>
                      {entry.englishText && (
                        <div className="mt-1 pt-1 border-t border-gray-700/50 text-xs text-emerald-300/90">
                          <span className="font-semibold text-emerald-400">EN: </span>
                          {entry.englishText}
                        </div>
                      )}
                    </div>
                  ))
                )}
                <div ref={transcriptEndRef} />
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT PANEL — Supervisor Dashboard */}
        <div className="flex-1 flex flex-col overflow-hidden">
          <div className="flex border-b border-gray-800 bg-gray-900/40 px-4 overflow-x-auto">
            {([
              { id: 'trace', label: 'Execution Trace', icon: Zap },
              { id: 'hitl', label: `HITL Queue ${pendingApprovals.length > 0 ? `(${pendingApprovals.length})` : ''}`, icon: AlertCircle },
              { id: 'telemetry', label: 'Telemetry', icon: Volume2 },
              { id: 'db', label: 'DB Inspector', icon: Database },
            ] as const).map(tab => (
              <button
                key={tab.id}
                onClick={() => setRightTab(tab.id as RightTab)}
                className={clsx(
                  'flex items-center gap-1.5 px-4 py-3 text-sm font-medium border-b-2 transition whitespace-nowrap',
                  rightTab === tab.id
                    ? 'border-brand-500 text-brand-400'
                    : 'border-transparent text-gray-500 hover:text-gray-300',
                  tab.id === 'hitl' && pendingApprovals.length > 0 && rightTab !== 'hitl'
                    ? 'text-orange-400'
                    : ''
                )}
              >
                <tab.icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            ))}
            <div className="ml-auto flex items-center pr-1">
              <button
                onClick={refreshDashboard}
                disabled={dashboardLoading}
                className="p-2 rounded-lg hover:bg-gray-700 text-gray-500 hover:text-gray-300 transition"
              >
                <RefreshCw className={clsx('w-3.5 h-3.5', dashboardLoading && 'animate-spin')} />
              </button>
            </div>
          </div>

          {/* 7-Step Live Demo Progress Tracker */}
          <DemoProgressTracker traceSteps={voiceState.traceSteps} dashboard={dashboard} />

          {/* Proactive Low-Stock Alert Banner */}
          {lowStockItems.length > 0 && (
            <div className="px-4 py-2 border-b border-amber-500/30 bg-amber-950/30 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="text-amber-300 font-medium">
                ⚠️ Low Stock Alert: {lowStockItems.map(i => `${i.sku} (${i.quantity_in_stock} left)`).join(', ')}
              </span>
              <div className="flex gap-1.5">
                {lowStockItems.map(i => (
                  <button
                    key={i.sku}
                    onClick={async () => { await restockInventory(i.sku, 50); refreshDashboard(); }}
                    className="bg-amber-700 hover:bg-amber-600 text-white font-semibold px-2 py-0.5 rounded transition"
                  >
                    Restock {i.sku} +50
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Live Latency & Unit Economics Bar always visible at top of right panel */}
          <div className="px-4 py-2 border-b border-gray-800/80 bg-gray-900/20 flex flex-wrap items-center gap-4 text-xs font-mono">
            <div>
              <span className="text-gray-500">Turn Latency: </span>
              <span className="text-green-400 font-semibold">
                {voiceState.currentTurnLatency !== null ? `${voiceState.currentTurnLatency.toFixed(0)}ms` : '—'}
              </span>
            </div>
            <div>
              <span className="text-gray-500">Backend: </span>
              <span className="text-blue-400 font-semibold">
                {voiceState.currentBackendLatency !== null ? `${voiceState.currentBackendLatency.toFixed(1)}ms` : '—'}
              </span>
            </div>
            <div>
              <span className="text-gray-500">Audio In/Out: </span>
              <span className="text-gray-300">
                {voiceState.telemetry?.audio_input_seconds?.toFixed(1) ?? '0.0'}s / {voiceState.telemetry?.audio_output_seconds?.toFixed(1) ?? '0.0'}s
              </span>
            </div>
            <div>
              <span className="text-gray-500">Cost: </span>
              <span className="text-emerald-400 font-semibold">
                ₹{((voiceState.telemetry?.estimated_cost_usd ?? 0) * 84).toFixed(3)}
              </span>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto scrollbar-thin p-4">
            {rightTab === 'trace' && (
              <div className="space-y-3">
                <div className="text-xs text-gray-400">
                  Real-time execution trace of every tool call and policy decision.
                  Gemini emits tool calls → FastAPI deterministically validates → result returned.
                </div>
                <TraceTimeline steps={voiceState.traceSteps} />
              </div>
            )}

            {rightTab === 'hitl' && (
              <div className="space-y-3">
                <div className="text-xs text-gray-400">
                  Orders paused for supervisor approval (credit limit breach). Click Approve / Modify / Reject.
                </div>
                <HITLQueue orders={pendingApprovals} onRefresh={refreshDashboard} />
              </div>
            )}

            {rightTab === 'telemetry' && (
              <TelemetryBar
                telemetry={voiceState.telemetry}
                currentTurnLatency={voiceState.currentTurnLatency}
                currentBackendLatency={voiceState.currentBackendLatency}
              />
            )}

            {rightTab === 'db' && (
              <DatabaseInspector
                data={dashboard}
                onRefresh={refreshDashboard}
                onSelectReceipt={(o) => setReceiptOrder(o)}
              />
            )}
          </div>
        </div>
      </div>

      <ReceiptModal
        order={receiptOrder}
        customer={dashboard?.customers.find(c => c.id === receiptOrder?.customer_id)}
        onClose={() => setReceiptOrder(null)}
      />

      {voiceState.lastConfirmedOrderId &&
        voiceState.lastConfirmedOrderId !== dismissedToastId &&
        (() => {
          const confirmed = dashboard?.orders.find(o => o.id === voiceState.lastConfirmedOrderId);
          if (!confirmed) return null;
          return (
            <div className="fixed bottom-4 right-4 z-40 bg-gray-900 border border-emerald-500/50 shadow-2xl rounded-xl px-4 py-3 flex items-center gap-3">
              <div className="text-xs">
                <div className="font-semibold text-emerald-300">
                  Order {confirmed.status === 'REVERSED' ? 'Reversed' : 'Confirmed'} — {confirmed.customer_name}
                </div>
                <div className="text-gray-400">
                  {confirmed.sku} × {confirmed.quantity} (₹{confirmed.total_amount.toLocaleString('en-IN')})
                </div>
              </div>
              <button
                onClick={() => {
                  setReceiptOrder(confirmed);
                  setDismissedToastId(confirmed.id);
                }}
                className="flex items-center gap-1 bg-brand-600 hover:bg-brand-500 text-white text-xs font-semibold px-2.5 py-1.5 rounded-lg transition"
              >
                <Receipt className="w-3.5 h-3.5" />
                View Bill
              </button>
              <button
                onClick={() => setDismissedToastId(confirmed.id)}
                className="text-gray-500 hover:text-gray-300 text-xs px-1"
              >
                ✕
              </button>
            </div>
          );
        })()}
    </div>
  );
}
