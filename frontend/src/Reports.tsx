import { useEffect, useState } from "react";

import {
  ApiError,
  exportReport,
  getGstSummary,
  getProfitSummary,
  getPurchasesSummary,
  getSalesSummary,
  getStaffSales,
  getStockValuation,
  type ExportFormat,
  type GstSummaryOut,
  type ProfitSummaryOut,
  type PurchaseSummaryOut,
  type ReportFilters,
  type ReportName,
  type SalesSummaryOut,
  type StaffSalesRowOut,
  type StockValuationOut,
} from "./api";
import { SearchInput, matchesQuery } from "./ListFilters";
import type { NavigateFn } from "./navigation";

type ReportKey = "sales" | "purchases" | "gst" | "profit" | "valuation" | "staff";

const REPORT_TABS: { key: ReportKey; label: string; endpoint: ReportName; costOnly: boolean }[] = [
  { key: "sales", label: "Sales", endpoint: "sales-summary", costOnly: false },
  { key: "purchases", label: "Purchases", endpoint: "purchases-summary", costOnly: false },
  { key: "gst", label: "GST", endpoint: "gst-summary", costOnly: false },
  { key: "profit", label: "Profit", endpoint: "profit", costOnly: true },
  { key: "valuation", label: "Stock valuation", endpoint: "stock-valuation", costOnly: true },
  { key: "staff", label: "Staff sales", endpoint: "staff-sales", costOnly: false },
];

const EXPORT_LABELS: Record<ExportFormat, string> = { csv: "Export CSV", xlsx: "Export Excel", pdf: "Export PDF" };

function money(paise: number) {
  return `₹${(paise / 100).toFixed(2)}`;
}

function StatCards({ items }: { items: [string, string][] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {items.map(([label, value]) => (
        <article key={label} className="border border-[#d9e0dc] bg-white p-4">
          <p className="text-xs font-bold uppercase text-[#617068]">{label}</p>
          <p className="mt-2 text-xl font-bold">{value}</p>
        </article>
      ))}
    </div>
  );
}

