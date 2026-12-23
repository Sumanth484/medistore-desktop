import { useEffect, useState } from "react";

import { ApiError, getAlerts, type AlertsOut, type ExpiryAlertOut, type NonMovingAlertOut } from "./api";

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function ExpiryTable({ rows, emptyText }: { rows: ExpiryAlertOut[]; emptyText: string }) {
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
              <td className="px-4 py-3 font-bold">{row.product_name}</td>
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

function NonMovingTable({ rows }: { rows: NonMovingAlertOut[] }) {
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
              <td className="px-4 py-3 font-bold">{row.product_name}</td>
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

export default function Alerts({ token }: { token: string }) {
  const [asOf, setAsOf] = useState(todayIso());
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
                    {alerts.low_stock.length === 0 ? (
                      <tr><td colSpan={3} className="px-4 py-4 text-sm text-[#617068]">No low-stock products.</td></tr>
                    ) : alerts.low_stock.map((row) => (
                      <tr key={row.product_id} className="border-t border-[#e7ece9]">
                        <td className="px-4 py-3 font-bold">{row.product_name}</td>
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
              <ExpiryTable rows={alerts.expired} emptyText="No expired stock." />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Expiring in 30 days</h2>
              <ExpiryTable rows={alerts.expiring_30} emptyText="No batches in this window." />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Expiring in 31-60 days</h2>
              <ExpiryTable rows={alerts.expiring_60} emptyText="No batches in this window." />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Expiring in 61-90 days</h2>
              <ExpiryTable rows={alerts.expiring_90} emptyText="No batches in this window." />
            </article>
            <article>
              <h2 className="mb-3 font-bold">Non-moving stock</h2>
              <NonMovingTable rows={alerts.non_moving} />
            </article>
          </div>
        </>
      )}
    </section>
  );
}
