import { AlertCircle, CheckCircle, XCircle, Edit3, IndianRupee } from 'lucide-react';
import type { Order } from '../types';
import { hitlAction } from '../lib/api';
import { useState } from 'react';

interface Props {
  orders: Order[];
  onRefresh: () => void;
}

function formatINR(amount: number) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(amount);
}

function HITLCard({ order, onRefresh }: { order: Order; onRefresh: () => void }) {
  const [loading, setLoading] = useState(false);
  const [modQty, setModQty] = useState(String(order.quantity));
  const [showModify, setShowModify] = useState(false);
  const [notes, setNotes] = useState('');

  const hitlData = order as Order & { credit_shortfall?: number; customer_name?: string };

  async function doAction(action: string) {
    setLoading(true);
    try {
      const parsedQty = action === 'modify' ? parseInt(modQty, 10) : undefined;
      if (action === 'modify' && (!parsedQty || parsedQty <= 0)) {
        alert('Please enter a valid positive quantity');
        setLoading(false);
        return;
      }
      await hitlAction(order.id, action, parsedQty, notes || undefined);
      setShowModify(false);
      onRefresh();
    } catch (e) {
      alert(`Action failed: ${e}`);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="border border-orange-500/60 bg-orange-900/20 rounded-xl p-4 space-y-3">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-2">
          <AlertCircle className="w-5 h-5 text-orange-400 shrink-0" />
          <div>
            <div className="font-semibold text-orange-300">{order.customer_name || 'Unknown Customer'}</div>
            <div className="text-xs text-gray-400 font-mono">{order.transaction_id?.slice(0, 8)}... • {order.sku}</div>
          </div>
        </div>
        <span className="text-xs bg-orange-900 text-orange-300 px-2 py-1 rounded-full font-mono">
          {order.approval_notes && !hitlData.credit_shortfall ? 'AMBIGUOUS AUDIO' : 'CREDIT LIMIT BREACH'}
        </span>
      </div>
      {order.approval_notes && (
        <div className="text-xs text-amber-200 bg-amber-950/40 border border-amber-500/30 rounded-lg px-2.5 py-1.5">
          Reason: {order.approval_notes}
        </div>
      )}

      <div className="grid grid-cols-2 gap-2 text-sm">
        <div className="bg-gray-800/60 rounded-lg p-2">
          <div className="text-gray-400 text-xs">Order Amount</div>
          <div className="font-bold text-white flex items-center gap-1">
            <IndianRupee className="w-3 h-3" />
            {formatINR(order.total_amount).replace('₹', '')}
          </div>
        </div>
        <div className="bg-gray-800/60 rounded-lg p-2">
          <div className="text-gray-400 text-xs">Qty × Price</div>
          <div className="font-bold text-white">{order.quantity} × {formatINR(order.unit_price)}</div>
        </div>
        {hitlData.credit_shortfall !== undefined && hitlData.credit_shortfall > 0 && (
          <div className="col-span-2 bg-red-900/30 border border-red-500/40 rounded-lg p-2">
            <div className="text-red-300 text-xs">Over-Limit Amount</div>
            <div className="font-bold text-red-300">{formatINR(hitlData.credit_shortfall)}</div>
          </div>
        )}
      </div>

      {showModify && (
        <div className="flex gap-2">
          <input
            type="number"
            min={1}
            placeholder="New quantity"
            value={modQty}
            onChange={e => setModQty(e.target.value)}
            className="flex-1 bg-gray-800 border border-gray-600 rounded-lg px-3 py-1.5 text-sm text-white"
          />
          <button
            onClick={() => doAction('modify')}
            disabled={loading}
            className="bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold px-3 py-1.5 rounded-lg transition"
          >
            Save & Resume
          </button>
        </div>
      )}

      <input
        type="text"
        placeholder="Approval notes (optional)"
        value={notes}
        onChange={e => setNotes(e.target.value)}
        className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-1.5 text-xs text-white"
      />

      <div className="flex gap-2">
        <button
          onClick={() => doAction('approve')}
          disabled={loading}
          className="flex-1 flex items-center justify-center gap-1 bg-green-700 hover:bg-green-600 disabled:opacity-50 text-white text-sm font-semibold px-3 py-2 rounded-lg transition"
        >
          <CheckCircle className="w-4 h-4" />
          Approve & Commit
        </button>
        <button
          onClick={() => setShowModify(!showModify)}
          disabled={loading}
          className="flex items-center justify-center gap-1 bg-blue-700 hover:bg-blue-600 disabled:opacity-50 text-white text-sm px-3 py-2 rounded-lg transition"
        >
          <Edit3 className="w-4 h-4" />
          Modify Qty
        </button>
        <button
          onClick={() => doAction('reject')}
          disabled={loading}
          className="flex items-center justify-center gap-1 bg-red-800 hover:bg-red-700 disabled:opacity-50 text-white text-sm px-3 py-2 rounded-lg transition"
        >
          <XCircle className="w-4 h-4" />
          Reject
        </button>
      </div>
    </div>
  );
}

export function HITLQueue({ orders, onRefresh }: Props) {
  if (orders.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-28 text-gray-500 text-sm">
        <CheckCircle className="w-6 h-6 mb-1.5 text-green-600" />
        No pending approvals
      </div>
    );
  }

  return (
    <div className="space-y-3 max-h-[32rem] overflow-y-auto scrollbar-thin pr-1">
      {orders.map(o => <HITLCard key={o.id} order={o} onRefresh={onRefresh} />)}
    </div>
  );
}
