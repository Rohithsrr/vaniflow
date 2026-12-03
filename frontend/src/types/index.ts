export type OrderStatus =
  | 'PENDING_CONFIRMATION'
  | 'PENDING_APPROVAL'
  | 'CONFIRMED'
  | 'REJECTED'
  | 'REVERSED';

export type LanguageMode = 'auto' | 'hinglish' | 'tenglish' | 'english';
export type NoisePreset = 'quiet' | 'counter' | 'traffic';

export interface Customer {
  id: string;
  name: string;
  phone?: string;
  language_preference: string;
  credit_limit: number;
  credit_used: number;
  credit_available: number;
  address?: string;
  is_active: boolean;
}

export interface InventoryItem {
  id: string;
  sku: string;
  name: string;
  unit: string;
  quantity_in_stock: number;
  price_per_unit: number;
  reorder_level: number;
  is_active: boolean;
}

export interface Order {
  id: string;
  transaction_id: string;
  idempotency_key: string;
  customer_id: string;
  customer_name?: string;
  sku: string;
  quantity: number;
  unit_price: number;
  total_amount: number;
  status: OrderStatus;
  is_credit: boolean;
  session_id?: string;
  approval_notes?: string;
  created_at: string;
  updated_at?: string;
  confirmed_at?: string;
}

export interface AuditLog {
  id: string;
  event_type: string;
  entity_type?: string;
  entity_id?: string;
  old_state?: string;
  new_state?: string;
  performed_by: string;
  session_id?: string;
  details?: string;
  created_at: string;
}

export interface Telemetry {
  session_id: string;
  audio_input_seconds: number;
  audio_output_seconds: number;
  tool_call_count: number;
  orders_completed?: number;
  orders_failed?: number;
  turn_count: number;
  avg_turn_latency_ms: number;
  avg_backend_latency_ms: number;
  estimated_cost_usd: number;
}

export interface TraceStep {
  id: string;
  timestamp: number;
  type: 'tool_call_start' | 'tool_call_result' | 'hitl_required' | 'interrupted' | 'turn_complete';
  tool_name?: string;
  args?: Record<string, unknown>;
  result?: Record<string, unknown>;
  backend_latency_ms?: number;
  turn_latency_ms?: number;
  tool_call_id?: string;
}

export interface TranscriptEntry {
  id: string;
  timestamp: number;
  role: 'user' | 'agent';
  text: string;
  englishText?: string;
  is_barge_in?: boolean;
}

export interface DashboardData {
  customers: Customer[];
  inventory: InventoryItem[];
  orders: Order[];
  pending_approvals: Order[];
  audit_logs: AuditLog[];
  telemetry?: Telemetry;
}

export type WSMessage =
  | { type: 'audio_output'; data: string; mime_type: string }
  | { type: 'transcript_user'; text: string; is_final: boolean }
  | { type: 'transcript_agent'; text: string; is_final: boolean }
  | { type: 'transcript_translation'; role: 'user' | 'agent'; english: string }
  | { type: 'interrupted' }
  | { type: 'turn_complete'; turn_latency_ms: number }
  | { type: 'tool_call_start'; tool_name: string; args: Record<string, unknown>; tool_call_id: string }
  | { type: 'tool_call_result'; tool_name: string; result: Record<string, unknown>; backend_latency_ms: number; tool_call_id: string }
  | { type: 'hitl_required'; order_id: string; customer_name: string; total_amount: number; credit_shortfall: number; hitl_reason?: string }
  | { type: 'hitl_resolved'; result: Record<string, unknown> }
  | { type: 'session_timeout'; reason: string }
  | { type: 'error'; message: string }
  | { type: 'telemetry'; data: Telemetry }
  | { type: 'pong'; session_id: string }
  | { type: 'language_set'; language: string };
