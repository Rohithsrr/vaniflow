import { useCallback, useEffect, useRef, useState } from 'react';
import type { WSMessage, TraceStep, TranscriptEntry, Telemetry, Order, NoisePreset } from '../types';

function generateId() {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}

function playHitlChime() {
  try {
    const ctx = new AudioContext();
    const now = ctx.currentTime;
    [587.33, 880].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.08, now + idx * 0.13);
      gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.13 + 0.12);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + idx * 0.13);
      osc.stop(now + idx * 0.13 + 0.13);
    });
    setTimeout(() => ctx.close().catch(() => {}), 500);
  } catch {
    // Ignore audio context restrictions
  }
}

export interface VoiceSessionState {
  isConnected: boolean;
  isRecording: boolean;
  transcript: TranscriptEntry[];
  traceSteps: TraceStep[];
  telemetry: Telemetry | null;
  pendingHITL: Order[];
  sessionId: string;
  error: string | null;
  noiseLevel: number;
  isNoiseMixEnabled: boolean;
  noisePreset: NoisePreset;
  micRms: number;
  estimatedSnrDb: number | null;
  agentStatus: 'idle' | 'listening' | 'validating' | 'speaking';
  lastConfirmedOrderId: string | null;
  currentTurnLatency: number | null;
  currentBackendLatency: number | null;
}

export interface VoiceSessionActions {
  connect: (sessionId: string, language: string) => void;
  disconnect: () => void;
  startRecording: () => void;
  stopRecording: () => void;
  sendText: (text: string) => void;
  setLanguage: (lang: string) => void;
  setNoiseLevel: (level: number) => void;
  setNoisePreset: (preset: NoisePreset) => void;
  toggleNoise: () => void;
  requestTelemetry: () => void;
  playAudio: (data: string) => void;
}

const SAMPLE_RATE = 16000;
const BUFFER_SIZE = 4096;

