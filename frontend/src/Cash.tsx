import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  closeCashShift,
  getCurrentCashShift,
  listCashMovements,
  listCashShifts,
  openCashShift,
  recordCashMovement,
  type CashMovementOut,
  type CashShiftOut,
} from "./api";
import { EmptyRow, FilterBar, SearchInput, SelectFilter, matchesQuery } from "./ListFilters";

export default function Cash({ token }: { token: string }) {
  const [shift, setShift] = useState<CashShiftOut | null>(null);
  const [shifts, setShifts] = useState<CashShiftOut[]>([]);
  const [movements, setMovements] = useState<CashMovementOut[]>([]);
  const [counterName, setCounterName] = useState("Main");
  const [openingFloat, setOpeningFloat] = useState("");
  const [countedCash, setCountedCash] = useState("");
  const [closingNote, setClosingNote] = useState("");
  const [movementType, setMovementType] = useState<"expense" | "withdrawal">("expense");
  const [movementAmount, setMovementAmount] = useState("");
  const [movementReason, setMovementReason] = useState("");
  const [movementReference, setMovementReference] = useState("");
  const [shiftSearch, setShiftSearch] = useState("");
  const [shiftStatus, setShiftStatus] = useState("all");
  const [movementSearch, setMovementSearch] = useState("");
  const [movementFilter, setMovementFilter] = useState("all");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError("");
    try {
      const [current, history] = await Promise.all([getCurrentCashShift(token), listCashShifts(token)]);
      setShift(current);
      setShifts(history);
      if (current?.id) setMovements(await listCashMovements(token, current.id));
      else setMovements([]);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to load cash shifts");
    }
  };

  useEffect(() => {
    void load();
  }, [token]);

  const handleOpen = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await openCashShift(token, counterName.trim(), Math.round(Number(openingFloat || 0) * 100));
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to open shift");
    } finally {
      setBusy(false);
    }
  };

  const handleMovement = async (event: FormEvent) => {
    event.preventDefault();
    if (!shift) return;
    setBusy(true);
    setError("");
    try {
      await recordCashMovement(
        token,
        shift.id,
        movementType,
        Math.round(Number(movementAmount) * 100),
        movementReason.trim(),
        movementReference.trim() || null,
      );
      setMovementAmount("");
      setMovementReason("");
      setMovementReference("");
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to record cash movement");
    } finally {
      setBusy(false);
    }
  };

  const handleClose = async (event: FormEvent) => {
    event.preventDefault();
    if (!shift) return;
    setBusy(true);
    setError("");
    try {
      await closeCashShift(token, shift.id, Math.round(Number(countedCash) * 100), closingNote.trim() || null);
      setCountedCash("");
      setClosingNote("");
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to close shift");
    } finally {
      setBusy(false);
    }
  };

  const filteredShifts = shifts.filter((item) => {
    if (shiftStatus !== "all" && item.status !== shiftStatus) return false;
    return matchesQuery(shiftSearch, [
      item.counter_name,
      item.status,
      item.opened_at.slice(0, 10),
      item.closed_at?.slice(0, 10),
      item.opened_by_username,
      item.closed_by_username,
    ]);
  });

  const filteredMovements = movements.filter((movement) => {
    if (movementFilter !== "all" && movement.movement_type !== movementFilter) return false;
    return matchesQuery(movementSearch, [
      movement.movement_type,
      movement.reason,
      movement.reference,
      movement.happened_at.slice(0, 10),
      movement.amount_paise / 100,
    ]);
  });

  return (
    <section>
      <div className="mb-6">
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Cash and close</p>
        <h1 className="mt-1 text-2xl font-semibold">Shift control</h1>
      </div>
      {error && (
        <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">
          {error}
        </p>
      )}

      {!shift ? (
        <form onSubmit={handleOpen} className="max-w-lg border border-[#d9e0dc] bg-white p-5">
          <h2 className="mb-4 font-bold">Open cash shift</h2>
          <div className="grid gap-4 md:grid-cols-2">
            <label className="text-sm font-semibold">Counter
              <input value={counterName} onChange={(event) => setCounterName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="text-sm font-semibold">Opening float (₹)
              <input type="number" min="0" step="0.01" value={openingFloat} onChange={(event) => setOpeningFloat(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
          </div>
          <button type="submit" disabled={busy} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Open shift</button>
        </form>
      ) : (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div>
            <div className="mb-5 grid gap-3 md:grid-cols-4">
              <div className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs text-[#617068]">Opening float</p><p className="mt-1 text-xl font-bold">₹{(shift.opening_float_paise / 100).toFixed(2)}</p></div>
              <div className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs text-[#617068]">Cash sales</p><p className="mt-1 text-xl font-bold">₹{(shift.cash_sales_paise / 100).toFixed(2)}</p></div>
              <div className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs text-[#617068]">Refunds</p><p className="mt-1 text-xl font-bold">₹{(shift.cash_refunds_paise / 100).toFixed(2)}</p></div>
              <div className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs text-[#617068]">Expected cash</p><p className="mt-1 text-xl font-bold">₹{((shift.expected_cash_paise ?? 0) / 100).toFixed(2)}</p></div>
            </div>

            <form onSubmit={handleMovement} className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <h2 className="mb-4 font-bold">Expense or withdrawal</h2>
              <div className="grid gap-4 md:grid-cols-4">
                <label className="text-sm font-semibold">Type
                  <select value={movementType} onChange={(event) => setMovementType(event.target.value as "expense" | "withdrawal")} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                    <option value="expense">Expense</option>
                    <option value="withdrawal">Withdrawal</option>
                  </select>
                </label>
                <label className="text-sm font-semibold">Amount (₹)
                  <input type="number" min="0.01" step="0.01" value={movementAmount} onChange={(event) => setMovementAmount(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold md:col-span-2">Reason
                  <input value={movementReason} onChange={(event) => setMovementReason(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold md:col-span-2">Reference
                  <input value={movementReference} onChange={(event) => setMovementReference(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
              </div>
              <button type="submit" disabled={busy} className="mt-5 h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Record movement</button>
            </form>

            <FilterBar
              shown={filteredMovements.length}
              total={movements.length}
              hasFilters={Boolean(movementSearch || movementFilter !== "all")}
              onReset={() => { setMovementSearch(""); setMovementFilter("all"); }}
            >
              <SearchInput value={movementSearch} onChange={setMovementSearch} placeholder="Search movement reason, reference or date" />
              <SelectFilter
                label="Type"
                value={movementFilter}
                onChange={setMovementFilter}
                options={[["all", "All"], ["expense", "Expense"], ["withdrawal", "Withdrawal"]]}
              />
            </FilterBar>

            <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                  <tr><th className="px-4 py-3">Time</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Reason</th><th className="px-4 py-3">Reference</th><th className="px-4 py-3">Amount</th></tr>
                </thead>
                <tbody>
                  {filteredMovements.length === 0 ? (
                    <EmptyRow colSpan={5} text="No cash movements match these filters." />
                  ) : filteredMovements.map((movement) => (
                    <tr key={movement.id} className="border-t border-[#e7ece9]">
                      <td className="px-4 py-3">{new Date(movement.happened_at).toLocaleString()}</td>
                      <td className="px-4 py-3">{movement.movement_type}</td>
                      <td className="px-4 py-3">{movement.reason}</td>
                      <td className="px-4 py-3">{movement.reference ?? "-"}</td>
                      <td className="px-4 py-3 font-bold">₹{(movement.amount_paise / 100).toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <aside className="h-fit border border-[#d9e0dc] bg-white p-5">
            <h2 className="mb-4 font-bold">Close shift</h2>
            <p className="mb-4 text-sm text-[#617068]">Count the drawer before entering the counted amount.</p>
            <form onSubmit={handleClose}>
              <label className="block text-sm font-semibold">Counted cash (₹)
                <input type="number" min="0" step="0.01" value={countedCash} onChange={(event) => setCountedCash(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="mt-4 block text-sm font-semibold">Closing note
                <input value={closingNote} onChange={(event) => setClosingNote(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <button type="submit" disabled={busy} className="mt-5 h-10 w-full bg-[#1f7252] text-sm font-bold text-white">Close shift</button>
            </form>
          </aside>
        </div>
      )}

      <div className="mt-6">
        <h2 className="mb-3 font-bold">Recent shifts</h2>
        <FilterBar
          shown={filteredShifts.length}
          total={shifts.length}
          hasFilters={Boolean(shiftSearch || shiftStatus !== "all")}
          onReset={() => { setShiftSearch(""); setShiftStatus("all"); }}
        >
          <SearchInput value={shiftSearch} onChange={setShiftSearch} placeholder="Search counter, status, user or date" />
          <SelectFilter
            label="Status"
            value={shiftStatus}
            onChange={setShiftStatus}
            options={[["all", "All"], ["open", "Open"], ["closed", "Closed"]]}
          />
        </FilterBar>
        <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
              <tr><th className="px-4 py-3">Counter</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Opened</th><th className="px-4 py-3">Expected</th><th className="px-4 py-3">Counted</th><th className="px-4 py-3">Difference</th></tr>
            </thead>
            <tbody>
              {filteredShifts.length === 0 ? (
                <EmptyRow colSpan={6} text="No shifts match these filters." />
              ) : filteredShifts.map((item) => (
                <tr key={item.id} className="border-t border-[#e7ece9]">
                  <td className="px-4 py-3 font-bold">{item.counter_name}</td>
                  <td className="px-4 py-3">{item.status}</td>
                  <td className="px-4 py-3">{new Date(item.opened_at).toLocaleString()}</td>
                  <td className="px-4 py-3">{item.expected_cash_paise == null ? "-" : `₹${(item.expected_cash_paise / 100).toFixed(2)}`}</td>
                  <td className="px-4 py-3">{item.counted_cash_paise == null ? "-" : `₹${(item.counted_cash_paise / 100).toFixed(2)}`}</td>
                  <td className="px-4 py-3">{item.difference_paise == null ? "-" : `₹${(item.difference_paise / 100).toFixed(2)}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
