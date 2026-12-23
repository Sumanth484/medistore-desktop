import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, createNumberSeries, createTaxRate, listNumberSeries, listTaxRates, updateNumberSeries, updateTaxRate, type NumberSeriesOut, type TaxRateOut } from "./api";

export default function Configuration({ token, isAdmin }: { token: string; isAdmin: boolean }) {
  const [tab, setTab] = useState<"tax" | "series">("tax");
  const [taxRates, setTaxRates] = useState<TaxRateOut[]>([]);
  const [series, setSeries] = useState<NumberSeriesOut[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [taxName, setTaxName] = useState("");
  const [taxPercent, setTaxPercent] = useState("");
  const [taxFrom, setTaxFrom] = useState(new Date().toISOString().slice(0, 10));
  const [taxTo, setTaxTo] = useState("");
  const [docType, setDocType] = useState("sales_invoice");
  const [prefix, setPrefix] = useState("");
  const [nextNumber, setNextNumber] = useState("1");
  const [width, setWidth] = useState("4");

  const load = async () => {
    setError("");
    try { const [rates, numberSeries] = await Promise.all([listTaxRates(token), listNumberSeries(token)]); setTaxRates(rates); setSeries(numberSeries); }
    catch (caught) { setError(caught instanceof ApiError ? caught.detail : "Unable to load configuration"); }
  };

  useEffect(() => { void load(); }, [token]);

  const handleTax = async (event: FormEvent) => {
    event.preventDefault(); if (!isAdmin) return;
    setBusy(true); setError("");
    try { await createTaxRate(token, { name: taxName.trim(), rate_basis_points: Math.round(Number(taxPercent) * 100), effective_from: taxFrom, effective_to: taxTo || null }); setTaxName(""); setTaxPercent(""); setTaxTo(""); await load(); }
    catch (caught) { setError(caught instanceof ApiError ? caught.detail : "Unable to create tax rate"); } finally { setBusy(false); }
  };

  const handleCreateSeries = async (event: FormEvent) => {
    event.preventDefault(); if (!isAdmin) return;
    setBusy(true); setError("");
    try { await createNumberSeries(token, { doc_type: docType, financial_year: null, prefix: prefix.trim(), next_number: Number(nextNumber), width: Number(width) }); setPrefix(""); await load(); }
    catch (caught) { setError(caught instanceof ApiError ? caught.detail : "Unable to create number series"); } finally { setBusy(false); }
  };

  const closeTaxRate = async (rate: TaxRateOut) => {
    setBusy(true); setError("");
    try { await updateTaxRate(token, rate.id, { effective_to: new Date().toISOString().slice(0, 10) }); await load(); }
    catch (caught) { setError(caught instanceof ApiError ? caught.detail : "Unable to close tax rate"); } finally { setBusy(false); }
  };

  const updateSeriesNext = async (item: NumberSeriesOut, next: number) => {
    setBusy(true); setError("");
    try { await updateNumberSeries(token, item.id, { next_number: next }); await load(); }
    catch (caught) { setError(caught instanceof ApiError ? caught.detail : "Unable to update number series"); } finally { setBusy(false); }
  };

  return (
    <section><div className="mb-6"><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Configuration</p><h1 className="mt-1 text-2xl font-semibold">Tax rates and number series</h1></div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      <div className="mb-5 flex border-b border-[#d9e0dc]"><button type="button" onClick={() => setTab("tax")} className={`h-11 border-b-2 px-4 text-sm font-bold ${tab === "tax" ? "border-[#1f7252]" : "border-transparent text-[#617068]"}`}>GST rates</button><button type="button" onClick={() => setTab("series")} className={`h-11 border-b-2 px-4 text-sm font-bold ${tab === "series" ? "border-[#1f7252]" : "border-transparent text-[#617068]"}`}>Number series</button></div>

      {tab === "tax" && <><form onSubmit={handleTax} className="mb-5 grid gap-4 border border-[#d9e0dc] bg-white p-5 md:grid-cols-5"><label className="text-sm font-semibold">Name<input value={taxName} onChange={(event) => setTaxName(event.target.value)} required disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Rate %<input type="number" min="0" step="0.01" value={taxPercent} onChange={(event) => setTaxPercent(event.target.value)} required disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Effective from<input type="date" value={taxFrom} onChange={(event) => setTaxFrom(event.target.value)} required disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Effective to<input type="date" value={taxTo} onChange={(event) => setTaxTo(event.target.value)} disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><div className="flex items-end"><button type="submit" disabled={busy || !isAdmin} className="h-10 w-full bg-[#1f7252] text-sm font-bold text-white">Add rate</button></div></form><div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Rate</th><th className="px-4 py-3">From</th><th className="px-4 py-3">To</th><th className="px-4 py-3">Action</th></tr></thead><tbody>{taxRates.map((rate) => <tr key={rate.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3 font-bold">{rate.name}</td><td className="px-4 py-3">{rate.rate_basis_points / 100}%</td><td className="px-4 py-3">{rate.effective_from}</td><td className="px-4 py-3">{rate.effective_to ?? "Open"}</td><td className="px-4 py-3">{isAdmin && !rate.effective_to && <button type="button" onClick={() => closeTaxRate(rate)} disabled={busy} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">Close</button>}</td></tr>)}</tbody></table></div></>}

      {tab === "series" && <><form onSubmit={handleCreateSeries} className="mb-5 grid gap-4 border border-[#d9e0dc] bg-white p-5 md:grid-cols-5"><label className="text-sm font-semibold">Document<select value={docType} onChange={(event) => setDocType(event.target.value)} disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="sales_invoice">Sales invoice</option><option value="purchase_invoice">Purchase invoice</option><option value="credit_note">Credit note</option><option value="debit_note">Debit note</option></select></label><label className="text-sm font-semibold">Prefix<input value={prefix} onChange={(event) => setPrefix(event.target.value)} disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Next number<input type="number" min="1" value={nextNumber} onChange={(event) => setNextNumber(event.target.value)} disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Width<input type="number" min="1" max="10" value={width} onChange={(event) => setWidth(event.target.value)} disabled={!isAdmin} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><div className="flex items-end"><button type="submit" disabled={busy || !isAdmin} className="h-10 w-full bg-[#1f7252] text-sm font-bold text-white">Add series</button></div></form><div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Document</th><th className="px-4 py-3">Financial year</th><th className="px-4 py-3">Prefix</th><th className="px-4 py-3">Next number</th><th className="px-4 py-3">Width</th></tr></thead><tbody>{series.map((item) => <tr key={item.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3 font-bold">{item.doc_type}</td><td className="px-4 py-3">{item.financial_year}</td><td className="px-4 py-3">{item.prefix || "-"}</td><td className="px-4 py-3"><input type="number" min="1" defaultValue={item.next_number} onBlur={(event) => isAdmin && updateSeriesNext(item, Number(event.target.value))} disabled={!isAdmin} className="h-9 w-24 border border-[#bcc7c1] px-2" /></td><td className="px-4 py-3">{item.width}</td></tr>)}</tbody></table></div></>}
    </section>
  );
}
