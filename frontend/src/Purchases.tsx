import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createSupplier,
  listProducts,
  listPurchaseInvoices,
  listPurchaseReturns,
  listSupplierPayments,
  listSuppliers,
  postPurchaseInvoice,
  postPurchaseReturn,
  recordSupplierPayment,
  supplierDues,
  updateSupplier,
  type ProductOut,
  type PurchaseInvoiceOut,
  type PurchaseReturnOut,
  type SupplierAgeingOut,
  type SupplierOut,
  type SupplierPaymentOut,
} from "./api";
import {
  DateRangeFilter,
  EmptyRow,
  FilterBar,
  SearchInput,
  SelectFilter,
  inDateRange,
  matchesQuery,
} from "./ListFilters";
import type { ModuleNav, NavigateFn } from "./navigation";

type Tab = "suppliers" | "invoice" | "history" | "returns" | "dues";
type LineDraft = {
  product_id: string;
  batch_no: string;
  expiry_date: string;
  mrp: string;
  qty: string;
  free_qty: string;
  cost: string;
  gst: string;
};

const emptyLine = (): LineDraft => ({
  product_id: "",
  batch_no: "",
  expiry_date: "",
  mrp: "",
  qty: "",
  free_qty: "0",
  cost: "",
  gst: "5",
});

const money = (paise: number) => `₹${(paise / 100).toFixed(2)}`;

