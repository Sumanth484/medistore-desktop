import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  batchRecall,
  createStockCount,
  listStockCounts,
  reconcileStockCount,
  recordStockCount,
  reviewStockCount,
  type RecallResultOut,
  type StockCountOut,
} from "./api";
import { SearchInput, SelectFilter, matchesQuery } from "./ListFilters";
import type { NavigateFn } from "./navigation";

export default function Inventory({
  token,
  onNavigate,
}: {
  token: string;
  onNavigate?: NavigateFn;
}) {
  const [counts, setCounts] = useState<StockCountOut[]>([]);
  const [selectedCount, setSelectedCount] = useState<StockCountOut | null>(null);
  const [rack, setRack] = useState("");
  const [note, setNote] = useState("");
  const [countValues, setCountValues] = useState<Record<string, string>>({});
  const [batchNo, setBatchNo] = useState("");
  const [recall, setRecall] = useState<RecallResultOut | null>(null);
  const [countSearch, setCountSearch] = useState("");
  const [countStatus, setCountStatus] = useState("all");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError("");
    try {
      setCounts(await listStockCounts(token));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to load inventory counts");
    }
  };

  useEffect(() => {
    void load();
  }, [token]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await createStockCount(token, rack.trim(), note.trim() || null);
      setRack("");
      setNote("");
      await load();
      setSelectedCount(created);
      setCountValues(Object.fromEntries(created.lines.map((line) => [line.id, String(line.system_qty_base)])));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to create count");
    } finally {
      setBusy(false);
    }
  };

  const selectCount = (count: StockCountOut) => {
    setSelectedCount(count);
    setCountValues(
      Object.fromEntries(
        count.lines.map((line) => [
          line.id,
          line.counted_qty_base == null ? String(line.system_qty_base) : String(line.counted_qty_base),
        ]),
      ),
    );
  };

  const handleRecord = async () => {
    if (!selectedCount) return;
    setBusy(true);
    setError("");
    try {
      const updated = await recordStockCount(
        token,
        selectedCount.id,
        selectedCount.lines.map((line) => ({
          line_id: line.id,
          counted_qty_base: Number(countValues[line.id] ?? line.system_qty_base),
        })),
      );
      setSelectedCount(updated);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to save count");
    } finally {
      setBusy(false);
    }
  };

  const handleReview = async () => {
    if (!selectedCount) return;
    setBusy(true);
    setError("");
    try {
      const updated = await reviewStockCount(token, selectedCount.id);
      setSelectedCount(updated);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to review count");
    } finally {
      setBusy(false);
    }
  };

  const handleReconcile = async () => {
    if (!selectedCount) return;
    setBusy(true);
    setError("");
    try {
      const updated = await reconcileStockCount(token, selectedCount.id);
      setSelectedCount(updated);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to reconcile count");
    } finally {
      setBusy(false);
    }
  };

  const handleRecall = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      setRecall(await batchRecall(token, batchNo.trim()));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to search batch recall");
    } finally {
      setBusy(false);
    }
  };

  const filteredCounts = counts.filter((count) => {
    if (countStatus !== "all" && count.status !== countStatus) return false;
    return matchesQuery(countSearch, [count.rack, count.note, count.status, count.created_at.slice(0, 10)]);
  });

  return (
    <section>
      <div className="mb-6">
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Inventory</p>
        <h1 className="mt-1 text-2xl font-semibold">Stock counts and recall</h1>
      </div>
      {error && (
        <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">
          {error}
        </p>
      )}

      <div className="grid gap-5 xl:grid-cols-[320px_1fr]">
        <aside className="space-y-5">
          <form onSubmit={handleCreate} className="border border-[#d9e0dc] bg-white p-4">
            <h2 className="mb-4 font-bold">Start rack count</h2>
            <label className="block text-sm font-semibold">Rack
              <input value={rack} onChange={(event) => setRack(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="mt-4 block text-sm font-semibold">Note
              <input value={note} onChange={(event) => setNote(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <button type="submit" disabled={busy} className="mt-5 h-10 w-full bg-[#1f7252] text-sm font-bold text-white">Create count</button>
          </form>

          <div className="border border-[#d9e0dc] bg-white">
            <h2 className="border-b border-[#d9e0dc] px-4 py-3 font-bold">Recent counts</h2>
            <div className="space-y-2 border-b border-[#e7ece9] p-3">
              <SearchInput value={countSearch} onChange={setCountSearch} placeholder="Search rack, note or date" />
              <SelectFilter
                label="Status"
                value={countStatus}
                onChange={setCountStatus}
                options={[["all", "All"], ["draft", "Draft"], ["reviewed", "Reviewed"], ["reconciled", "Reconciled"]]}
              />
            </div>
            {filteredCounts.length === 0 ? (
              <p className="px-4 py-3 text-sm text-[#617068]">No counts match these filters.</p>
            ) : filteredCounts.map((count) => (
              <button
                type="button"
                key={count.id}
                onClick={() => selectCount(count)}
                className={`block w-full border-b border-[#edf0ee] px-4 py-3 text-left ${selectedCount?.id === count.id ? "bg-[#eef2ef]" : "hover:bg-[#f7f9f7]"}`}
              >
                <div className="flex justify-between"><span className="font-bold">Rack {count.rack}</span><span className="text-xs">{count.status}</span></div>
                <div className="mt-1 text-xs text-[#617068]">Difference: {count.difference_units} units · {count.created_at.slice(0, 10)}</div>
              </button>
            ))}
          </div>
        </aside>

        <div>
          <div className="mb-5 border border-[#d9e0dc] bg-white p-4">
            <form onSubmit={handleRecall} className="flex gap-2">
              <input value={batchNo} onChange={(event) => setBatchNo(event.target.value)} placeholder="Search batch number" required className="h-10 min-w-0 flex-1 border border-[#bcc7c1] px-3" />
              <button type="submit" disabled={busy} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Recall batch</button>
            </form>
            {recall && (
              <div className="mt-4 grid gap-4 md:grid-cols-3">
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Batches</p>
                  {recall.batches.length === 0 ? <p className="mt-2 text-sm text-[#617068]">No batches.</p> : recall.batches.map((batch) => (
                    <p key={batch.id} className="mt-2 text-sm">
                      {onNavigate ? (
                        <button type="button" onClick={() => onNavigate("catalogue", { tab: "stock", search: batch.batch_no })} className="text-left font-semibold text-[#1f7252] underline-offset-2 hover:underline">
                          {batch.product_name} / {batch.batch_no}
                        </button>
                      ) : `${batch.product_name} / ${batch.batch_no}`}
                      : {batch.qty_on_hand} units
                    </p>
                  ))}
                </div>
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Purchases</p>
                  {recall.purchases.length === 0 ? <p className="mt-2 text-sm text-[#617068]">No purchases.</p> : recall.purchases.map((item, index) => (
                    <p key={index} className="mt-2 text-sm">
                      {onNavigate ? (
                        <button type="button" onClick={() => onNavigate("purchases", { tab: "history", search: item.invoice_no })} className="text-left font-semibold text-[#1f7252] underline-offset-2 hover:underline">
                          {item.invoice_no}
                        </button>
                      ) : item.invoice_no}
                      {" "}· {item.supplier_name} · {item.quantity_base} units
                    </p>
                  ))}
                </div>
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Affected sales</p>
                  {recall.sales.length === 0 ? <p className="mt-2 text-sm text-[#617068]">No sales.</p> : recall.sales.map((item, index) => (
                    <p key={index} className="mt-2 text-sm">
                      {onNavigate ? (
                        <button type="button" onClick={() => onNavigate("billing", { tab: "invoices", search: item.invoice_no })} className="text-left font-semibold text-[#1f7252] underline-offset-2 hover:underline">
                          {item.invoice_no}
                        </button>
                      ) : item.invoice_no}
                      {" "}· {item.customer_name ?? "Walk-in"}
                    </p>
                  ))}
                </div>
              </div>
            )}
          </div>

          {selectedCount ? (
            <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#d9e0dc] px-4 py-3">
                <div>
                  <p className="font-bold">Rack {selectedCount.rack}</p>
                  <p className="text-xs text-[#617068]">Status: {selectedCount.status}{selectedCount.note ? ` · ${selectedCount.note}` : ""}</p>
                </div>
                <div className="flex gap-2">
                  <button type="button" onClick={handleRecord} disabled={busy || selectedCount.status !== "draft"} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Save counts</button>
                  <button type="button" onClick={handleReview} disabled={busy || selectedCount.status !== "draft"} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Review</button>
                  <button type="button" onClick={handleReconcile} disabled={busy || selectedCount.status !== "reviewed"} className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white">Reconcile</button>
                </div>
              </div>
              <table className="w-full text-left text-sm">
                <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                  <tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Batch</th><th className="px-4 py-3">System</th><th className="px-4 py-3">Counted</th><th className="px-4 py-3">Difference</th></tr>
                </thead>
                <tbody>
                  {selectedCount.lines.map((line) => (
                    <tr key={line.id} className="border-t border-[#e7ece9]">
                      <td className="px-4 py-3 font-bold">{line.product_name}</td>
                      <td className="px-4 py-3">{line.batch_no}</td>
                      <td className="px-4 py-3">{line.system_qty_base}</td>
                      <td className="px-4 py-3">
                        <input type="number" min="0" value={countValues[line.id] ?? "0"} onChange={(event) => setCountValues((current) => ({ ...current, [line.id]: event.target.value }))} disabled={selectedCount.status !== "draft"} className="h-9 w-24 border border-[#bcc7c1] px-2" />
                      </td>
                      <td className="px-4 py-3">{line.difference_qty_base ?? "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="border border-[#d9e0dc] bg-white p-5 text-sm text-[#617068]">Select a rack count to view and count its lines.</p>
          )}
        </div>
      </div>
    </section>
  );
}
