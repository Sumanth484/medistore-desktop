import { useEffect, useState } from "react";

import { ApiError, getAlerts, type AlertsOut, type ExpiryAlertOut, type NonMovingAlertOut } from "./api";
import { SearchInput, matchesQuery } from "./ListFilters";
import type { NavigateFn } from "./navigation";

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function ExpiryTable({ rows, emptyText, onOpen }: { rows: ExpiryAlertOut[]; emptyText: string; onOpen?: (batchNo: string) => void }) {
  return (
    <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
      <table className="w-full text-left text-sm">
        <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
          <tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Batch</th><th className="px-4 py-3">Expiry</th><th className="px-4 py-3">Qty</th><th className="px-4 py-3">Days left</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr><td colSpan={5} className="px-4 py-4 text-sm text-[#617068]">{emptyText}</td></tr>
          ) : rows.map((row) => (
            <tr key={row.batch_id} className="border-t border-[#e7ece9]">
              <td className="px-4 py-3 font-bold">{onOpen ? <button type="button" onClick={() => onOpen(row.batch_no)} className="text-left underline-offset-2 hover:underline">{row.product_name}</button> : row.product_name}</td>
              <td className="px-4 py-3">{row.batch_no}</td>
              <td className="px-4 py-3">{row.expiry_date}</td>
              <td className="px-4 py-3">{row.qty_on_hand}</td>
              <td className={`px-4 py-3 font-bold ${row.days_left < 0 ? "text-[#a33a32]" : "text-[#17362b]"}`}>{row.days_left}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function NonMovingTable({ rows, onOpen }: { rows: NonMovingAlertOut[]; onOpen?: (batchNo: string) => void }) {
  return (
    <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
      <table className="w-full text-left text-sm">
        <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
          <tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Batch</th><th className="px-4 py-3">Expiry</th><th className="px-4 py-3">Qty</th><th className="px-4 py-3">Days without sale</th><th className="px-4 py-3">Bucket</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr><td colSpan={6} className="px-4 py-4 text-sm text-[#617068]">No non-moving stock.</td></tr>
          ) : rows.map((row) => (
            <tr key={row.batch_id} className="border-t border-[#e7ece9]">
              <td className="px-4 py-3 font-bold">{onOpen ? <button type="button" onClick={() => onOpen(row.batch_no)} className="text-left underline-offset-2 hover:underline">{row.product_name}</button> : row.product_name}</td>
              <td className="px-4 py-3">{row.batch_no}</td>
              <td className="px-4 py-3">{row.expiry_date}</td>
              <td className="px-4 py-3">{row.qty_on_hand}</td>
              <td className="px-4 py-3">{row.days_without_sale}</td>
              <td className="px-4 py-3">{row.bucket === "over_180" ? "Over 180 days" : "Over 90 days"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Alerts({ token, onNavigate }: { token: string; onNavigate?: NavigateFn }) {
  const [asOf, setAsOf] = useState(todayIso());
  const [search, setSearch] = useState("");
  const [alerts, setAlerts] = useState<AlertsOut | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const load = async (day: string) => {
    setLoading(true);
    setError("");
    try {
      setAlerts(await getAlerts(token, day || undefined));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to load stock alerts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(asOf); }, [token, asOf]);

  const searchRow = (values: (string | number | null | undefined)[]) => matchesQuery(search, values);
  const lowStock = alerts ? alerts.low_stock.filter((row) => searchRow([row.product_name, row.total_qty_base])) : [];
  const expired = alerts ? alerts.expired.filter((row) => searchRow([row.product_name, row.batch_no, row.expiry_date])) : [];
  const expiring30 = alerts ? alerts.expiring_30.filter((row) => searchRow([row.product_name, row.batch_no, row.expiry_date])) : [];
  const expiring60 = alerts ? alerts.expiring_60.filter((row) => searchRow([row.product_name, row.batch_no, row.expiry_date])) : [];
  const expiring90 = alerts ? alerts.expiring_90.filter((row) => searchRow([row.product_name, row.batch_no, row.expiry_date])) : [];
  const nonMoving = alerts ? alerts.non_moving.filter((row) => searchRow([row.product_name, row.batch_no, row.expiry_date, row.bucket])) : [];
  const openBatch = (batchNo: string) => onNavigate?.("catalogue", { tab: "stock", search: batchNo });

  const cards = alerts ? [
    ["Low stock", alerts.low_stock.length],
    ["Expired", alerts.expired.length],
    ["Expire in 30 days", alerts.expiring_30.length],
    ["Expire in 31-60 days", alerts.expiring_60.length],
    ["Expire in 61-90 days", alerts.expiring_90.length],
    ["Non-moving", alerts.non_moving.length],
  ] as const : [];

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Alerts</p>
          <h1 className="mt-1 text-2xl font-semibold">Stock attention list</h1>
        </div>
        <label className="text-sm font-semibold">As of date
          <input type="date" value={asOf} onChange={(event) => setAsOf(event.target.value)} className="ml-3 h-10 border border-[#bcc7c1] bg-white px-3" />
        </label>
      </div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      <div className="mb-4"><SearchInput value={search} onChange={setSearch} placeholder="Search alerts by product or batch" /></div>
      {loading && !alerts && <p className="text-sm font-semibold text-[#617068]">Loading alerts...</p>}

      {alerts && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-6">
            {cards.map(([label, count]) => (
              <article key={label} className="border border-[#d9e0dc] bg-white p-4">
                <p className="text-xs font-bold uppercase text-[#617068]">{label}</p>
                <p className={`mt-2 text-2xl font-bold ${count > 0 && (label === "Expired" || label === "Low stock") ? "text-[#a33a32]" : ""}`}>{count}</p>
              </article>
            ))}
          </div>

          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            <article>
              <h2 className="mb-3 font-bold">Low stock (below {alerts.low_stock_threshold_base} units)</h2>
              <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
                <table className="w-full text-left text-sm">
                  <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                    <tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Sellable stock</th><th className="px-4 py-3">Threshold</th></tr>
                  </thead>
                  <tbody>
                    {lowStock.length === 0 ? (
                      <tr><td colSpan={3} className="px-4 py-4 text-sm text-[#617068]">No low-stock products match this search.</td></tr>
                    ) : lowStock.map((row) => (
                      <tr key={row.product_id} className="border-t border-[#e7ece9]">
                        <td className="px-4 py-3 font-bold">{onNavigate ? <button type="button" onClick={() => onNavigate("catalogue", { tab: "stock", search: row.product_name })} className="text-left underline-offset-2 hover:underline">{row.product_name}</button> : row.product_name}</td>
                        <td className="px-4 py-3">{row.total_qty_base}</td>
                        <td className="px-4 py-3">{row.threshold_base}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </article>
            <article>
              <h2 className="mb-3 font-bold">Expired stock</h2>
              <ExpiryTable rows={expired} emptyText="No expired stock." onOpen={openBatch} />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Expiring in 30 days</h2>
              <ExpiryTable rows={expiring30} emptyText="No batches in this window." onOpen={openBatch} />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Expiring in 31-60 days</h2>
              <ExpiryTable rows={expiring60} emptyText="No batches in this window." onOpen={openBatch} />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Expiring in 61-90 days</h2>
              <ExpiryTable rows={expiring90} emptyText="No batches in this window." onOpen={openBatch} />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Non-moving stock</h2>
              <NonMovingTable rows={nonMoving} onOpen={openBatch} />
            </article>
          </div>
        </>
      )}
    </section>
  );
}