export function useVoiceSession(onDashboardEvent?: () => void): [VoiceSessionState, VoiceSessionActions] {
  const [state, setState] = useState<VoiceSessionState>({
    isConnected: false,
    isRecording: false,
    transcript: [],
    traceSteps: [],
    telemetry: null,
    pendingHITL: [],
    sessionId: generateId(),
    error: null,
    noiseLevel: 0.25,
    isNoiseMixEnabled: false,
    noisePreset: 'counter',
    micRms: 0,
    estimatedSnrDb: null,
    agentStatus: 'idle',
    lastConfirmedOrderId: null,
    currentTurnLatency: null,
    currentBackendLatency: null,
  });

  const wsRef = useRef<WebSocket | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const outputContextRef = useRef<AudioContext | null>(null);
  const nextPlayTimeRef = useRef<number>(0);
  const noiseLevelRef = useRef(state.noiseLevel);
  const isNoiseMixEnabledRef = useRef(state.isNoiseMixEnabled);
  const noisePresetRef = useRef<NoisePreset>(state.noisePreset);
  const lastMeterUpdateRef = useRef<number>(0);
  const onDashboardEventRef = useRef(onDashboardEvent);

  useEffect(() => { noiseLevelRef.current = state.noiseLevel; }, [state.noiseLevel]);
  useEffect(() => { isNoiseMixEnabledRef.current = state.isNoiseMixEnabled; }, [state.isNoiseMixEnabled]);
  useEffect(() => { noisePresetRef.current = state.noisePreset; }, [state.noisePreset]);
  useEffect(() => { onDashboardEventRef.current = onDashboardEvent; }, [onDashboardEvent]);

  const addTranscript = useCallback((entry: Omit<TranscriptEntry, 'id' | 'timestamp'>) => {
    setState(s => {
      const last = s.transcript[s.transcript.length - 1];
      if (last && last.role === entry.role && !entry.is_barge_in && !last.is_barge_in) {
        const updated = [...s.transcript];
        updated[updated.length - 1] = { ...last, text: last.text + entry.text };
        return { ...s, transcript: updated };
      }
      return {
        ...s,
        transcript: [...s.transcript.slice(-100), { ...entry, id: generateId(), timestamp: Date.now() }],
      };
    });
  }, []);

  const attachTranslation = useCallback((role: 'user' | 'agent', english: string) => {
    setState(s => {
      const updated = [...s.transcript];
      for (let i = updated.length - 1; i >= 0; i--) {
        if (updated[i].role === role && !updated[i].is_barge_in) {
          updated[i] = { ...updated[i], englishText: english };
          break;
        }
      }
      return { ...s, transcript: updated };
    });
  }, []);

  const addTrace = useCallback((step: Omit<TraceStep, 'id' | 'timestamp'>) => {
    setState(s => ({
      ...s,
      traceSteps: [...s.traceSteps.slice(-200), { ...step, id: generateId(), timestamp: Date.now() }],
    }));
  }, []);

  const playAudioData = useCallback(async (b64: string) => {
    try {
      const binary = atob(b64);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);

      if (!outputContextRef.current || outputContextRef.current.state === 'closed') {
        outputContextRef.current = new AudioContext({ sampleRate: 24000 });
        nextPlayTimeRef.current = 0;
      }
      const ctx = outputContextRef.current;
      if (ctx.state === 'suspended') {
        await ctx.resume();
      }

      const int16 = new Int16Array(bytes.buffer);
      const float32 = new Float32Array(int16.length);
      for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768.0;

      const buffer = ctx.createBuffer(1, float32.length, 24000);
      buffer.copyToChannel(float32, 0);

      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.connect(ctx.destination);

      const now = ctx.currentTime;
      const startTime = Math.max(now, nextPlayTimeRef.current);
      source.start(startTime);
      nextPlayTimeRef.current = startTime + buffer.duration;
    } catch (e) {
      console.error('Audio playback error:', e);
    }
  }, []);

  const handleMessage = useCallback((msg: WSMessage) => {
    switch (msg.type) {
      case 'transcript_user':
        addTranscript({ role: 'user', text: msg.text, is_barge_in: false });
        break;
      case 'transcript_agent':
        addTranscript({ role: 'agent', text: msg.text });
        break;
      case 'transcript_translation':
        attachTranslation(msg.role, msg.english);
        break;
      case 'interrupted':
        addTranscript({ role: 'agent', text: '[Barge-in detected — agent interrupted]', is_barge_in: true });
        addTrace({ type: 'interrupted' });
        setState(s => ({ ...s, agentStatus: s.isRecording ? 'listening' : 'idle' }));
        if (outputContextRef.current && outputContextRef.current.state !== 'closed') {
          outputContextRef.current.close().catch(() => {});
          outputContextRef.current = null;
          nextPlayTimeRef.current = 0;
        }
        break;
      case 'turn_complete':
        setState(s => ({
          ...s,
          currentTurnLatency: msg.turn_latency_ms,
          agentStatus: s.isRecording ? 'listening' : 'idle',
        }));
        addTrace({ type: 'turn_complete', turn_latency_ms: msg.turn_latency_ms });
        break;
      case 'tool_call_start':
        setState(s => ({ ...s, agentStatus: 'validating' }));
        addTrace({ type: 'tool_call_start', tool_name: msg.tool_name, args: msg.args, tool_call_id: msg.tool_call_id });
        break;
      case 'tool_call_result':
        addTrace({ type: 'tool_call_result', tool_name: msg.tool_name, result: msg.result, backend_latency_ms: msg.backend_latency_ms, tool_call_id: msg.tool_call_id });
        setState(s => ({
          ...s,
          currentBackendLatency: msg.backend_latency_ms,
          agentStatus: s.isRecording ? 'listening' : 'idle',
          lastConfirmedOrderId:
            (msg.tool_name === 'confirm_order' && msg.result?.status === 'CONFIRMED')
              ? String(msg.result.order_id || '')
              : s.lastConfirmedOrderId,
        }));
        onDashboardEventRef.current?.();
        break;
      case 'hitl_required':
        playHitlChime();
        addTrace({
          type: 'hitl_required',
          result: {
            status: 'PENDING_HITL',
            customer_name: msg.customer_name,
            total_amount: msg.total_amount,
            credit_shortfall: msg.credit_shortfall,
          },
        });
        onDashboardEventRef.current?.();
        break;
      case 'hitl_resolved':
        onDashboardEventRef.current?.();
        break;
      case 'telemetry':
        setState(s => ({ ...s, telemetry: msg.data }));
        break;
      case 'audio_output':
        setState(s => s.agentStatus === 'speaking' ? s : { ...s, agentStatus: 'speaking' });
        playAudioData(msg.data);
        break;
      case 'session_timeout':
        setState(s => ({ ...s, error: `Session timed out: ${msg.reason}`, isConnected: false, isRecording: false }));
        break;
      case 'error':
        setState(s => ({ ...s, error: msg.message }));
        break;
    }
  }, [addTranscript, attachTranslation, addTrace, playAudioData]);

  const connect = useCallback((sessionId: string, language: string) => {
    const wsUrl = `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}/ws/voice/${sessionId}?language=${encodeURIComponent(language)}`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setState(s => ({ ...s, isConnected: true, error: null, sessionId }));
      ws.send(JSON.stringify({ type: 'set_language', language }));
    };

    ws.onmessage = (event) => {
      try {
        const msg: WSMessage = JSON.parse(event.data);
        handleMessage(msg);
      } catch (e) {
        console.error('Failed to parse WS message:', e);
      }
    };

    ws.onerror = () => {
      setState(s => ({ ...s, error: 'WebSocket connection error', isConnected: false }));
    };

    ws.onclose = () => {
      setState(s => ({ ...s, isConnected: false, isRecording: false }));
    };
  }, [handleMessage]);

  const disconnect = useCallback(() => {
    wsRef.current?.close();
    mediaStreamRef.current?.getTracks().forEach(t => t.stop());
    processorRef.current?.disconnect();
    audioContextRef.current?.close().catch(() => {});
    setState(s => ({ ...s, isConnected: false, isRecording: false }));
  }, []);

  const startRecording = useCallback(async () => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { sampleRate: SAMPLE_RATE, channelCount: 1, echoCancellation: true, noiseSuppression: true }
      });
      mediaStreamRef.current = stream;

      const ctx = new AudioContext({ sampleRate: SAMPLE_RATE });
      audioContextRef.current = ctx;

      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(BUFFER_SIZE, 1, 1);
      processorRef.current = processor;

      let lastNoise = 0;
      let sampleCounter = 0;
      processor.onaudioprocess = (e) => {
        if (wsRef.current?.readyState !== WebSocket.OPEN) return;

        const float32 = e.inputBuffer.getChannelData(0);
        const mixed = new Float32Array(float32.length);
        const preset = noisePresetRef.current;
        const presetGain = preset === 'quiet' ? 0.015 : preset === 'counter' ? 0.05 : 0.09;
        const noiseAmp = noiseLevelRef.current * presetGain;

        let speechSqSum = 0;
        let noiseSqSum = 0;

        for (let i = 0; i < float32.length; i++) {
          const raw = float32[i];
          speechSqSum += raw * raw;
          let sample = raw;

          if (isNoiseMixEnabledRef.current) {
            const white = Math.random() * 2 - 1;
            lastNoise = (lastNoise * 0.85) + (white * 0.15);
            // Add low-frequency traffic/engine hum for 'traffic' preset
            const hum = preset === 'traffic' ? Math.sin(sampleCounter * 0.045) * 0.35 : 0;
            const n = (lastNoise * 2.5 + hum) * noiseAmp;
            noiseSqSum += n * n;
            sample = Math.max(-1, Math.min(1, raw + n));
          }
          sampleCounter++;
          mixed[i] = sample;
        }

        const nowMs = performance.now();
        if (nowMs - lastMeterUpdateRef.current > 250) {
          lastMeterUpdateRef.current = nowMs;
          const speechRms = Math.sqrt(speechSqSum / float32.length);
          const noiseRms = isNoiseMixEnabledRef.current ? Math.sqrt(noiseSqSum / float32.length) : 0;
          const snr = isNoiseMixEnabledRef.current && noiseRms > 1e-6 && speechRms > 1e-5
            ? Math.round(20 * Math.log10(speechRms / noiseRms))
            : null;
          setState(s => ({ ...s, micRms: speechRms, estimatedSnrDb: snr }));
        }

        const int16 = new Int16Array(mixed.length);
        for (let i = 0; i < mixed.length; i++) {
          int16[i] = Math.max(-32768, Math.min(32767, mixed[i] * 32768));
        }

        const uint8 = new Uint8Array(int16.buffer);
        let binary = '';
        for (let i = 0; i < uint8.length; i++) {
          binary += String.fromCharCode(uint8[i]);
        }
        const b64 = btoa(binary);
        wsRef.current?.send(JSON.stringify({ type: 'audio_input', data: b64 }));
      };

      source.connect(processor);
      processor.connect(ctx.destination);
      setState(s => ({ ...s, isRecording: true, agentStatus: 'listening', error: null }));
    } catch (e) {
      setState(s => ({ ...s, error: `Microphone access failed: ${e}` }));
    }
  }, []);

  const stopRecording = useCallback(() => {
    processorRef.current?.disconnect();
    mediaStreamRef.current?.getTracks().forEach(t => t.stop());
    audioContextRef.current?.close().catch(() => {});
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'audio_stream_end' }));
    }
    setState(s => ({ ...s, isRecording: false, agentStatus: 'idle' }));
  }, []);

  const sendText = useCallback((text: string) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'text_input', text }));
    }
  }, []);

  const setLanguage = useCallback((lang: string) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'set_language', language: lang }));
    }
  }, []);

  const setNoiseLevel = useCallback((level: number) => {
    setState(s => ({ ...s, noiseLevel: level }));
  }, []);

  const setNoisePreset = useCallback((preset: NoisePreset) => {
    const defaultLevel = preset === 'quiet' ? 0.15 : preset === 'counter' ? 0.30 : 0.55;
    setState(s => ({ ...s, noisePreset: preset, noiseLevel: defaultLevel, isNoiseMixEnabled: true }));
  }, []);

  const toggleNoise = useCallback(() => {
    setState(s => ({ ...s, isNoiseMixEnabled: !s.isNoiseMixEnabled }));
  }, []);

  const requestTelemetry = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'get_telemetry' }));
    }
  }, []);

  const playAudio = useCallback((data: string) => {
    playAudioData(data);
  }, [playAudioData]);

  useEffect(() => {
    return () => {
      wsRef.current?.close();
      mediaStreamRef.current?.getTracks().forEach(t => t.stop());
    };
  }, []);

  const actions: VoiceSessionActions = {
    connect,
    disconnect,
    startRecording,
    stopRecording,
    sendText,
    setLanguage,
    setNoiseLevel,
    setNoisePreset,
    toggleNoise,
    requestTelemetry,
    playAudio,
  };

  return [state, actions];
}