export default function Reports({ token, canViewCost, onNavigate }: { token: string; canViewCost: boolean; onNavigate?: NavigateFn }) {
  const [report, setReport] = useState<ReportKey>("sales");
  const [rowSearch, setRowSearch] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [sales, setSales] = useState<SalesSummaryOut | null>(null);
  const [purchases, setPurchases] = useState<PurchaseSummaryOut | null>(null);
  const [gst, setGst] = useState<GstSummaryOut | null>(null);
  const [profit, setProfit] = useState<ProfitSummaryOut | null>(null);
  const [valuation, setValuation] = useState<StockValuationOut | null>(null);
  const [staff, setStaff] = useState<StaffSalesRowOut[]>([]);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [exporting, setExporting] = useState<ExportFormat | "">("");
  const [loading, setLoading] = useState(false);

  const filters: ReportFilters = { from_date: fromDate || undefined, to_date: toDate || undefined };

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError("");
      try {
        if (report === "sales") { const result = await getSalesSummary(token, filters); if (active) setSales(result); }
        else if (report === "purchases") { const result = await getPurchasesSummary(token, filters); if (active) setPurchases(result); }
        else if (report === "gst") { const result = await getGstSummary(token, filters); if (active) setGst(result); }
        else if (report === "profit" && canViewCost) { const result = await getProfitSummary(token, filters); if (active) setProfit(result); }
        else if (report === "valuation" && canViewCost) { const result = await getStockValuation(token); if (active) setValuation(result); }
        else if (report === "staff") { const result = await getStaffSales(token, filters); if (active) setStaff(result); }
      } catch (caught) {
        if (active) setError(caught instanceof ApiError ? caught.detail : "Unable to load report");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => { active = false; };
  }, [token, report, fromDate, toDate, canViewCost]);

  const activeTab = REPORT_TABS.find((item) => item.key === report) ?? REPORT_TABS[0];

  const handleExport = async (format: ExportFormat) => {
    setExporting(format);
    setError("");
    setSaved("");
    try {
      const savedPath = await exportReport(token, activeTab.endpoint, format, filters);
      if (savedPath) setSaved(`Report saved to: ${savedPath}`);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to export report");
    } finally {
      setExporting("");
    }
  };

  const visibleTabs = REPORT_TABS.filter((item) => !item.costOnly || canViewCost);
  const filteredValuationRows = valuation ? valuation.rows.filter((row) => matchesQuery(rowSearch, [
    row.product_name, row.batch_no, row.expiry_date, row.qty_on_hand, row.purchase_rate_paise / 100,
  ])) : [];
  const filteredStaff = staff.filter((row) => matchesQuery(rowSearch, [row.username, row.invoice_count, row.total_paise / 100]));

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Reports</p>
          <h1 className="mt-1 text-2xl font-semibold">Sales, tax, stock and profit</h1>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm font-semibold">From
            <input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} className="ml-2 h-10 border border-[#bcc7c1] bg-white px-3" />
          </label>
          <label className="text-sm font-semibold">To
            <input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} className="ml-2 h-10 border border-[#bcc7c1] bg-white px-3" />
          </label>
          {(fromDate || toDate) && (
            <button type="button" onClick={() => { setFromDate(""); setToDate(""); }} className="h-10 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Clear dates</button>
          )}
        </div>
      </div>

      <div className="mb-5 flex overflow-x-auto border-b border-[#d9e0dc]">
        {visibleTabs.map((item) => (
          <button key={item.key} type="button" onClick={() => setReport(item.key)} className={`h-11 whitespace-nowrap border-b-2 px-4 text-sm font-bold ${report === item.key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}>
            {item.label}
          </button>
        ))}
      </div>

      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      {saved && <p role="status" className="mb-4 border-l-4 border-[#1f7252] bg-[#eef7f1] px-3 py-2 text-sm font-semibold text-[#17362b]">{saved}</p>}

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-[#617068]">{loading ? "Loading..." : `Showing ${activeTab.label.toLowerCase()} report${fromDate || toDate ? ` for ${fromDate || "start"} to ${toDate || "today"}` : " for all dates"}.`}</p>
        <div className="flex flex-wrap items-end gap-2">
          {(report === "valuation" || report === "staff") && (
            <SearchInput value={rowSearch} onChange={setRowSearch} placeholder={report === "valuation" ? "Search product, batch or expiry" : "Search staff or total"} />
          )}
          {(["csv", "xlsx", "pdf"] as const).map((format) => (
            <button key={format} type="button" disabled={exporting !== ""} onClick={() => handleExport(format)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold hover:border-[#1f7252] disabled:cursor-not-allowed disabled:opacity-50">
              {exporting === format ? "Exporting..." : EXPORT_LABELS[format]}
            </button>
          ))}
        </div>
      </div>

      {report === "sales" && sales && (
        <>
          <StatCards items={[
            ["Invoices", String(sales.invoice_count)],
            ["Gross", money(sales.gross_paise)],
            ["Discount", money(sales.discount_paise)],
            ["Taxable value", money(sales.taxable_paise)],
            ["Tax", money(sales.tax_paise)],
            ["Total", money(sales.total_paise)],
            ["Paid", money(sales.paid_paise)],
            ["Credit", money(sales.credit_paise)],
          ]} />
          <div className="mt-5 grid gap-4 border border-[#d9e0dc] bg-white p-5 md:grid-cols-4">
            <div><p className="text-xs font-bold uppercase text-[#617068]">CGST</p><p className="mt-1 font-bold">{money(sales.cgst_paise)}</p></div>
            <div><p className="text-xs font-bold uppercase text-[#617068]">SGST</p><p className="mt-1 font-bold">{money(sales.sgst_paise)}</p></div>
            <div><p className="text-xs font-bold uppercase text-[#617068]">IGST</p><p className="mt-1 font-bold">{money(sales.igst_paise)}</p></div>
            <div><p className="text-xs font-bold uppercase text-[#617068]">Credit notes</p><p className="mt-1 font-bold">{sales.return_count} / {money(sales.return_total_paise)}</p></div>
          </div>
        </>
      )}

      {report === "purchases" && purchases && (
        <StatCards items={[
          ["Purchase invoices", String(purchases.invoice_count)],
          ["Subtotal", money(purchases.subtotal_paise)],
          ["Tax", money(purchases.tax_paise)],
          ["Total", money(purchases.total_paise)],
          ["Purchase returns", String(purchases.return_count)],
          ["Return total", money(purchases.return_total_paise)],
          ["Net purchases", money(purchases.net_purchase_paise)],
        ]} />
      )}

      {report === "gst" && gst && (
        <div className="grid gap-5 xl:grid-cols-2">
          <article>
            <h2 className="mb-3 font-bold">Output GST (sales less credit notes)</h2>
            <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                  <tr><th className="px-4 py-3">Rate</th><th className="px-4 py-3">Taxable</th><th className="px-4 py-3">CGST</th><th className="px-4 py-3">SGST</th><th className="px-4 py-3">IGST</th><th className="px-4 py-3">Tax</th></tr>
                </thead>
                <tbody>
                  {gst.output_rows.length === 0 ? (
                    <tr><td colSpan={6} className="px-4 py-4 text-sm text-[#617068]">No sales in this period.</td></tr>
                  ) : gst.output_rows.map((row) => (
                    <tr key={row.rate_basis_points} className="border-t border-[#e7ece9]">
                      <td className="px-4 py-3 font-bold">{(row.rate_basis_points / 100).toFixed(2)}%</td>
                      <td className="px-4 py-3">{money(row.taxable_paise)}</td>
                      <td className="px-4 py-3">{money(row.cgst_paise)}</td>
                      <td className="px-4 py-3">{money(row.sgst_paise)}</td>
                      <td className="px-4 py-3">{money(row.igst_paise)}</td>
                      <td className="px-4 py-3 font-bold">{money(row.tax_paise)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </article>
          <article>
            <h2 className="mb-3 font-bold">Input GST (purchases less returns)</h2>
            <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                  <tr><th className="px-4 py-3">Rate</th><th className="px-4 py-3">Taxable</th><th className="px-4 py-3">Tax</th></tr>
                </thead>
                <tbody>
                  {gst.input_rows.length === 0 ? (
                    <tr><td colSpan={3} className="px-4 py-4 text-sm text-[#617068]">No purchases in this period.</td></tr>
                  ) : gst.input_rows.map((row) => (
                    <tr key={row.rate_basis_points} className="border-t border-[#e7ece9]">
                      <td className="px-4 py-3 font-bold">{(row.rate_basis_points / 100).toFixed(2)}%</td>
                      <td className="px-4 py-3">{money(row.taxable_paise)}</td>
                      <td className="px-4 py-3 font-bold">{money(row.tax_paise)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </article>
          <div className="xl:col-span-2">
            <StatCards items={[
              ["Output tax", money(gst.output_tax_paise)],
              ["Input tax", money(gst.input_tax_paise)],
              ["Net tax payable", money(gst.net_tax_paise)],
            ]} />
          </div>
        </div>
      )}

      {report === "profit" && profit && (
        <>
          <StatCards items={[
            ["Net revenue", money(profit.net_revenue_paise)],
            ["Cost of goods sold", money(profit.cost_of_goods_sold_paise)],
            ["Cost of returns", money(profit.returns_cost_paise)],
            ["Gross profit", money(profit.gross_profit_paise)],
            ["Cash expenses", money(profit.expenses_paise)],
            ["Net profit", money(profit.net_profit_paise)],
          ]} />
          <p className="mt-4 text-xs text-[#617068]">Management view only. Cost uses the batch purchase rate and expenses come from cash shifts.</p>
        </>
      )}

      {report === "valuation" && valuation && (
        <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
          <div className="flex items-center justify-between border-b border-[#d9e0dc] px-4 py-3">
            <p className="font-bold">Stock valuation as of {valuation.as_of}</p>
            <p className="text-sm font-bold">Total: {money(valuation.total_value_paise)} ({valuation.total_qty_base} units)</p>
          </div>
          <table className="w-full text-left text-sm">
            <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
              <tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Batch</th><th className="px-4 py-3">Expiry</th><th className="px-4 py-3">Qty</th><th className="px-4 py-3">Cost / unit</th><th className="px-4 py-3">Value</th><th className="px-4 py-3">Status</th></tr>
            </thead>
            <tbody>
              {filteredValuationRows.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-4 text-sm text-[#617068]">{valuation.rows.length === 0 ? "No stock on hand." : "No stock rows match this search."}</td></tr>
              ) : filteredValuationRows.map((row) => (
                <tr key={row.batch_id} className="border-t border-[#e7ece9]">
                  <td className="px-4 py-3 font-bold">{onNavigate ? <button type="button" onClick={() => onNavigate("catalogue", { tab: "stock", search: row.batch_no })} className="text-left underline-offset-2 hover:underline">{row.product_name}</button> : row.product_name}</td>
                  <td className="px-4 py-3">{row.batch_no}</td>
                  <td className="px-4 py-3">{row.expiry_date}</td>
                  <td className="px-4 py-3">{row.qty_on_hand}</td>
                  <td className="px-4 py-3">{money(row.purchase_rate_paise)}</td>
                  <td className="px-4 py-3 font-bold">{money(row.value_paise)}</td>
                  <td className="px-4 py-3">{[row.is_quarantined ? "Quarantined" : "", row.is_expired ? "Expired" : ""].filter(Boolean).join(", ") || "OK"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {report === "staff" && (
        <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
              <tr><th className="px-4 py-3">Staff</th><th className="px-4 py-3">Invoices</th><th className="px-4 py-3">Gross</th><th className="px-4 py-3">Discount</th><th className="px-4 py-3">Taxable</th><th className="px-4 py-3">Tax</th><th className="px-4 py-3">Total</th><th className="px-4 py-3">Credit</th></tr>
            </thead>
            <tbody>
              {filteredStaff.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-4 text-sm text-[#617068]">{staff.length === 0 ? "No finalised bills in this period." : "No staff rows match this search."}</td></tr>
              ) : filteredStaff.map((row) => (
                <tr key={row.user_id ?? "unknown"} className="border-t border-[#e7ece9]">
                  <td className="px-4 py-3 font-bold">{row.username}</td>
                  <td className="px-4 py-3">{row.invoice_count}</td>
                  <td className="px-4 py-3">{money(row.gross_paise)}</td>
                  <td className="px-4 py-3">{money(row.discount_paise)}</td>
                  <td className="px-4 py-3">{money(row.taxable_paise)}</td>
                  <td className="px-4 py-3">{money(row.tax_paise)}</td>
                  <td className="px-4 py-3 font-bold">{money(row.total_paise)}</td>
                  <td className="px-4 py-3">{money(row.credit_paise)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