export default function Purchases({
  token,
  nav,
  onNavigate,
}: {
  token: string;
  nav?: ModuleNav | null;
  onNavigate?: NavigateFn;
}) {
  const [tab, setTab] = useState<Tab>("suppliers");
  const [suppliers, setSuppliers] = useState<SupplierOut[]>([]);
  const [products, setProducts] = useState<ProductOut[]>([]);
  const [invoices, setInvoices] = useState<PurchaseInvoiceOut[]>([]);
  const [returns, setReturns] = useState<PurchaseReturnOut[]>([]);
  const [dues, setDues] = useState<SupplierAgeingOut[]>([]);
  const [supplierPayments, setSupplierPayments] = useState<SupplierPaymentOut[]>([]);
  const [selectedSupplierId, setSelectedSupplierId] = useState("");
  const [selectedInvoiceId, setSelectedInvoiceId] = useState("");
  const [selectedReturnId, setSelectedReturnId] = useState("");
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

  const [supplierSearch, setSupplierSearch] = useState("");
  const [supplierStatus, setSupplierStatus] = useState("all");
  const [invoiceSearch, setInvoiceSearch] = useState("");
  const [invoiceSupplier, setInvoiceSupplier] = useState("all");
  const [invoiceFrom, setInvoiceFrom] = useState("");
  const [invoiceTo, setInvoiceTo] = useState("");
  const [returnSearch, setReturnSearch] = useState("");
  const [returnSupplier, setReturnSupplier] = useState("all");
  const [dueSearch, setDueSearch] = useState("");

  const loadSuppliers = () => listSuppliers(token, "", true).then(setSuppliers);

  useEffect(() => {
    Promise.all([
      listSuppliers(token, "", true),
      listProducts(token),
      listPurchaseInvoices(token),
      listPurchaseReturns(token),
      supplierDues(token),
    ])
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
    if (!selectedSupplierId) {
      setSupplierPayments([]);
      return;
    }
    listSupplierPayments(token, selectedSupplierId).then(setSupplierPayments).catch(handleError);
  }, [selectedSupplierId, token]);

  useEffect(() => {
    if (!nav) return;
    const target = nav.target;
    if (target.tab === "suppliers" || target.tab === "invoice" || target.tab === "history" || target.tab === "returns" || target.tab === "dues") {
      setTab(target.tab);
    }
    if (target.supplierId) {
      setSelectedSupplierId(target.supplierId);
      if (!target.tab) setTab("suppliers");
    }
    if (target.invoiceId) {
      setSelectedInvoiceId(target.invoiceId);
      setTab("history");
    }
    if (target.tab === "history" && target.search) setInvoiceSearch(target.search);
    if (target.tab === "returns" && target.search) setReturnSearch(target.search);
    if (target.tab === "dues" && target.search) setDueSearch(target.search);
    if (target.tab === "suppliers" && target.search) setSupplierSearch(target.search);
  }, [nav]);

  function handleError(caught: unknown) {
    setError(caught instanceof ApiError ? caught.detail : "Unable to load purchase data");
  }

  const handleCreateSupplier = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createSupplier(token, {
        name: supplierName.trim(),
        phone: supplierPhone.trim() || null,
        gstin: supplierGstin.trim() || null,
        address: supplierAddress.trim() || null,
      });
      setSupplierName("");
      setSupplierPhone("");
      setSupplierGstin("");
      setSupplierAddress("");
      setShowSupplierForm(false);
      await loadSuppliers();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const handlePayment = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await recordSupplierPayment(token, paymentSupplierId, {
        amount_paise: Math.round(Number(paymentAmount) * 100),
        paid_on: paymentDate,
        mode: paymentMode,
        reference: paymentReference.trim() || null,
        note: paymentNote.trim() || null,
      });
      setPaymentAmount("");
      setPaymentReference("");
      setPaymentNote("");
      await Promise.all([
        loadSuppliers(),
        supplierDues(token).then(setDues),
        selectedSupplierId === paymentSupplierId
          ? listSupplierPayments(token, paymentSupplierId).then(setSupplierPayments)
          : Promise.resolve(),
      ]);
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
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
      setSupplierInvoiceNo("");
      setLines([emptyLine()]);
      await Promise.all([
        listPurchaseInvoices(token).then(setInvoices),
        loadSuppliers(),
        supplierDues(token).then(setDues),
      ]);
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const handlePostReturn = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await postPurchaseReturn(token, {
        invoice_id: returnInvoiceId,
        return_date: returnDate,
        reason: returnReason.trim(),
        lines: [{ invoice_line_id: returnLineId, quantity_base: Number(returnQty) }],
      });
      setReturnReason("");
      setReturnQty("");
      setReturnLineId("");
      await Promise.all([
        listPurchaseReturns(token).then(setReturns),
        loadSuppliers(),
        supplierDues(token).then(setDues),
      ]);
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const updateLine = (index: number, field: keyof LineDraft, value: string) => {
    setLines((current) =>
      current.map((line, lineIndex) => (lineIndex === index ? { ...line, [field]: value } : line)),
    );
  };

  const toggleSupplierActive = async (supplier: SupplierOut) => {
    setBusy(true);
    setError("");
    try {
      await updateSupplier(token, supplier.id, { is_active: !supplier.is_active });
      await loadSuppliers();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const openSupplier = (id: string) => {
    setSelectedSupplierId(id);
    setSelectedReturnId("");
    setTab("suppliers");
  };

  const openInvoice = (id: string) => {
    setSelectedInvoiceId(id);
    setSelectedReturnId("");
    setTab("history");
  };

  const startSupplierPayment = (id: string) => {
    setPaymentSupplierId(id);
    setTab("suppliers");
    window.setTimeout(() => {
      document.getElementById("supplier-payment-form")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 0);
  };

  const selectedSupplier = suppliers.find((supplier) => supplier.id === selectedSupplierId) ?? null;
  const selectedInvoice = invoices.find((invoice) => invoice.id === selectedInvoiceId) ?? null;
  const selectedReturn = returns.find((item) => item.id === selectedReturnId) ?? null;
  const supplierInvoices = invoices.filter((invoice) => invoice.supplier_id === selectedSupplierId);
  const supplierReturns = returns.filter((item) => item.supplier_id === selectedSupplierId);
  const supplierDue = dues.find((item) => item.supplier_id === selectedSupplierId) ?? null;

  const filteredSuppliers = suppliers.filter((supplier) => {
    if (supplierStatus === "active" && !supplier.is_active) return false;
    if (supplierStatus === "inactive" && supplier.is_active) return false;
    return matchesQuery(supplierSearch, [supplier.name, supplier.phone, supplier.gstin, supplier.address]);
  });

  const filteredInvoices = invoices.filter((invoice) => {
    if (invoiceSupplier !== "all" && invoice.supplier_id !== invoiceSupplier) return false;
    if (!inDateRange(invoice.invoice_date, invoiceFrom, invoiceTo)) return false;
    return matchesQuery(invoiceSearch, [
      invoice.invoice_no,
      invoice.supplier_invoice_no,
      invoice.supplier_name,
      invoice.invoice_date,
    ]);
  });

  const filteredReturns = returns.filter((item) => {
    if (returnSupplier !== "all" && item.supplier_id !== returnSupplier) return false;
    const invoiceNo = invoices.find((invoice) => invoice.id === item.invoice_id)?.invoice_no ?? "";
    return matchesQuery(returnSearch, [
      item.debit_note_no,
      item.supplier_name,
      item.reason,
      item.return_date,
      invoiceNo,
    ]);
  });

  const filteredDues = dues.filter((due) =>
    matchesQuery(dueSearch, [due.supplier_name, due.outstanding_paise]),
  );

  const activeSuppliers = suppliers.filter((supplier) => supplier.is_active);

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Purchases</p>
          <h1 className="mt-1 text-2xl font-semibold">Suppliers and inward stock</h1>
        </div>
        {tab === "suppliers" && (
          <button
            type="button"
            onClick={() => setShowSupplierForm((value) => !value)}
            className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white"
          >
            {showSupplierForm ? "Close form" : "Add supplier"}
          </button>
        )}
      </div>

      <div className="mb-5 flex overflow-x-auto border-b border-[#d9e0dc]">
        {([
          ["suppliers", "Suppliers"],
          ["invoice", "Post purchase"],
          ["history", "Invoices"],
          ["returns", "Returns"],
          ["dues", "Dues"],
        ] as const).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`h-11 whitespace-nowrap border-b-2 px-4 text-sm font-bold ${tab === key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && (
        <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">
          {error}
        </p>
      )}

      {tab === "suppliers" && (
        <>
          {showSupplierForm && (
            <form onSubmit={handleCreateSupplier} className="mb-5 grid gap-4 border border-[#d9e0dc] bg-white p-5 md:grid-cols-2">
              <label className="text-sm font-semibold">Supplier name
                <input value={supplierName} onChange={(event) => setSupplierName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Phone
                <input value={supplierPhone} onChange={(event) => setSupplierPhone(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">GSTIN
                <input value={supplierGstin} onChange={(event) => setSupplierGstin(event.target.value)} maxLength={15} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Address
                <input value={supplierAddress} onChange={(event) => setSupplierAddress(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <div>
                <button type="submit" disabled={busy} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Create supplier</button>
              </div>
            </form>
          )}

          {selectedSupplier && (
            <div className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#e7ece9] pb-4">
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Supplier details</p>
                  <h2 className="mt-1 text-xl font-bold">{selectedSupplier.name}</h2>
                  <div className="mt-2 grid gap-x-8 gap-y-1 text-sm sm:grid-cols-2">
                    <p><span className="text-[#617068]">Phone:</span> {selectedSupplier.phone ?? "-"}</p>
                    <p><span className="text-[#617068]">GSTIN:</span> {selectedSupplier.gstin ?? "-"}</p>
                    <p><span className="text-[#617068]">Address:</span> {selectedSupplier.address ?? "-"}</p>
                    <p>
                      <span className="text-[#617068]">Status:</span>{" "}
                      <span className={selectedSupplier.is_active ? "font-semibold text-[#1f7252]" : "font-semibold text-[#a33a32]"}>
                        {selectedSupplier.is_active ? "Active" : "Disabled"}
                      </span>
                    </p>
                  </div>
                </div>
                <div className="text-right">
                  <p className="text-xs text-[#617068]">Balance payable</p>
                  <p className="text-2xl font-bold">{money(selectedSupplier.balance_paise)}</p>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={() => startSupplierPayment(selectedSupplier.id)} className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white">Record payment</button>
                <button type="button" onClick={() => { setSupplierId(selectedSupplier.id); setTab("invoice"); }} disabled={!selectedSupplier.is_active} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold disabled:opacity-50">Post purchase</button>
                <button type="button" onClick={() => { setInvoiceSupplier(selectedSupplier.id); setInvoiceSearch(""); setInvoiceFrom(""); setInvoiceTo(""); setTab("history"); }} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Filter invoices</button>
                <button type="button" onClick={() => { setDueSearch(selectedSupplier.name); setTab("dues"); }} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">View dues</button>
                <button type="button" onClick={() => { setSelectedSupplierId(""); setSelectedReturnId(""); }} className="ml-auto h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Close details</button>
              </div>

              {supplierDue && (
                <div className="mt-4 grid gap-3 border-t border-[#e7ece9] pt-4 sm:grid-cols-5">
                  <div><p className="text-xs text-[#617068]">Outstanding</p><p className="font-bold">{money(supplierDue.outstanding_paise)}</p></div>
                  <div><p className="text-xs text-[#617068]">Current</p><p>{money(supplierDue.current_paise)}</p></div>
                  <div><p className="text-xs text-[#617068]">31-60</p><p>{money(supplierDue.days_31_60_paise)}</p></div>
                  <div><p className="text-xs text-[#617068]">61-90</p><p>{money(supplierDue.days_61_90_paise)}</p></div>
                  <div><p className="text-xs text-[#617068]">Over 90</p><p>{money(supplierDue.over_90_paise)}</p></div>
                </div>
              )}

              <div className="mt-5 grid gap-5 lg:grid-cols-2">
                <div>
                  <h3 className="mb-2 text-sm font-bold">Purchase invoices ({supplierInvoices.length})</h3>
                  <div className="overflow-x-auto border border-[#e3e8e5]">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]">
                        <tr><th className="px-3 py-2">Invoice</th><th className="px-3 py-2">Date</th><th className="px-3 py-2">Total</th><th className="px-3 py-2"></th></tr>
                      </thead>
                      <tbody>
                        {supplierInvoices.length === 0 ? (
                          <EmptyRow colSpan={4} text="No purchase invoices for this supplier." />
                        ) : supplierInvoices.map((invoice) => (
                          <tr key={invoice.id} className="border-t border-[#edf0ee]">
                            <td className="px-3 py-2"><div className="font-bold">{invoice.invoice_no}</div><div className="text-xs text-[#617068]">{invoice.supplier_invoice_no}</div></td>
                            <td className="px-3 py-2">{invoice.invoice_date}</td>
                            <td className="px-3 py-2 font-bold">{money(invoice.total_paise)}</td>
                            <td className="px-3 py-2"><button type="button" onClick={() => openInvoice(invoice.id)} className="text-xs font-bold text-[#1f7252] underline-offset-2 hover:underline">Open</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                <div>
                  <h3 className="mb-2 text-sm font-bold">Payments made ({supplierPayments.length})</h3>
                  <div className="overflow-x-auto border border-[#e3e8e5]">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]">
                        <tr><th className="px-3 py-2">Date</th><th className="px-3 py-2">Mode</th><th className="px-3 py-2">Reference</th><th className="px-3 py-2">Amount</th></tr>
                      </thead>
                      <tbody>
                        {supplierPayments.length === 0 ? (
                          <EmptyRow colSpan={4} text="No payments recorded." />
                        ) : supplierPayments.map((payment) => (
                          <tr key={payment.id} className="border-t border-[#edf0ee]">
                            <td className="px-3 py-2">{payment.paid_on}</td>
                            <td className="px-3 py-2">{payment.mode}</td>
                            <td className="px-3 py-2">{payment.reference ?? payment.note ?? "-"}</td>
                            <td className="px-3 py-2 font-bold">{money(payment.amount_paise)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <h3 className="mb-2 mt-4 text-sm font-bold">Purchase returns ({supplierReturns.length})</h3>
                  <div className="overflow-x-auto border border-[#e3e8e5]">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]">
                        <tr><th className="px-3 py-2">Debit note</th><th className="px-3 py-2">Date</th><th className="px-3 py-2">Reason</th><th className="px-3 py-2">Total</th></tr>
                      </thead>
                      <tbody>
                        {supplierReturns.length === 0 ? (
                          <EmptyRow colSpan={4} text="No purchase returns." />
                        ) : supplierReturns.map((item) => (
                          <tr key={item.id} className="border-t border-[#edf0ee]">
                            <td className="px-3 py-2 font-bold">{item.debit_note_no}</td>
                            <td className="px-3 py-2">{item.return_date}</td>
                            <td className="px-3 py-2">{item.reason}</td>
                            <td className="px-3 py-2 font-bold">{money(item.total_paise)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>
          )}

          <form id="supplier-payment-form" onSubmit={handlePayment} className="mb-5 border border-[#d9e0dc] bg-white p-5">
            <h2 className="mb-4 font-bold">Record supplier payment</h2>
            <div className="grid gap-4 md:grid-cols-3">
              <label className="text-sm font-semibold">Supplier
                <select value={paymentSupplierId} onChange={(event) => setPaymentSupplierId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                  <option value="">Select supplier</option>
                  {suppliers.map((supplier) => (
                    <option key={supplier.id} value={supplier.id}>
                      {supplier.name}{supplier.is_active ? "" : " (disabled)"}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">Amount (₹)
                <input type="number" min="0.01" step="0.01" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Payment date
                <input type="date" value={paymentDate} onChange={(event) => setPaymentDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Mode
                <select value={paymentMode} onChange={(event) => setPaymentMode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                  <option value="cash">Cash</option>
                  <option value="upi">UPI</option>
                  <option value="bank">Bank</option>
                  <option value="cheque">Cheque</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <label className="text-sm font-semibold">Reference
                <input value={paymentReference} onChange={(event) => setPaymentReference(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Note
                <input value={paymentNote} onChange={(event) => setPaymentNote(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
            </div>
            <button type="submit" disabled={busy || !paymentSupplierId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Record payment</button>
          </form>

          <FilterBar
            shown={filteredSuppliers.length}
            total={suppliers.length}
            hasFilters={Boolean(supplierSearch || supplierStatus !== "all")}
            onReset={() => { setSupplierSearch(""); setSupplierStatus("all"); }}
          >
            <SearchInput value={supplierSearch} onChange={setSupplierSearch} placeholder="Search name, phone, GSTIN or address" />
            <SelectFilter
              label="Status"
              value={supplierStatus}
              onChange={setSupplierStatus}
              options={[["all", "All"], ["active", "Active"], ["inactive", "Disabled"]]}
            />
          </FilterBar>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Supplier</th>
                  <th className="px-4 py-3">GSTIN</th>
                  <th className="px-4 py-3">Balance</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredSuppliers.length === 0 ? (
                  <EmptyRow colSpan={5} text="No suppliers match these filters." />
                ) : filteredSuppliers.map((supplier) => (
                  <tr key={supplier.id} className="border-t border-[#e7ece9]">
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => openSupplier(supplier.id)} className="text-left">
                        <span className="font-bold text-[#17362b] underline-offset-2 hover:underline">{supplier.name}</span>
                        <span className="block text-xs text-[#617068]">{supplier.phone ?? "-"}</span>
                      </button>
                    </td>
                    <td className="px-4 py-3">{supplier.gstin ?? "-"}</td>
                    <td className="px-4 py-3 font-bold">{money(supplier.balance_paise)}</td>
                    <td className="px-4 py-3">
                      <span className={supplier.is_active ? "font-semibold text-[#1f7252]" : "font-semibold text-[#a33a32]"}>
                        {supplier.is_active ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-2">
                        <button type="button" onClick={() => openSupplier(supplier.id)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">Details</button>
                        <button type="button" disabled={busy} onClick={() => toggleSupplierActive(supplier)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold disabled:opacity-50">
                          {supplier.is_active ? "Disable" : "Enable"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "invoice" && (
        <form onSubmit={handlePostInvoice} className="border border-[#d9e0dc] bg-white p-5">
          <div className="mb-5 grid gap-4 md:grid-cols-3">
            <label className="text-sm font-semibold">Supplier
              <select value={supplierId} onChange={(event) => setSupplierId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                <option value="">Select supplier</option>
                {activeSuppliers.map((supplier) => (
                  <option key={supplier.id} value={supplier.id}>{supplier.name}</option>
                ))}
              </select>
            </label>
            <label className="text-sm font-semibold">Supplier invoice
              <input value={supplierInvoiceNo} onChange={(event) => setSupplierInvoiceNo(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="text-sm font-semibold">Invoice date
              <input type="date" value={invoiceDate} onChange={(event) => setInvoiceDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
          </div>
          <div className="space-y-3">
            {lines.map((line, index) => (
              <div key={index} className="grid gap-2 border border-[#e3e8e5] p-3 md:grid-cols-8">
                <label className="text-xs font-bold md:col-span-2">Product
                  <select value={line.product_id} onChange={(event) => updateLine(index, "product_id", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] bg-white px-2">
                    <option value="">Select product</option>
                    {products.map((product) => (
                      <option key={product.id} value={product.id}>{product.name}</option>
                    ))}
                  </select>
                </label>
                <label className="text-xs font-bold">Batch
                  <input value={line.batch_no} onChange={(event) => updateLine(index, "batch_no", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" />
                </label>
                <label className="text-xs font-bold">Expiry
                  <input type="date" value={line.expiry_date} onChange={(event) => updateLine(index, "expiry_date", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" />
                </label>
                <label className="text-xs font-bold">Qty
                  <input type="number" min="1" value={line.qty} onChange={(event) => updateLine(index, "qty", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" />
                </label>
                <label className="text-xs font-bold">Free
                  <input type="number" min="0" value={line.free_qty} onChange={(event) => updateLine(index, "free_qty", event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" />
                </label>
                <label className="text-xs font-bold">Cost ₹
                  <input type="number" min="0" step="0.01" value={line.cost} onChange={(event) => updateLine(index, "cost", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" />
                </label>
                <label className="text-xs font-bold">MRP ₹
                  <input type="number" min="0.01" step="0.01" value={line.mrp} onChange={(event) => updateLine(index, "mrp", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" />
                </label>
                <label className="text-xs font-bold">GST %
                  <input type="number" min="0" step="0.01" value={line.gst} onChange={(event) => updateLine(index, "gst", event.target.value)} required className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" />
                </label>
              </div>
            ))}
          </div>
          <div className="mt-4 flex gap-2">
            <button type="button" onClick={() => setLines((current) => [...current, emptyLine()])} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Add line</button>
            {lines.length > 1 && (
              <button type="button" onClick={() => setLines((current) => current.slice(0, -1))} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Remove line</button>
            )}
            <button type="submit" disabled={busy || !supplierId} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Post purchase</button>
          </div>
        </form>
      )}

      {tab === "history" && (
        <>
          {selectedInvoice && (
            <div className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#e7ece9] pb-4">
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Purchase invoice details</p>
                  <h2 className="mt-1 text-xl font-bold">{selectedInvoice.invoice_no}</h2>
                  <p className="mt-1 text-sm text-[#617068]">
                    Supplier invoice {selectedInvoice.supplier_invoice_no} ·{" "}
                    <button type="button" onClick={() => openSupplier(selectedInvoice.supplier_id)} className="font-bold text-[#1f7252] underline-offset-2 hover:underline">
                      {selectedInvoice.supplier_name}
                    </button>{" "}
                    · {selectedInvoice.invoice_date}
                  </p>
                </div>
                <div className="flex flex-wrap gap-4">
                  <div><p className="text-xs text-[#617068]">Subtotal</p><p className="font-bold">{money(selectedInvoice.subtotal_paise)}</p></div>
                  <div><p className="text-xs text-[#617068]">Tax</p><p className="font-bold">{money(selectedInvoice.tax_paise)}</p></div>
                  <div><p className="text-xs text-[#617068]">Total</p><p className="text-xl font-bold">{money(selectedInvoice.total_paise)}</p></div>
                </div>
              </div>
              <div className="mt-4 overflow-x-auto border border-[#e3e8e5]">
                <table className="w-full text-left text-sm">
                  <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]">
                    <tr>
                      <th className="px-3 py-2">Product</th>
                      <th className="px-3 py-2">Batch</th>
                      <th className="px-3 py-2">Expiry</th>
                      <th className="px-3 py-2">Qty</th>
                      <th className="px-3 py-2">Free</th>
                      <th className="px-3 py-2">Rate</th>
                      <th className="px-3 py-2">GST</th>
                      <th className="px-3 py-2">Taxable</th>
                      <th className="px-3 py-2">Tax</th>
                      <th className="px-3 py-2">Total</th>
                      <th className="px-3 py-2">Eff. cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedInvoice.lines.map((line) => (
                      <tr key={line.id} className="border-t border-[#edf0ee]">
                        <td className="px-3 py-2 font-bold">{line.product_name}</td>
                        <td className="px-3 py-2">{line.batch_no}</td>
                        <td className="px-3 py-2">{line.expiry_date}</td>
                        <td className="px-3 py-2">{line.quantity_base}</td>
                        <td className="px-3 py-2">{line.free_qty_base}</td>
                        <td className="px-3 py-2">{money(line.purchase_rate_paise)}</td>
                        <td className="px-3 py-2">{(line.gst_rate_basis_points / 100).toFixed(2)}%</td>
                        <td className="px-3 py-2">{money(line.line_total_paise)}</td>
                        <td className="px-3 py-2">{money(line.tax_amount_paise)}</td>
                        <td className="px-3 py-2 font-bold">{money(line.total_paise)}</td>
                        <td className="px-3 py-2">{money(line.effective_cost_paise)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={() => openSupplier(selectedInvoice.supplier_id)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">View supplier</button>
                <button type="button" onClick={() => { setReturnInvoiceId(selectedInvoice.id); setReturnLineId(""); setTab("returns"); }} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Post purchase return</button>
                <button type="button" onClick={() => setSelectedInvoiceId("")} className="ml-auto h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Close details</button>
              </div>
            </div>
          )}

          <FilterBar
            shown={filteredInvoices.length}
            total={invoices.length}
            hasFilters={Boolean(invoiceSearch || invoiceSupplier !== "all" || invoiceFrom || invoiceTo)}
            onReset={() => { setInvoiceSearch(""); setInvoiceSupplier("all"); setInvoiceFrom(""); setInvoiceTo(""); }}
          >
            <SearchInput value={invoiceSearch} onChange={setInvoiceSearch} placeholder="Search invoice, supplier invoice or supplier" />
            <SelectFilter
              label="Supplier"
              value={invoiceSupplier}
              onChange={setInvoiceSupplier}
              options={[["all", "All"], ...suppliers.map((supplier) => [supplier.id, supplier.name] as [string, string])]}
            />
            <DateRangeFilter from={invoiceFrom} to={invoiceTo} onFrom={setInvoiceFrom} onTo={setInvoiceTo} />
          </FilterBar>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Supplier</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Lines</th>
                  <th className="px-4 py-3">Subtotal</th>
                  <th className="px-4 py-3">Tax</th>
                  <th className="px-4 py-3">Total</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody>
                {filteredInvoices.length === 0 ? (
                  <EmptyRow colSpan={8} text="No purchase invoices match these filters." />
                ) : filteredInvoices.map((invoice) => (
                  <tr key={invoice.id} className={`border-t border-[#e7ece9] ${invoice.id === selectedInvoiceId ? "bg-[#f2f8f4]" : ""}`}>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => setSelectedInvoiceId(invoice.id)} className="text-left">
                        <span className="font-bold text-[#17362b] underline-offset-2 hover:underline">{invoice.invoice_no}</span>
                        <span className="block text-xs text-[#617068]">{invoice.supplier_invoice_no}</span>
                      </button>
                    </td>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => openSupplier(invoice.supplier_id)} className="text-left font-semibold text-[#1f7252] underline-offset-2 hover:underline">
                        {invoice.supplier_name}
                      </button>
                    </td>
                    <td className="px-4 py-3">{invoice.invoice_date}</td>
                    <td className="px-4 py-3">{invoice.lines.length}</td>
                    <td className="px-4 py-3">{money(invoice.subtotal_paise)}</td>
                    <td className="px-4 py-3">{money(invoice.tax_paise)}</td>
                    <td className="px-4 py-3 font-bold">{money(invoice.total_paise)}</td>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => setSelectedInvoiceId(invoice.id)} className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">View</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "returns" && (
        <>
          <form onSubmit={handlePostReturn} className="mb-5 border border-[#d9e0dc] bg-white p-5">
            <div className="grid gap-4 md:grid-cols-4">
              <label className="text-sm font-semibold">Purchase invoice
                <select value={returnInvoiceId} onChange={(event) => { setReturnInvoiceId(event.target.value); setReturnLineId(""); }} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                  <option value="">Select invoice</option>
                  {invoices.map((invoice) => (
                    <option key={invoice.id} value={invoice.id}>{invoice.invoice_no} - {invoice.supplier_name}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">Invoice line
                <select value={returnLineId} onChange={(event) => setReturnLineId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                  <option value="">Select line</option>
                  {invoices.find((invoice) => invoice.id === returnInvoiceId)?.lines.map((line) => (
                    <option key={line.id} value={line.id}>{line.product_name} - {line.batch_no}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">Quantity
                <input type="number" min="1" value={returnQty} onChange={(event) => setReturnQty(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Return date
                <input type="date" value={returnDate} onChange={(event) => setReturnDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold md:col-span-3">Reason
                <input value={returnReason} onChange={(event) => setReturnReason(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
            </div>
            <button type="submit" disabled={busy || !returnInvoiceId || !returnLineId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Post return</button>
          </form>

          {selectedReturn && (
            <div className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Debit note details</p>
                  <h2 className="mt-1 text-xl font-bold">{selectedReturn.debit_note_no}</h2>
                  <p className="text-sm text-[#617068]">
                    {selectedReturn.supplier_name} · {selectedReturn.return_date} · {selectedReturn.reason}
                  </p>
                </div>
                <button type="button" onClick={() => setSelectedReturnId("")} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Close details</button>
              </div>
              <div className="mt-4 overflow-x-auto border border-[#e3e8e5]">
                <table className="w-full text-left text-sm">
                  <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]">
                    <tr><th className="px-3 py-2">Product</th><th className="px-3 py-2">Qty</th><th className="px-3 py-2">Taxable</th><th className="px-3 py-2">Tax</th><th className="px-3 py-2">Total</th></tr>
                  </thead>
                  <tbody>
                    {selectedReturn.lines.map((line) => (
                      <tr key={line.id} className="border-t border-[#edf0ee]">
                        <td className="px-3 py-2 font-bold">{line.product_name}</td>
                        <td className="px-3 py-2">{line.quantity_base}</td>
                        <td className="px-3 py-2">{money(line.line_total_paise)}</td>
                        <td className="px-3 py-2">{money(line.tax_amount_paise)}</td>
                        <td className="px-3 py-2 font-bold">{money(line.total_paise)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <FilterBar
            shown={filteredReturns.length}
            total={returns.length}
            hasFilters={Boolean(returnSearch || returnSupplier !== "all")}
            onReset={() => { setReturnSearch(""); setReturnSupplier("all"); }}
          >
            <SearchInput value={returnSearch} onChange={setReturnSearch} placeholder="Search debit note, supplier, invoice or reason" />
            <SelectFilter
              label="Supplier"
              value={returnSupplier}
              onChange={setReturnSupplier}
              options={[["all", "All"], ...suppliers.map((supplier) => [supplier.id, supplier.name] as [string, string])]}
            />
          </FilterBar>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Debit note</th>
                  <th className="px-4 py-3">Supplier</th>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Reason</th>
                  <th className="px-4 py-3">Total</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody>
                {filteredReturns.length === 0 ? (
                  <EmptyRow colSpan={7} text="No purchase returns match these filters." />
                ) : filteredReturns.map((item) => (
                  <tr key={item.id} className={`border-t border-[#e7ece9] ${item.id === selectedReturnId ? "bg-[#f2f8f4]" : ""}`}>
                    <td className="px-4 py-3 font-bold">{item.debit_note_no}</td>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => openSupplier(item.supplier_id)} className="font-semibold text-[#1f7252] underline-offset-2 hover:underline">
                        {item.supplier_name}
                      </button>
                    </td>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => openInvoice(item.invoice_id)} className="text-left font-semibold text-[#17362b] underline-offset-2 hover:underline">
                        {invoices.find((invoice) => invoice.id === item.invoice_id)?.invoice_no ?? "-"}
                      </button>
                    </td>
                    <td className="px-4 py-3">{item.return_date}</td>
                    <td className="px-4 py-3">{item.reason}</td>
                    <td className="px-4 py-3 font-bold">{money(item.total_paise)}</td>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => setSelectedReturnId(item.id)} className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">View</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "dues" && (
        <>
          <FilterBar
            shown={filteredDues.length}
            total={dues.length}
            hasFilters={Boolean(dueSearch)}
            onReset={() => setDueSearch("")}
          >
            <SearchInput value={dueSearch} onChange={setDueSearch} placeholder="Search supplier" />
          </FilterBar>
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Supplier</th>
                  <th className="px-4 py-3">Outstanding</th>
                  <th className="px-4 py-3">Current</th>
                  <th className="px-4 py-3">31-60</th>
                  <th className="px-4 py-3">61-90</th>
                  <th className="px-4 py-3">Over 90</th>
                </tr>
              </thead>
              <tbody>
                {filteredDues.length === 0 ? (
                  <EmptyRow colSpan={6} text="No supplier dues match this search." />
                ) : filteredDues.map((due) => (
                  <tr key={due.supplier_id} className="border-t border-[#e7ece9] hover:bg-[#f7f9f7]">
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => openSupplier(due.supplier_id)} className="font-bold text-[#17362b] underline-offset-2 hover:underline">
                        {due.supplier_name}
                      </button>
                    </td>
                    <td className="px-4 py-3 font-bold">{money(due.outstanding_paise)}</td>
                    <td className="px-4 py-3">{money(due.current_paise)}</td>
                    <td className="px-4 py-3">{money(due.days_31_60_paise)}</td>
                    <td className="px-4 py-3">{money(due.days_61_90_paise)}</td>
                    <td className="px-4 py-3">{money(due.over_90_paise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {onNavigate && tab === "suppliers" && selectedSupplier && (
        <div className="mt-4">
          <button
            type="button"
            onClick={() => onNavigate("inventory")}
            className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold"
          >
            Open stock counts and recall
          </button>
        </div>
      )}
    </section>
  );
}
