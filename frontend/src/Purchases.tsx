import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createSupplier,
  listProducts,
  listPurchaseInvoices,
  listPurchaseReturns,
  listSuppliers,
  postPurchaseInvoice,
  postPurchaseReturn,
  recordSupplierPayment,
  supplierDues,
  updateSupplier,
  type PurchaseInvoiceOut,
  type PurchaseReturnOut,
  type ProductOut,
  type SupplierAgeingOut,
  type SupplierOut,
} from "./api";

type Tab = "suppliers" | "invoice" | "history" | "returns" | "dues";
type LineDraft = { product_id: string; batch_no: string; expiry_date: string; mrp: string; qty: string; free_qty: string; cost: string; gst: string };

const emptyLine = (): LineDraft => ({ product_id: "", batch_no: "", expiry_date: "", mrp: "", qty: "", free_qty: "0", cost: "", gst: "5" });

export default function Purchases({ token }: { token: string }) {
  const [tab, setTab] = useState<Tab>("suppliers");
  const [suppliers, setSuppliers] = useState<SupplierOut[]>([]);
  const [products, setProducts] = useState<ProductOut[]>([]);
  const [invoices, setInvoices] = useState<PurchaseInvoiceOut[]>([]);
  const [returns, setReturns] = useState<PurchaseReturnOut[]>([]);
  const [dues, setDues] = useState<SupplierAgeingOut[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showSupplierForm, setShowSupplierForm] = useState(false);

  const [supplierName, setSupplierName] = useState("");
  const [supplierPhone, setSupplierPhone] = useState("");
  const [supplierGstin, setSupplierGstin] = useState("");
  const [supplierAddress, setSupplierAddress] = useState("");

  const [supplierId, setSupplierId] = useState("");
  const [supplierInvoiceNo, setSupplierInvoiceNo] = useState("");
  const [invoiceDate, setInvoiceDate] = useState(new Date().toISOString().slice(0, 10));
  const [lines, setLines] = useState<LineDraft[]>([emptyLine()]);

  const [returnInvoiceId, setReturnInvoiceId] = useState("");
  const [returnDate, setReturnDate] = useState(new Date().toISOString().slice(0, 10));
  const [returnReason, setReturnReason] = useState("");
  const [returnLineId, setReturnLineId] = useState("");
  const [returnQty, setReturnQty] = useState("");

  const [paymentSupplierId, setPaymentSupplierId] = useState("");
  const [paymentAmount, setPaymentAmount] = useState("");
  const [paymentDate, setPaymentDate] = useState(new Date().toISOString().slice(0, 10));
  const [paymentMode, setPaymentMode] = useState("cash");
  const [paymentReference, setPaymentReference] = useState("");
  const [paymentNote, setPaymentNote] = useState("");

  const loadSuppliers = () => listSuppliers(token).then(setSuppliers);

  useEffect(() => {
    Promise.all([listSuppliers(token), listProducts(token), listPurchaseInvoices(token), listPurchaseReturns(token), supplierDues(token)])
      .then(([supplierRows, productRows, invoiceRows, returnRows, dueRows]) => {
        setSuppliers(supplierRows);
        setProducts(productRows);
        setInvoices(invoiceRows);
        setReturns(returnRows);
        setDues(dueRows);
      })
      .catch(handleError);
  }, [token]);

  useEffect(() => {
    setError("");
    if (tab === "suppliers") loadSuppliers().catch(handleError);
    if (tab === "history") listPurchaseInvoices(token).then(setInvoices).catch(handleError);
    if (tab === "returns") listPurchaseReturns(token).then(setReturns).catch(handleError);
    if (tab === "dues") supplierDues(token).then(setDues).catch(handleError);
  }, [tab, token]);

  function handleError(caught: unknown) {
    setError(caught instanceof ApiError ? caught.detail : "Unable to load purchase data");
  }

  const handleCreateSupplier = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createSupplier(token, { name: supplierName.trim(), phone: supplierPhone.trim() || null, gstin: supplierGstin.trim() || null, address: supplierAddress.trim() || null });
      setSupplierName(""); setSupplierPhone(""); setSupplierGstin(""); setSupplierAddress(""); setShowSupplierForm(false);
      await loadSuppliers();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handlePayment = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await recordSupplierPayment(token, paymentSupplierId, { amount_paise: Math.round(Number(paymentAmount) * 100), paid_on: paymentDate, mode: paymentMode, reference: paymentReference.trim() || null, note: paymentNote.trim() || null });
      setPaymentAmount(""); setPaymentReference(""); setPaymentNote("");
      await Promise.all([loadSuppliers(), supplierDues(token).then(setDues)]);
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handlePostInvoice = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await postPurchaseInvoice(token, {
        supplier_id: supplierId,
        supplier_invoice_no: supplierInvoiceNo.trim(),
        invoice_date: invoiceDate,
        lines: lines.map((line) => ({
          product_id: line.product_id,
          batch_no: line.batch_no.trim(),
          expiry_date: line.expiry_date,
          mrp_paise: Math.round(Number(line.mrp) * 100),
          quantity_base: Number(line.qty),
          free_qty_base: Number(line.free_qty || 0),
          purchase_rate_paise: Math.round(Number(line.cost) * 100),
          gst_rate_basis_points: Math.round(Number(line.gst) * 100),
        })),
      });
      setSupplierInvoiceNo(""); setLines([emptyLine()]);
      await Promise.all([listPurchaseInvoices(token).then(setInvoices), loadSuppliers(), supplierDues(token).then(setDues)]);
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handlePostReturn = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await postPurchaseReturn(token, { invoice_id: returnInvoiceId, return_date: returnDate, reason: returnReason.trim(), lines: [{ invoice_line_id: returnLineId, quantity_base: Number(returnQty) }] });
      setReturnReason(""); setReturnQty(""); setReturnLineId("");
      await Promise.all([listPurchaseReturns(token).then(setReturns), loadSuppliers(), supplierDues(token).then(setDues)]);
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const updateLine = (index: number, field: keyof LineDraft, value: string) => {
    setLines((current) => current.map((line, lineIndex) => lineIndex === index ? { ...line, [field]: value } : line));
  };

  const toggleSupplierActive = async (supplier: SupplierOut) => {
    setBusy(true);
    try {
      await updateSupplier(token, supplier.id, { is_active: !supplier.is_active });
      await loadSuppliers();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  return (
    <section>
      <div className="mb-6 flex items-end justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Purchases</p><h1 className="mt-1 text-2xl font-semibold">Suppliers and inward stock</h1></div>{tab === "suppliers" && <button type="button" onClick={() => setShowSupplierForm((value) => !value)} className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white">{showSupplierForm ? "Close form" : "Add supplier"}</button>}</div>

      <div className="mb-5 flex border-b border-[#d9e0dc] overflow-x-auto">{([["suppliers", "Suppliers"], ["invoice", "Post purchase"], ["history", "Invoices"], ["returns", "Returns"], ["dues", "Dues"]] as const).map(([key, label]) => <button key={key} type="button" onClick={() => setTab(key)} className={`h-11 whitespace-nowrap border-b-2 px-4 text-sm font-bold ${tab === key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}>{label}</button>)}</div>

      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}

      {tab === "suppliers" && (
        <>
          {showSupplierForm && <form onSubmit={handleCreateSupplier} className="mb-5 grid gap-4 border border-[#d9e0dc] bg-white p-5 md:grid-cols-2"><label className="text-sm font-semibold">Supplier name<input value={supplierName} onChange={(event) => setSupplierName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Phone<input value={supplierPhone} onChange={(event) => setSupplierPhone(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">GSTIN<input value={supplierGstin} onChange={(event) => setSupplierGstin(event.target.value)} maxLength={15} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Address<input value={supplierAddress} onChange={(event) => setSupplierAddress(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><div><button type="submit" disabled={busy} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Create supplier</button></div></form>}

          <form onSubmit={handlePayment} className="mb-5 border border-[#d9e0dc] bg-white p-5"><h2 className="mb-4 font-bold">Record supplier payment</h2><div className="grid gap-4 md:grid-cols-3"><label className="text-sm font-semibold">Supplier<select value={paymentSupplierId} onChange={(event) => setPaymentSupplierId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select supplier</option>{suppliers.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label><label className="text-sm font-semibold">Amount (₹)<input type="number" min="0.01" step="0.01" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Payment date<input type="date" value={paymentDate} onChange={(event) => setPaymentDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Mode<select value={paymentMode} onChange={(event) => setPaymentMode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="cash">Cash</option><option value="upi">UPI</option><option value="bank">Bank</option><option value="cheque">Cheque</option><option value="other">Other</option></select></label><label className="text-sm font-semibold">Reference<input value={paymentReference} onChange={(event) => setPaymentReference(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Note<input value={paymentNote} onChange={(event) => setPaymentNote(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label></div><button type="submit" disabled={busy || !paymentSupplierId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Record payment</button></form>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Supplier</th><th className="px-4 py-3">GSTIN</th><th className="px-4 py-3">Balance</th><th className="px-4 py-3">Status</th></tr></thead><tbody>{suppliers.map((supplier) => <tr key={supplier.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3"><div className="font-bold">{supplier.name}</div><div className="text-xs text-[#617068]">{supplier.phone ?? "-"}</div></td><td className="px-4 py-3">{supplier.gstin ?? "-"}</td><td className="px-4 py-3">₹{(supplier.balance_paise / 100).toFixed(2)}</td><td className="px-4 py-3"><button type="button" disabled={busy} onClick={() => toggleSupplierActive(supplier)} className="font-bold text-[#1f7252]">{supplier.is_active ? "Active" : "Inactive"}</button></td></tr>)}</tbody></table></div>
        </>
      )}

      {tab === "invoice" && (
        <form onSubmit={handlePostInvoice} className="border border-[#d9e0dc] bg-white p-5"><div className="mb-5 grid gap-4 md:grid-cols-3"><label className="text-sm font-semibold">Supplier<select value={supplierId} onChange={(event) => setSupplierId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select supplier</option>{suppliers.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label><label className="text-sm font-semibold">Supplier invoice<input value={supplierInvoiceNo} onChange={(event) => setSupplierInvoiceNo(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Invoice date<input type="date" value={invoiceDate} onChange={(event) => setInvoiceDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label></div>
          <div className="space-y-3">{lines.map((line, index) => <div key={index} className="grid gap-2 border border-[#e3e8e5] p-3 md:grid-cols-8"><label className="text-xs font-bold md:col-span-2">Product<select value={line.product_id} onChange={(event) => updateLine(index, "product_id", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] bg-white px-2"><option value="">Select product</option>{products.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label><label className="text-xs font-bold">Batch<input value={line.batch_no} onChange={(event) => updateLine(index, "batch_no", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Expiry<input type="date" value={line.expiry_date} onChange={(event) => updateLine(index, "expiry_date", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Qty<input type="number" min="1" value={line.qty} onChange={(event) => updateLine(index, "qty", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Free<input type="number" min="0" value={line.free_qty} onChange={(event) => updateLine(index, "free_qty", event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Cost ₹<input type="number" min="0" step="0.01" value={line.cost} onChange={(event) => updateLine(index, "cost", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">MRP ₹<input type="number" min="0.01" step="0.01" value={line.mrp} onChange={(event) => updateLine(index, "mrp", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">GST %<input type="number" min="0" step="0.01" value={line.gst} onChange={(event) => updateLine(index, "gst", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label></div>)}</div>
          <div className="mt-4 flex gap-2"><button type="button" onClick={() => setLines((current) => [...current, emptyLine()])} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Add line</button>{lines.length > 1 && <button type="button" onClick={() => setLines((current) => current.slice(0, -1))} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Remove line</button>}<button type="submit" disabled={busy || !supplierId} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Post purchase</button></div>
        </form>
      )}

      {tab === "history" && <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Invoice</th><th className="px-4 py-3">Supplier</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Lines</th><th className="px-4 py-3">Total</th></tr></thead><tbody>{invoices.map((invoice) => <tr key={invoice.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3 font-bold">{invoice.invoice_no}<div className="text-xs text-[#617068]">{invoice.supplier_invoice_no}</div></td><td className="px-4 py-3">{invoice.supplier_name}</td><td className="px-4 py-3">{invoice.invoice_date}</td><td className="px-4 py-3">{invoice.lines.length}</td><td className="px-4 py-3 font-bold">₹{(invoice.total_paise / 100).toFixed(2)}</td></tr>)}</tbody></table></div>}

      {tab === "returns" && (
        <><form onSubmit={handlePostReturn} className="mb-5 border border-[#d9e0dc] bg-white p-5"><div className="grid gap-4 md:grid-cols-4"><label className="text-sm font-semibold">Purchase invoice<select value={returnInvoiceId} onChange={(event) => setReturnInvoiceId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select invoice</option>{invoices.map((invoice) => <option key={invoice.id} value={invoice.id}>{invoice.invoice_no} - {invoice.supplier_name}</option>)}</select></label><label className="text-sm font-semibold">Invoice line<select value={returnLineId} onChange={(event) => setReturnLineId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select line</option>{invoices.find((invoice) => invoice.id === returnInvoiceId)?.lines.map((line) => <option key={line.id} value={line.id}>{line.product_name} - {line.batch_no}</option>)}</select></label><label className="text-sm font-semibold">Quantity<input type="number" min="1" value={returnQty} onChange={(event) => setReturnQty(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Return date<input type="date" value={returnDate} onChange={(event) => setReturnDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold md:col-span-3">Reason<input value={returnReason} onChange={(event) => setReturnReason(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label></div><button type="submit" disabled={busy || !returnInvoiceId || !returnLineId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Post return</button></form>
        <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Debit note</th><th className="px-4 py-3">Supplier</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Reason</th><th className="px-4 py-3">Total</th></tr></thead><tbody>{returns.map((item) => <tr key={item.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3 font-bold">{item.debit_note_no}</td><td className="px-4 py-3">{item.supplier_name}</td><td className="px-4 py-3">{item.return_date}</td><td className="px-4 py-3">{item.reason}</td><td className="px-4 py-3 font-bold">₹{(item.total_paise / 100).toFixed(2)}</td></tr>)}</tbody></table></div></>
      )}

      {tab === "dues" && <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Supplier</th><th className="px-4 py-3">Outstanding</th><th className="px-4 py-3">Current</th><th className="px-4 py-3">31-60</th><th className="px-4 py-3">61-90</th><th className="px-4 py-3">Over 90</th></tr></thead><tbody>{dues.map((due) => <tr key={due.supplier_id} className="border-t border-[#e7ece9]"><td className="px-4 py-3 font-bold">{due.supplier_name}</td><td className="px-4 py-3 font-bold">₹{(due.outstanding_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(due.current_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(due.days_31_60_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(due.days_61_90_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(due.over_90_paise / 100).toFixed(2)}</td></tr>)}</tbody></table></div>}
    </section>
  );
}
