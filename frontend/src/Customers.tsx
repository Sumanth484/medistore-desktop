import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createCustomer,
  customerAgeing,
  customerLedger,
  listCustomers,
  recordCustomerPayment,
  updateCustomer,
  type CustomerAgeingOut,
  type CustomerLedgerOut,
  type CustomerOut,
} from "./api";

type Tab = "customers" | "collections" | "ageing";

export default function Customers({ token }: { token: string }) {
  const [tab, setTab] = useState<Tab>("customers");
  const [customers, setCustomers] = useState<CustomerOut[]>([]);
  const [ageing, setAgeing] = useState<CustomerAgeingOut[]>([]);
  const [ledger, setLedger] = useState<CustomerLedgerOut[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [creditLimit, setCreditLimit] = useState("");
  const [paymentAmount, setPaymentAmount] = useState("");
  const [paymentDate, setPaymentDate] = useState(new Date().toISOString().slice(0, 10));
  const [paymentMode, setPaymentMode] = useState("cash");
  const [paymentReference, setPaymentReference] = useState("");
  const [paymentNote, setPaymentNote] = useState("");

  const loadCustomers = () => listCustomers(token, search).then(setCustomers);

  useEffect(() => {
    Promise.all([listCustomers(token), customerAgeing(token)])
      .then(([customerRows, ageingRows]) => { setCustomers(customerRows); setAgeing(ageingRows); })
      .catch(handleError);
  }, [token]);

  useEffect(() => {
    setError("");
    if (tab === "customers") loadCustomers().catch(handleError);
    if (tab === "ageing") customerAgeing(token).then(setAgeing).catch(handleError);
  }, [tab, search, token]);

  useEffect(() => {
    if (!selectedCustomerId) { setLedger([]); return; }
    customerLedger(token, selectedCustomerId).then(setLedger).catch(handleError);
  }, [selectedCustomerId, token]);

  function handleError(caught: unknown) {
    setError(caught instanceof ApiError ? caught.detail : "Unable to load customer data");
  }

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      await createCustomer(token, { name: name.trim(), phone: phone.trim(), credit_limit_paise: Math.round(Number(creditLimit || 0) * 100) });
      setName(""); setPhone(""); setCreditLimit(""); setShowForm(false); await loadCustomers();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleCollection = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      await recordCustomerPayment(token, selectedCustomerId, { amount_paise: Math.round(Number(paymentAmount) * 100), received_on: paymentDate, mode: paymentMode, reference: paymentReference.trim() || null, note: paymentNote.trim() || null });
      setPaymentAmount(""); setPaymentReference(""); setPaymentNote("");
      await Promise.all([loadCustomers(), customerAgeing(token).then(setAgeing), customerLedger(token, selectedCustomerId).then(setLedger)]);
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const toggleCustomer = async (customer: CustomerOut) => {
    setBusy(true); setError("");
    try { await updateCustomer(token, customer.id, { is_active: !customer.is_active }); await loadCustomers(); } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  return (
    <section>
      <div className="mb-6 flex items-end justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Customers</p><h1 className="mt-1 text-2xl font-semibold">Profiles, credit and collections</h1></div>{tab === "customers" && <button type="button" onClick={() => setShowForm((value) => !value)} className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white">{showForm ? "Close form" : "Add customer"}</button>}</div>
      <div className="mb-5 flex border-b border-[#d9e0dc]">{([["customers", "Customers"], ["collections", "Collections"], ["ageing", "Ageing"]] as const).map(([key, label]) => <button key={key} type="button" onClick={() => setTab(key)} className={`h-11 border-b-2 px-4 text-sm font-bold ${tab === key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}>{label}</button>)}</div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}

      {tab === "customers" && <>
        {showForm && <form onSubmit={handleCreate} className="mb-5 grid gap-4 border border-[#d9e0dc] bg-white p-5 md:grid-cols-3"><label className="text-sm font-semibold">Name<input value={name} onChange={(event) => setName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Phone<input value={phone} onChange={(event) => setPhone(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Credit limit (₹)<input type="number" min="0" step="0.01" value={creditLimit} onChange={(event) => setCreditLimit(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><div className="md:col-span-3"><button type="submit" disabled={busy} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Create customer</button></div></form>}
        <div className="mb-4"><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name or phone" className="h-10 w-full max-w-sm border border-[#bcc7c1] bg-white px-3" /></div>
        <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Credit limit</th><th className="px-4 py-3">Balance</th><th className="px-4 py-3">Available credit</th><th className="px-4 py-3">Status</th></tr></thead><tbody>{customers.map((customer) => <tr key={customer.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3"><button type="button" onClick={() => { setSelectedCustomerId(customer.id); setTab("collections"); }} className="text-left"><span className="font-bold text-[#17362b]">{customer.name}</span><span className="block text-xs text-[#617068]">{customer.phone}</span></button></td><td className="px-4 py-3">₹{(customer.credit_limit_paise / 100).toFixed(2)}</td><td className="px-4 py-3 font-bold">₹{(customer.balance_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(customer.available_credit_paise / 100).toFixed(2)}</td><td className="px-4 py-3"><button type="button" disabled={busy} onClick={() => toggleCustomer(customer)} className="font-bold text-[#1f7252]">{customer.is_active ? "Active" : "Inactive"}</button></td></tr>)}</tbody></table></div>
      </>}

      {tab === "collections" && <div className="grid gap-5 xl:grid-cols-[360px_1fr]"><aside className="border border-[#d9e0dc] bg-white p-5"><h2 className="mb-4 font-bold">Record collection</h2><form onSubmit={handleCollection}><label className="block text-sm font-semibold">Customer<select value={selectedCustomerId} onChange={(event) => setSelectedCustomerId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select customer</option>{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}</select></label><label className="mt-4 block text-sm font-semibold">Amount (₹)<input type="number" min="0.01" step="0.01" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="mt-4 block text-sm font-semibold">Received on<input type="date" value={paymentDate} onChange={(event) => setPaymentDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="mt-4 block text-sm font-semibold">Mode<select value={paymentMode} onChange={(event) => setPaymentMode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option><option value="bank">Bank</option><option value="cheque">Cheque</option></select></label><label className="mt-4 block text-sm font-semibold">Reference<input value={paymentReference} onChange={(event) => setPaymentReference(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="mt-4 block text-sm font-semibold">Note<input value={paymentNote} onChange={(event) => setPaymentNote(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><button type="submit" disabled={busy || !selectedCustomerId} className="mt-5 h-10 w-full bg-[#1f7252] text-sm font-bold text-white">Record collection</button></form></aside><div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Date</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Amount</th><th className="px-4 py-3">Balance</th><th className="px-4 py-3">Note</th></tr></thead><tbody>{ledger.map((entry) => <tr key={entry.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3">{entry.entry_date}</td><td className="px-4 py-3">{entry.entry_type}</td><td className="px-4 py-3 font-bold">₹{(entry.amount_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(entry.balance_after / 100).toFixed(2)}</td><td className="px-4 py-3">{entry.note ?? "-"}</td></tr>)}</tbody></table>{selectedCustomerId && !ledger.length && <p className="px-4 py-8 text-center text-sm text-[#617068]">No ledger entries</p>}</div></div>}

      {tab === "ageing" && <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Outstanding</th><th className="px-4 py-3">Current</th><th className="px-4 py-3">31-60</th><th className="px-4 py-3">61-90</th><th className="px-4 py-3">Over 90</th></tr></thead><tbody>{ageing.map((row) => <tr key={row.customer_id} className="border-t border-[#e7ece9]"><td className="px-4 py-3"><div className="font-bold">{row.customer_name}</div><div className="text-xs text-[#617068]">{row.phone}</div></td><td className="px-4 py-3 font-bold">₹{(row.outstanding_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(row.current_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(row.days_31_60_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(row.days_61_90_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(row.over_90_paise / 100).toFixed(2)}</td></tr>)}</tbody></table></div>}
    </section>
  );
}
