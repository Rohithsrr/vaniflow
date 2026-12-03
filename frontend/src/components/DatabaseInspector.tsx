import { useState } from 'react';
import { Database, RefreshCw, UserPlus, RotateCcw, Receipt, PackagePlus } from 'lucide-react';
import type { DashboardData, Order } from '../types';
import { createCustomer, resetDemoData, restockInventory } from '../lib/api';
import { clsx } from 'clsx';

interface Props {
  data: DashboardData | null;
  onRefresh: () => void;
  onSelectReceipt?: (order: Order) => void;
}

const STATUS_COLORS: Record<string, string> = {
  PENDING_CONFIRMATION: 'bg-blue-900/60 text-blue-300',
  PENDING_APPROVAL: 'bg-orange-900/60 text-orange-300',
  CONFIRMED: 'bg-green-900/60 text-green-300',
  REJECTED: 'bg-red-900/60 text-red-300',
  REVERSED: 'bg-purple-900/60 text-purple-300',
};

function formatINR(n: number) {
  return new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(n);
}

function TableSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold text-gray-400 uppercase tracking-wide">{title}</div>
      <div className="overflow-x-auto">{children}</div>
    </div>
  );
}

export function DatabaseInspector({ data, onRefresh, onSelectReceipt }: Props) {
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [creditLimit, setCreditLimit] = useState('50000');
  const [langPref, setLangPref] = useState('hinglish');
  const [busy, setBusy] = useState(false);

  async function handleAddCustomer(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await createCustomer({
        name: name.trim(),
        phone: phone.trim() || undefined,
        language_preference: langPref,
        credit_limit: parseFloat(creditLimit) || 50000,
      });
      setName('');
      setPhone('');
      setShowAdd(false);
      onRefresh();
    } catch (err) {
      alert(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleResetDemo() {
    setBusy(true);
    try {
      await resetDemoData();
      onRefresh();
    } catch (err) {
      alert(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRestock(sku: string) {
    setBusy(true);
    try {
      await restockInventory(sku, 50);
      onRefresh();
    } catch (err) {
      alert(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-gray-300">
          <Database className="w-4 h-4" />
          Live DB Inspector
        </div>
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setShowAdd(!showAdd)}
            className="flex items-center gap-1 text-xs bg-brand-600 hover:bg-brand-500 text-white px-2.5 py-1 rounded-lg transition"
          >
            <UserPlus className="w-3.5 h-3.5" />
            Add Customer
          </button>
          <button
            onClick={handleResetDemo}
            disabled={busy}
            className="flex items-center gap-1 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 px-2.5 py-1 rounded-lg transition border border-gray-700"
          >
            <RotateCcw className="w-3 h-3" />
            Reset Demo
          </button>
          <button
            onClick={onRefresh}
            className="p-1.5 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-white transition"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {showAdd && (
        <form onSubmit={handleAddCustomer} className="bg-gray-800/60 border border-gray-700 rounded-xl p-3 space-y-2">
          <div className="text-xs font-semibold text-gray-300">New Kirana Customer</div>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              required
              placeholder="Shop Name (e.g. Sharma Kirana)"
              value={name}
              onChange={e => setName(e.target.value)}
              className="bg-gray-900 border border-gray-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
            />
            <input
              type="text"
              placeholder="Phone (optional)"
              value={phone}
              onChange={e => setPhone(e.target.value)}
              className="bg-gray-900 border border-gray-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
            />
            <input
              type="number"
              min={0}
              placeholder="Credit Limit (INR)"
              value={creditLimit}
              onChange={e => setCreditLimit(e.target.value)}
              className="bg-gray-900 border border-gray-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
            />
            <select
              value={langPref}
              onChange={e => setLangPref(e.target.value)}
              className="bg-gray-900 border border-gray-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
            >
              <option value="hinglish">Hinglish</option>
              <option value="tenglish">Tenglish</option>
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="text-xs text-gray-400 px-2 py-1">Cancel</button>
            <button type="submit" disabled={busy} className="text-xs bg-green-700 hover:bg-green-600 text-white font-semibold px-3 py-1 rounded-lg">
              Save Customer
            </button>
          </div>
        </form>
      )}

      <TableSection title={`Orders (${data?.orders?.length ?? 0})`}>
        <table className="w-full text-xs">
          <thead>
            <tr className="text-gray-500 border-b border-gray-700">
              <th className="text-left pb-1">Customer</th>
              <th className="text-left pb-1">SKU</th>
              <th className="text-right pb-1">Qty</th>
              <th className="text-right pb-1">Amount</th>
              <th className="text-left pb-1 pl-2">Mode</th>
              <th className="text-left pb-1 pl-2">Status</th>
              <th className="text-right pb-1">Bill</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-800">
            {(data?.orders ?? []).slice(0, 10).map(o => (
              <tr key={o.id} className="hover:bg-gray-800/30">
                <td className="py-1.5 text-gray-300 max-w-28 truncate">{o.customer_name ?? '—'}</td>
                <td className="py-1.5 text-gray-400 font-mono text-xs">{o.sku}</td>
                <td className="py-1.5 text-right text-gray-300">{o.quantity}</td>
                <td className="py-1.5 text-right text-gray-300">₹{formatINR(o.total_amount)}</td>
                <td className="py-1.5 pl-2">
                  <span className={clsx(
                    'px-1.5 py-0.5 rounded text-xs',
                    o.is_credit ? 'bg-amber-900/50 text-amber-300' : 'bg-slate-800 text-slate-300'
                  )}>
                    {o.is_credit ? 'Udhaar' : 'Cash'}
                  </span>
                </td>
                <td className="py-1.5 pl-2">
                  <span className={clsx('px-1.5 py-0.5 rounded text-xs', STATUS_COLORS[o.status] ?? 'bg-gray-700 text-gray-300')}>
                    {o.status}
                  </span>
                </td>
                <td className="py-1.5 text-right">
                  {(o.status === 'CONFIRMED' || o.status === 'REVERSED') && onSelectReceipt && (
                    <button
                      onClick={() => onSelectReceipt(o)}
                      className="inline-flex items-center gap-1 text-[11px] text-brand-400 hover:text-brand-300 bg-brand-950/40 px-1.5 py-0.5 rounded"
                      title="View Kirana Receipt"
                    >
                      <Receipt className="w-3 h-3" />
                      Bill
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableSection>

      <TableSection title="Inventory">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-gray-500 border-b border-gray-700">
              <th className="text-left pb-1">SKU</th>
              <th className="text-right pb-1">Stock</th>
              <th className="text-right pb-1">Price</th>
              <th className="text-left pb-1 pl-2">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-800">
            {(data?.inventory ?? []).map(item => (
              <tr key={item.id} className="hover:bg-gray-800/30">
                <td className="py-1.5 text-gray-300 font-mono">{item.sku}</td>
                <td className={clsx(
                  'py-1.5 text-right font-mono',
                  item.quantity_in_stock <= item.reorder_level ? 'text-red-400' : 'text-green-400'
                )}>
                  {item.quantity_in_stock}
                </td>
                <td className="py-1.5 text-right text-gray-300">₹{formatINR(item.price_per_unit)}</td>
                <td className="py-1.5 pl-2 text-xs">
                  {item.quantity_in_stock <= item.reorder_level ? (
                    <div className="flex items-center gap-1.5">
                      <span className="text-red-400 font-semibold">⚠️ Low</span>
                      <button
                        onClick={() => handleRestock(item.sku)}
                        disabled={busy}
                        className="inline-flex items-center gap-0.5 bg-amber-900/50 hover:bg-amber-800/70 text-amber-200 px-1.5 py-0.5 rounded text-[11px] transition disabled:opacity-40"
                      >
                        <PackagePlus className="w-3 h-3" /> +50
                      </button>
                    </div>
                  ) : (
                    <span className="text-green-400">✓ OK</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableSection>

      <TableSection title="Customers (Credit)">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-gray-500 border-b border-gray-700">
              <th className="text-left pb-1">Name</th>
              <th className="text-right pb-1">Used</th>
              <th className="text-right pb-1">Limit</th>
              <th className="text-right pb-1">Avail</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-800">
            {(data?.customers ?? []).map(c => (
              <tr key={c.id} className="hover:bg-gray-800/30">
                <td className="py-1.5 text-gray-300 max-w-28 truncate">{c.name}</td>
                <td className="py-1.5 text-right text-gray-300 font-mono">₹{formatINR(c.credit_used)}</td>
                <td className="py-1.5 text-right text-gray-400 font-mono">₹{formatINR(c.credit_limit)}</td>
                <td className={clsx(
                  'py-1.5 text-right font-mono',
                  c.credit_available < 5000 ? 'text-red-400' : 'text-green-400'
                )}>
                  ₹{formatINR(c.credit_available)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableSection>

      <TableSection title="Audit Log (last 10)">
        <div className="space-y-1 max-h-48 overflow-y-auto scrollbar-thin">
          {(data?.audit_logs ?? []).slice(0, 10).map(log => (
            <div key={log.id} className="flex items-start gap-2 text-xs py-0.5">
              <span className={clsx(
                'shrink-0 px-1.5 py-0.5 rounded font-mono text-xs',
                log.event_type.includes('REVERSED') ? 'bg-purple-900/60 text-purple-300' :
                log.event_type.includes('CONFIRMED') ? 'bg-green-900/60 text-green-300' :
                log.event_type.includes('HITL') ? 'bg-orange-900/60 text-orange-300' :
                'bg-gray-700 text-gray-400'
              )}>
                {log.event_type}
              </span>
              <span className="text-gray-400 truncate">{log.details}</span>
            </div>
          ))}
        </div>
      </TableSection>
    </div>
  );
}
