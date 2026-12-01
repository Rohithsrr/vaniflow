import { useState } from 'react';
import { Receipt, Copy, Check, X, MessageCircle } from 'lucide-react';
import type { Customer, Order } from '../types';
import { clsx } from 'clsx';

interface Props {
  order: Order | null;
  customer?: Customer;
  onClose: () => void;
}

function formatINR(n: number) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(n);
}

export function ReceiptModal({ order, customer, onClose }: Props) {
  const [copied, setCopied] = useState(false);
  if (!order) return null;

  const isReversed = order.status === 'REVERSED';
  const gstEstimate = Math.round(order.total_amount * 0.05);
  const netSubtotal = order.total_amount - gstEstimate;

  const whatsappText = [
    `*VaniFlow Kirana Khata Receipt*`,
    `Status: *${order.status}*${isReversed ? ' (Compensating Reversal)' : ''}`,
    `Buyer: *${order.customer_name || customer?.name || 'Customer'}*`,
    `Bill / Txn ID: \`${order.transaction_id.slice(0, 12)}\``,
    `Item: ${order.sku} x ${order.quantity} @ ${formatINR(order.unit_price)}`,
    `Total Amount: *${formatINR(order.total_amount)}* (${order.is_credit ? 'Udhaar / Credit' : 'Cash'})`,
    customer ? `Credit Used: ${formatINR(customer.credit_used)} / ${formatINR(customer.credit_limit)}` : '',
    `---`,
    isReversed
      ? `_Note: Order reversed safely. Stock & credit restored._`
      : `_Thank you for ordering via VaniFlow Voice!_`,
  ].filter(Boolean).join('\n');

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(whatsappText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      alert('Copied receipt text:\n\n' + whatsappText);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl max-w-md w-full p-5 space-y-4 shadow-2xl">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Receipt className="w-5 h-5 text-brand-400" />
            <h3 className="font-bold text-white">Kirana Khata Receipt</h3>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-white p-1 rounded-lg">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className={clsx(
          'rounded-xl p-4 border space-y-2.5 text-sm',
          isReversed ? 'bg-purple-950/30 border-purple-500/40' : 'bg-gray-800/60 border-gray-700'
        )}>
          <div className="flex justify-between items-center border-b border-gray-700 pb-2">
            <div>
              <div className="font-bold text-white">{order.customer_name || customer?.name}</div>
              <div className="text-xs text-gray-400 font-mono">Txn: {order.transaction_id.slice(0, 12)}...</div>
            </div>
            <span className={clsx(
              'px-2 py-0.5 rounded-full text-xs font-bold',
              isReversed ? 'bg-purple-900 text-purple-200' : 'bg-green-900 text-green-200'
            )}>
              {order.status}
            </span>
          </div>

          <div className="flex justify-between text-gray-300">
            <span>{order.sku} × {order.quantity}</span>
            <span className="font-mono">{formatINR(netSubtotal)}</span>
          </div>
          <div className="flex justify-between text-gray-400 text-xs">
            <span>GST (5% incl.)</span>
            <span className="font-mono">{formatINR(gstEstimate)}</span>
          </div>
          <div className="flex justify-between font-bold text-white text-base border-t border-gray-700 pt-2">
            <span>Total ({order.is_credit ? 'Udhaar' : 'Cash'})</span>
            <span className="font-mono">{formatINR(order.total_amount)}</span>
          </div>

          {customer && (
            <div className="bg-gray-900/70 rounded-lg p-2 text-xs flex justify-between text-gray-300">
              <span>Ledger Credit Balance:</span>
              <span className="font-mono">
                {formatINR(customer.credit_used)} / {formatINR(customer.credit_limit)} used
              </span>
            </div>
          )}
        </div>

        <div className="bg-gray-950 border border-gray-800 rounded-xl p-3 text-xs text-gray-300 font-mono whitespace-pre-wrap">
          {whatsappText}
        </div>

        <div className="flex gap-2">
          <button
            onClick={handleCopy}
            className="flex-1 flex items-center justify-center gap-2 bg-emerald-700 hover:bg-emerald-600 text-white font-semibold py-2 px-4 rounded-xl text-sm transition"
          >
            {copied ? <Check className="w-4 h-4" /> : <MessageCircle className="w-4 h-4" />}
            {copied ? 'Copied for WhatsApp!' : 'Copy WhatsApp Receipt'}
          </button>
          <button
            onClick={handleCopy}
            className="flex items-center justify-center gap-1 bg-gray-800 hover:bg-gray-700 text-gray-300 px-3 py-2 rounded-xl text-sm"
            title="Copy text"
          >
            <Copy className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
