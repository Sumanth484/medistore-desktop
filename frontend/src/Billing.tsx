import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createHeldBill,
  createSaleInvoice,
  discardHeldBill,
  finaliseHeldBill,
  getInvoicePrintJobs,
  getSaleInvoice,
  getSettings,
  listBatchesForProduct,
  listCustomers,
  listHeldBills,
  listH1Register,
  listProducts,
  listSaleInvoices,
  listSaleReturns,
  postSaleReturn,
  printInvoice,
  type BatchOut,
  type CustomerOut,
  type H1RegisterRowOut,
  type PrintJobOut,
  type ProductOut,
  type SaleInvoiceOut,
  type SaleLineInput,
  type SaleReturnOut,
  type SettingsResponse,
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

type Tab = "counter" | "held" | "invoices" | "h1" | "returns";
type CartLine = SaleLineInput & { product_name: string; batch_no: string; expiry_date: string; mrp_paise: number };

const requestKey = () => crypto.randomUUID();

export default function Billing({
  token,
  nav,
  onNavigate,
}: {
  token: string;
  nav?: ModuleNav | null;
  onNavigate?: NavigateFn;
}) {
  const [tab, setTab] = useState<Tab>("counter");
  const [products, setProducts] = useState<ProductOut[]>([]);
  const [customers, setCustomers] = useState<CustomerOut[]>([]);
  const [heldBills, setHeldBills] = useState<SaleInvoiceOut[]>([]);
  const [invoices, setInvoices] = useState<SaleInvoiceOut[]>([]);
  const [h1Rows, setH1Rows] = useState<H1RegisterRowOut[]>([]);
  const [saleReturns, setSaleReturns] = useState<SaleReturnOut[]>([]);
  const [error, setError] = useState("");
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [printing, setPrinting] = useState(false);
  const [printNotice, setPrintNotice] = useState<{ kind: "success" | "error" | "info"; text: string; invoice: SaleInvoiceOut } | null>(null);
  const printInFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [customerState, setCustomerState] = useState("");
  const [prescriberName, setPrescriberName] = useState("");
  const [prescriberRegNo, setPrescriberRegNo] = useState("");
  const [prescriptionRef, setPrescriptionRef] = useState("");
  const [cashAmount, setCashAmount] = useState("");
  const [upiAmount, setUpiAmount] = useState("");
  const [cardAmount, setCardAmount] = useState("");
  const [creditAmount, setCreditAmount] = useState("");
  const [paymentReference, setPaymentReference] = useState("");
  const [supervisorUsername, setSupervisorUsername] = useState("");
  const [supervisorPassword, setSupervisorPassword] = useState("");
  const [selectedProduct, setSelectedProduct] = useState<ProductOut | null>(null);
  const [selectedBatch, setSelectedBatch] = useState<BatchOut | null>(null);
  const [sellQty, setSellQty] = useState("1");
  const [batchOverrideReason, setBatchOverrideReason] = useState("");
  const [salePrice, setSalePrice] = useState("");
  const [availableBatches, setAvailableBatches] = useState<BatchOut[]>([]);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [editProductId, setEditProductId] = useState("");
  const [editBatches, setEditBatches] = useState<BatchOut[]>([]);
  const [editBatchId, setEditBatchId] = useState("");
  const [editQty, setEditQty] = useState("");
  const [editPrice, setEditPrice] = useState("");
  const [editDiscount, setEditDiscount] = useState("");
  const [editReason, setEditReason] = useState("");

  const [returnInvoiceId, setReturnInvoiceId] = useState("");
  const [returnLineId, setReturnLineId] = useState("");
  const [returnQty, setReturnQty] = useState("");
  const [returnRestock, setReturnRestock] = useState(true);
  const [returnReason, setReturnReason] = useState("");
  const [refundMode, setRefundMode] = useState("cash");
  const [refundReference, setRefundReference] = useState("");

  const [detailInvoice, setDetailInvoice] = useState<SaleInvoiceOut | null>(null);
  const [detailJobs, setDetailJobs] = useState<PrintJobOut[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [heldSearch, setHeldSearch] = useState("");
  const [heldFrom, setHeldFrom] = useState("");
  const [heldTo, setHeldTo] = useState("");
  const [heldDetailId, setHeldDetailId] = useState("");
  const [invoiceSearch, setInvoiceSearch] = useState("");
  const [invoiceStatus, setInvoiceStatus] = useState("finalised");
  const [invoicePayment, setInvoicePayment] = useState("all");
  const [invoiceFrom, setInvoiceFrom] = useState("");
  const [invoiceTo, setInvoiceTo] = useState("");
  const [h1Search, setH1Search] = useState("");
  const [h1From, setH1From] = useState("");
  const [h1To, setH1To] = useState("");
  const [returnSearch, setReturnSearch] = useState("");
  const [returnMode, setReturnMode] = useState("all");
  const [returnFrom, setReturnFrom] = useState("");
  const [returnTo, setReturnTo] = useState("");
  const [selectedReturnId, setSelectedReturnId] = useState("");

  useEffect(() => {
    Promise.all([listProducts(token), listCustomers(token), listHeldBills(token), listSaleInvoices(token), listH1Register(token), listSaleReturns(token), getSettings(token)])
      .then(([productRows, customerRows, heldRows, invoiceRows, h1RowsResult, returnRows, settingsResult]) => {
        setProducts(productRows); setCustomers(customerRows); setHeldBills(heldRows); setInvoices(invoiceRows); setH1Rows(h1RowsResult); setSaleReturns(returnRows); setSettings(settingsResult);
      })
      .catch(handleError);
  }, [token]);

  useEffect(() => {
    setError("");
    if (tab === "held") listHeldBills(token).then(setHeldBills).catch(handleError);
    if (tab === "invoices") listSaleInvoices(token).then(setInvoices).catch(handleError);
    if (tab === "h1") listH1Register(token).then(setH1Rows).catch(handleError);
    if (tab === "returns") listSaleReturns(token).then(setSaleReturns).catch(handleError);
  }, [tab, token]);

  function handleError(caught: unknown) {
    setError(caught instanceof ApiError ? caught.detail : "Unable to load billing data");
  }

  const autoPrintEnabled = (settings?.printers as Record<string, unknown> | undefined)?.auto_print !== false;

  const printSavedInvoice = async (invoice: SaleInvoiceOut) => {
    if (printInFlight.current) return;
    printInFlight.current = true;
    setPrinting(true);
    try {
      const job = await printInvoice(token, invoice.id, { request_key: requestKey() });
      if (job.status === "failed") {
        setPrintNotice({ kind: "error", text: `Bill ${invoice.invoice_no ?? ""} saved. Printing failed: ${job.error_message ?? "Print job failed."}`, invoice });
      } else {
        setPrintNotice({ kind: "success", text: `Bill ${invoice.invoice_no ?? ""} saved. Receipt sent to the Windows print queue (job ${job.windows_job_id ?? "-"}). Check the printer for paper output.`, invoice });
      }
    } catch (caught) {
      setPrintNotice({ kind: "error", text: `Bill ${invoice.invoice_no ?? ""} saved. Printing failed: ${caught instanceof ApiError ? caught.detail : "Unable to reach the printer."}`, invoice });
    } finally {
      printInFlight.current = false;
      setPrinting(false);
    }
  };

  const afterSave = async (invoice: SaleInvoiceOut) => {
    if (autoPrintEnabled) {
      await printSavedInvoice(invoice);
    } else {
      setPrintNotice({ kind: "info", text: `Bill ${invoice.invoice_no ?? ""} saved. Automatic printing is off.`, invoice });
    }
  };

  const chooseProduct = async (product: ProductOut) => {
    setSelectedProduct(product);
    setSelectedBatch(null);
    setError("");
    try {
      const batches = await listBatchesForProduct(token, product.id);
      const sorted = [...batches].filter((batch) => !batch.is_quarantined).sort((a, b) => a.expiry_date.localeCompare(b.expiry_date));
      setAvailableBatches(sorted);
      const fefo = sorted[0] ?? null;
      setSelectedBatch(fefo);
      setSalePrice(fefo ? (fefo.mrp_paise / 100).toFixed(2) : "");
    } catch (caught) { handleError(caught); }
  };

  const addToCart = () => {
    if (!selectedProduct || !selectedBatch) {
      setError("Select a product and available batch");
      return;
    }
    const quantity = Number(sellQty);
    if (!Number.isInteger(quantity) || quantity < 1) {
      setError("Quantity must be a positive whole number");
      return;
    }
    const override = selectedBatch.id !== availableBatches[0]?.id;
    if (override && !batchOverrideReason.trim()) {
      setError("A reason is required when choosing a batch other than FEFO");
      return;
    }
    setCart((current) => [...current, {
      product_id: selectedProduct.id,
      product_name: selectedProduct.name,
      batch_id: selectedBatch.id,
      batch_no: selectedBatch.batch_no,
      expiry_date: selectedBatch.expiry_date,
      mrp_paise: selectedBatch.mrp_paise,
      quantity_base: quantity,
      unit_price_paise: Math.round(Number(salePrice || selectedBatch.mrp_paise / 100) * 100),
      discount_paise: 0,
      batch_override_reason: override ? batchOverrideReason.trim() : null,
    }]);
    setSelectedProduct(null); setSelectedBatch(null); setAvailableBatches([]); setSellQty("1"); setBatchOverrideReason(""); setSalePrice(""); setSearch("");
  };

  const lineTotal = (line: CartLine) => Math.max(0, line.unit_price_paise * line.quantity_base - line.discount_paise);
  const cartTotal = cart.reduce((sum, line) => sum + lineTotal(line), 0);

  const loadBatches = async (productId: string) => {
    const batches = await listBatchesForProduct(token, productId);
    return [...batches].filter((batch) => !batch.is_quarantined).sort((a, b) => a.expiry_date.localeCompare(b.expiry_date));
  };

  const startEdit = async (index: number) => {
    const line = cart[index];
    setEditingIndex(index);
    setEditProductId(line.product_id);
    setEditBatchId(line.batch_id ?? "");
    setEditQty(String(line.quantity_base));
    setEditPrice((line.unit_price_paise / 100).toFixed(2));
    setEditDiscount((line.discount_paise / 100).toFixed(2));
    setEditReason(line.batch_override_reason ?? "");
    setError("");
    try { setEditBatches(await loadBatches(line.product_id)); } catch (caught) { handleError(caught); }
  };

  const changeEditProduct = async (productId: string) => {
    setEditProductId(productId);
    try {
      const sorted = await loadBatches(productId);
      setEditBatches(sorted);
      const fefo = sorted[0] ?? null;
      setEditBatchId(fefo?.id ?? "");
      setEditPrice(fefo ? (fefo.mrp_paise / 100).toFixed(2) : "");
      setEditReason("");
    } catch (caught) { handleError(caught); }
  };

  const saveEdit = () => {
    if (editingIndex === null) return;
    const product = products.find((item) => item.id === editProductId);
    const batch = editBatches.find((item) => item.id === editBatchId);
    if (!product || !batch) { setError("Select a product and available batch"); return; }
    const quantity = Number(editQty);
    if (!Number.isInteger(quantity) || quantity < 1) { setError("Quantity must be a positive whole number"); return; }
    const pricePaise = Math.round(Number(editPrice || 0) * 100);
    if (!Number.isFinite(pricePaise) || pricePaise < 0) { setError("Sale price must be zero or more"); return; }
    if (pricePaise > batch.mrp_paise) { setError("Sale price cannot be more than the batch MRP"); return; }
    const discountPaise = Math.round(Number(editDiscount || 0) * 100);
    if (!Number.isFinite(discountPaise) || discountPaise < 0) { setError("Discount must be zero or more"); return; }
    if (discountPaise > pricePaise * quantity) { setError("Discount cannot be more than the line amount"); return; }
    const override = batch.id !== editBatches[0]?.id;
    if (override && !editReason.trim()) { setError("A reason is required when choosing a batch other than FEFO"); return; }
    setCart((current) => current.map((line, i) => i === editingIndex ? {
      product_id: product.id,
      product_name: product.name,
      batch_id: batch.id,
      batch_no: batch.batch_no,
      expiry_date: batch.expiry_date,
      mrp_paise: batch.mrp_paise,
      quantity_base: quantity,
      unit_price_paise: pricePaise,
      discount_paise: discountPaise,
      batch_override_reason: override ? editReason.trim() : null,
    } : line));
    setEditingIndex(null);
    setError("");
  };

  const draftPayload = () => ({
    sale_date: new Date().toISOString().slice(0, 10),
    customer_id: customerId || null,
    customer_name: customerName.trim() || null,
    customer_phone: customerPhone.trim() || null,
    customer_state: customerState.trim() || null,
    prescriber_name: prescriberName.trim() || null,
    prescriber_reg_no: prescriberRegNo.trim() || null,
    prescription_ref: prescriptionRef.trim() || null,
    lines: cart,
  });

  const paymentRows = () => {
    const payments: { mode: string; amount_paise: number; reference: string | null }[] = [];
    if (Number(cashAmount) > 0) payments.push({ mode: "cash", amount_paise: Math.round(Number(cashAmount) * 100), reference: paymentReference.trim() || null });
    if (Number(upiAmount) > 0) payments.push({ mode: "upi", amount_paise: Math.round(Number(upiAmount) * 100), reference: paymentReference.trim() || null });
    if (Number(cardAmount) > 0) payments.push({ mode: "card", amount_paise: Math.round(Number(cardAmount) * 100), reference: paymentReference.trim() || null });
    return payments;
  };

  const resetSale = () => {
    setCart([]); setCustomerId(""); setCustomerName(""); setCustomerPhone(""); setCustomerState(""); setPrescriberName(""); setPrescriberRegNo(""); setPrescriptionRef(""); setCashAmount(""); setUpiAmount(""); setCardAmount(""); setCreditAmount(""); setPaymentReference(""); setSupervisorUsername(""); setSupervisorPassword(""); setEditingIndex(null);
  };

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    if (!cart.length) { setError("Add at least one item"); return; }
    const payments = paymentRows();
    const paid = payments.reduce((sum, payment) => sum + payment.amount_paise, 0);
    const credit = Math.round(Number(creditAmount || 0) * 100);
    if (paid + credit !== cartTotal) { setError(`Payment total ₹${((paid + credit) / 100).toFixed(2)} does not equal bill total ₹${(cartTotal / 100).toFixed(2)}`); return; }
    if (credit > 0 && !customerId) { setError("Choose a customer for a credit sale."); return; }
    setBusy(true); setError("");
    try {
      const invoice = await createSaleInvoice(token, { ...draftPayload(), request_key: requestKey(), payments, supervisor_username: supervisorUsername.trim() || null, supervisor_password: supervisorPassword || null });
      resetSale();
      setInvoices(await listSaleInvoices(token));
      setTab("invoices");
      await afterSave(invoice);
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleHold = async () => {
    if (!cart.length) { setError("Add at least one item"); return; }
    setBusy(true); setError("");
    try {
      await createHeldBill(token, { ...draftPayload(), request_key: requestKey() });
      resetSale(); setHeldBills(await listHeldBills(token)); setTab("held");
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleResumeHeld = (bill: SaleInvoiceOut) => {
    setCustomerId(bill.customer_id ?? "");
    setCustomerName(bill.customer_name ?? "");
    setCustomerPhone(bill.customer_phone ?? "");
    setCustomerState(bill.customer_state ?? "");
    setPrescriberName(bill.prescriber_name ?? "");
    setPrescriberRegNo(bill.prescriber_reg_no ?? "");
    setPrescriptionRef(bill.prescription_ref ?? "");
    setCart(bill.lines.map((line) => ({
      product_id: line.product_id,
      product_name: line.product_name,
      batch_id: line.batch_id,
      batch_no: line.batch_no,
      expiry_date: line.expiry_date,
      mrp_paise: line.mrp_paise,
      quantity_base: line.quantity_base,
      unit_price_paise: line.unit_price_paise,
      discount_paise: line.discount_paise,
      batch_override_reason: line.batch_override_reason,
    })));
    setTab("counter");
  };

  const handleFinaliseHeld = async (bill: SaleInvoiceOut) => {
    const cashText = window.prompt(`Enter paid cash amount for ₹${(bill.total_paise / 100).toFixed(2)}. Use 0 for another payment mode.`, (bill.total_paise / 100).toFixed(2));
    if (cashText == null) return;
    const cashPaise = Math.round(Number(cashText) * 100);
    if (cashPaise < 0) { setError("Payment amount cannot be negative"); return; }
    if (cashPaise !== bill.total_paise) { setError("Held bill finalisation must receive the full amount; enter the full bill total as cash"); return; }
    setBusy(true);
    setError("");
    try {
      const invoice = await finaliseHeldBill(token, bill.id, { payments: [{ mode: "cash", amount_paise: cashPaise, reference: null }], supervisor_username: null, supervisor_password: null });
      setHeldBills(await listHeldBills(token));
      setInvoices(await listSaleInvoices(token));
      setTab("invoices");
      await afterSave(invoice);
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleDiscardHeld = async (bill: SaleInvoiceOut) => {
    setBusy(true); setError("");
    try { await discardHeldBill(token, bill.id); setHeldBills(await listHeldBills(token)); } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handlePostReturn = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      await postSaleReturn(token, { request_key: requestKey(), invoice_id: returnInvoiceId, return_date: new Date().toISOString().slice(0, 10), reason: returnReason.trim(), refund_mode: refundMode, refund_reference: refundReference.trim() || null, lines: [{ invoice_line_id: returnLineId, quantity_base: Number(returnQty), restock: returnRestock }] });
      setReturnQty(""); setReturnReason(""); setRefundReference(""); setSaleReturns(await listSaleReturns(token));
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const openInvoiceDetail = async (invoiceId: string) => {
    setDetailLoading(true);
    setError("");
    try {
      const [invoice, jobs] = await Promise.all([
        getSaleInvoice(token, invoiceId),
        getInvoicePrintJobs(token, invoiceId),
      ]);
      setDetailInvoice(invoice);
      setDetailJobs(jobs);
    } catch (caught) {
      handleError(caught);
    } finally {
      setDetailLoading(false);
    }
  };

  useEffect(() => {
    if (!nav) return;
    const target = nav.target;
    if (target.tab === "counter" || target.tab === "held" || target.tab === "invoices" || target.tab === "h1" || target.tab === "returns") {
      setTab(target.tab);
    }
    if (target.search) {
      if (target.tab === "h1") setH1Search(target.search);
      else if (target.tab === "returns") setReturnSearch(target.search);
      else setInvoiceSearch(target.search);
    }
    if (target.invoiceId) {
      setTab("invoices");
      void openInvoiceDetail(target.invoiceId);
    }
  }, [nav]);

  const filteredProducts = products.filter((product) => product.name.toLowerCase().includes(search.toLowerCase())).slice(0, 12);

  const filteredHeld = heldBills.filter((bill) =>
    inDateRange(bill.sale_date, heldFrom, heldTo) &&
    matchesQuery(heldSearch, [
      bill.customer_name,
      bill.customer_phone,
      bill.prescriber_name,
      bill.sale_date,
      bill.total_paise / 100,
      ...bill.lines.map((line) => line.product_name),
    ]),
  );

  const filteredInvoices = invoices.filter((invoice) => {
    if (invoiceStatus !== "all" && invoice.status !== invoiceStatus) return false;
    if (!inDateRange(invoice.sale_date, invoiceFrom, invoiceTo)) return false;
    if (invoicePayment === "credit" && invoice.paid_paise >= invoice.total_paise) return false;
    if (invoicePayment === "paid" && invoice.paid_paise < invoice.total_paise) return false;
    if (invoicePayment !== "all" && invoicePayment !== "credit" && invoicePayment !== "paid") {
      if (!invoice.payments.some((payment) => payment.mode === invoicePayment)) return false;
    }
    return matchesQuery(invoiceSearch, [
      invoice.invoice_no,
      invoice.customer_name,
      invoice.customer_phone,
      invoice.prescriber_name,
      invoice.sale_date,
      invoice.status,
    ]);
  });

  const filteredH1 = h1Rows.filter((row) =>
    inDateRange(row.sale_date, h1From, h1To) &&
    matchesQuery(h1Search, [
      row.invoice_no,
      row.sale_date,
      row.product_name,
      row.batch_no,
      row.patient_name,
      row.prescriber_name,
      row.prescriber_reg_no,
    ]),
  );

  const filteredReturns = saleReturns.filter((item) => {
    if (returnMode !== "all" && item.refund_mode !== returnMode) return false;
    if (!inDateRange(item.return_date, returnFrom, returnTo)) return false;
    return matchesQuery(returnSearch, [
      item.credit_note_no,
      item.invoice_no,
      item.return_date,
      item.reason,
      item.refund_mode,
      item.refund_reference,
      item.total_paise / 100,
    ]);
  });
  const selectedReturn = saleReturns.find((item) => item.id === selectedReturnId) ?? null;

  return (
    <section>
      <div className="mb-6"><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Billing</p><h1 className="mt-1 text-2xl font-semibold">Counter sales and returns</h1></div>
      <div className="mb-5 flex border-b border-[#d9e0dc] overflow-x-auto">{([["counter", "New bill"], ["held", "Held bills"], ["invoices", "Invoices"], ["h1", "H1 register"], ["returns", "Returns"]] as const).map(([key, label]) => <button key={key} type="button" onClick={() => setTab(key)} className={`h-11 whitespace-nowrap border-b-2 px-4 text-sm font-bold ${tab === key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}>{label}</button>)}</div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      {printNotice && (
        <div role={printNotice.kind === "error" ? "alert" : "status"} className={`mb-4 border-l-4 px-3 py-2 text-sm font-semibold ${printNotice.kind === "error" ? "border-[#a33a32] bg-[#fff5f3] text-[#7d3029]" : printNotice.kind === "success" ? "border-[#1f7252] bg-[#eef7f1] text-[#17362b]" : "border-[#b8860b] bg-[#fff9e6] text-[#6b4e00]"}`}>
          <p>{printNotice.text}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {printNotice.kind !== "success" && (
              <button type="button" disabled={printing} onClick={() => { void printSavedInvoice(printNotice.invoice); }} className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold text-[#17362b] disabled:cursor-not-allowed disabled:opacity-50">
                {printing ? "Printing..." : printNotice.kind === "error" ? "Retry printing" : "Print bill"}
              </button>
            )}
            <button type="button" onClick={() => setPrintNotice(null)} className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">Dismiss</button>
          </div>
        </div>
      )}

      {tab === "counter" && (
        <form onSubmit={handleSave} className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="space-y-5">
            <div className="border border-[#d9e0dc] bg-white p-4"><label className="text-sm font-semibold">Search or scan product<input value={search} onChange={(event) => setSearch(event.target.value)} autoFocus className="mt-2 h-11 w-full border border-[#bcc7c1] px-3 text-base" /></label>{search && <div className="mt-2 max-h-52 overflow-y-auto border border-[#e3e8e5]">{filteredProducts.map((product) => <button type="button" key={product.id} onClick={() => chooseProduct(product)} className="block w-full border-b border-[#edf0ee] px-3 py-2 text-left text-sm hover:bg-[#eef2ef]"><span className="font-bold">{product.name}</span>{product.schedule && <span className="ml-2 text-xs text-[#a33a32]">Schedule {product.schedule}</span>}</button>)}</div>}</div>

            {selectedProduct && <div className="border border-[#d9e0dc] bg-white p-4"><div className="mb-3 flex items-center justify-between"><div><p className="text-xs text-[#617068]">Selected product</p><p className="font-bold">{selectedProduct.name}</p></div>{selectedProduct.schedule && <span className="border border-[#d6aaa4] bg-[#fff5f3] px-2 py-1 text-xs font-bold text-[#a33a32]">Schedule {selectedProduct.schedule}</span>}</div><div className="grid gap-3 md:grid-cols-4"><label className="text-sm font-semibold md:col-span-2">Batch<select value={selectedBatch?.id ?? ""} onChange={(event) => setSelectedBatch(availableBatches.find((batch) => batch.id === event.target.value) ?? null)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select batch</option>{availableBatches.map((batch) => <option key={batch.id} value={batch.id}>{batch.batch_no} - exp {batch.expiry_date} - {batch.qty_on_hand} units</option>)}</select></label><label className="text-sm font-semibold">Quantity<input type="number" min="1" value={sellQty} onChange={(event) => setSellQty(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Sale price ₹<input type="number" min="0" step="0.01" value={salePrice} onChange={(event) => setSalePrice(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>{selectedBatch?.id !== availableBatches[0]?.id && <label className="text-sm font-semibold md:col-span-4">Batch override reason<input value={batchOverrideReason} onChange={(event) => setBatchOverrideReason(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>}</div><button type="button" onClick={addToCart} className="mt-4 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Add to bill</button></div>}

            <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Item</th><th className="px-4 py-3">Batch</th><th className="px-4 py-3">Qty</th><th className="px-4 py-3">Rate</th><th className="px-4 py-3">Discount</th><th className="px-4 py-3">Amount</th><th className="px-4 py-3"></th></tr></thead><tbody>{cart.map((line, index) => editingIndex === index ? <tr key={`${line.product_id}-${index}`} className="border-t border-[#e7ece9] bg-[#f6f9f7]"><td colSpan={7} className="px-4 py-3"><div className="grid gap-3 md:grid-cols-3"><label className="text-xs font-bold">Product<select value={editProductId} onChange={(event) => changeEditProduct(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] bg-white px-2 text-sm">{products.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label><label className="text-xs font-bold">Batch<select value={editBatchId} onChange={(event) => setEditBatchId(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] bg-white px-2 text-sm"><option value="">Select batch</option>{editBatches.map((batch) => <option key={batch.id} value={batch.id}>{batch.batch_no} - exp {batch.expiry_date} - {batch.qty_on_hand} units</option>)}</select></label><label className="text-xs font-bold">Quantity<input type="number" min="1" value={editQty} onChange={(event) => setEditQty(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2 text-sm" /></label><label className="text-xs font-bold">Amount (unit price) ₹<input type="number" min="0" step="0.01" value={editPrice} onChange={(event) => setEditPrice(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2 text-sm" /></label><label className="text-xs font-bold">Discount ₹<input type="number" min="0" step="0.01" value={editDiscount} onChange={(event) => setEditDiscount(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2 text-sm" /></label>{editBatchId !== editBatches[0]?.id && <label className="text-xs font-bold">Batch override reason<input value={editReason} onChange={(event) => setEditReason(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2 text-sm" /></label>}</div><div className="mt-3 flex gap-2"><button type="button" onClick={saveEdit} className="h-9 bg-[#1f7252] px-4 text-sm font-bold text-white">Save line</button><button type="button" onClick={() => setEditingIndex(null)} className="h-9 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Cancel</button></div></td></tr> : <tr key={`${line.product_id}-${index}`} className="border-t border-[#e7ece9]"><td className="px-4 py-3 font-bold">{line.product_name}</td><td className="px-4 py-3">{line.batch_no}<div className="text-xs text-[#617068]">Exp {line.expiry_date}</div></td><td className="px-4 py-3">{line.quantity_base}</td><td className="px-4 py-3">₹{(line.unit_price_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(line.discount_paise / 100).toFixed(2)}</td><td className="px-4 py-3">₹{(lineTotal(line) / 100).toFixed(2)}</td><td className="px-4 py-3"><div className="flex gap-3"><button type="button" onClick={() => startEdit(index)} className="text-xs font-bold text-[#1f7252]">Edit</button><button type="button" onClick={() => { setCart((current) => current.filter((_, lineIndex) => lineIndex !== index)); if (editingIndex === index) setEditingIndex(null); }} className="text-xs font-bold text-[#a33a32]">Remove</button></div></td></tr>)}</tbody></table>{!cart.length && <p className="px-4 py-8 text-center text-sm text-[#617068]">No items added</p>}</div>
          </div>

          <aside className="border border-[#d9e0dc] bg-white p-4 h-fit"><h2 className="mb-4 font-bold">Bill details</h2><div className="space-y-3"><label className="block text-sm font-semibold">Customer<select value={customerId} onChange={(event) => { setCustomerId(event.target.value); const customer = customers.find((item) => item.id === event.target.value); if (customer) { setCustomerName(customer.name); setCustomerPhone(customer.phone); } }} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Walk-in customer</option>{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}</select></label><div className="grid grid-cols-2 gap-2"><label className="text-xs font-bold">Customer name<input value={customerName} onChange={(event) => setCustomerName(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Phone<input value={customerPhone} onChange={(event) => setCustomerPhone(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label></div><label className="block text-xs font-bold">State<input value={customerState} onChange={(event) => setCustomerState(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><div className="border-t border-[#e3e8e5] pt-3"><p className="mb-2 text-xs font-bold uppercase text-[#617068]">Prescription</p><label className="block text-xs font-bold">Prescriber<input value={prescriberName} onChange={(event) => setPrescriberName(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><div className="mt-2 grid grid-cols-2 gap-2"><label className="text-xs font-bold">Reg. no.<input value={prescriberRegNo} onChange={(event) => setPrescriberRegNo(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Prescription ref.<input value={prescriptionRef} onChange={(event) => setPrescriptionRef(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label></div></div><div className="border-t border-[#e3e8e5] pt-3"><p className="text-sm font-bold">Payments</p><div className="mt-2 grid grid-cols-2 gap-2"><label className="text-xs font-bold">Cash ₹<input type="number" min="0" step="0.01" value={cashAmount} onChange={(event) => setCashAmount(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">UPI ₹<input type="number" min="0" step="0.01" value={upiAmount} onChange={(event) => setUpiAmount(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Card ₹<input type="number" min="0" step="0.01" value={cardAmount} onChange={(event) => setCardAmount(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label><label className="text-xs font-bold">Credit ₹<input type="number" min="0" step="0.01" value={creditAmount} onChange={(event) => setCreditAmount(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label></div><label className="mt-2 block text-xs font-bold">UPI/card reference<input value={paymentReference} onChange={(event) => setPaymentReference(event.target.value)} className="mt-1 h-9 w-full border border-[#bcc7c1] px-2" /></label></div>{cart.some((line) => products.find((product) => product.id === line.product_id)?.schedule) && <div className="border-t border-[#e3e8e5] pt-3"><p className="mb-2 text-xs font-bold uppercase text-[#617068]">Supervisor approval (optional)</p><div className="grid grid-cols-2 gap-2"><input value={supervisorUsername} onChange={(event) => setSupervisorUsername(event.target.value)} placeholder="Username" className="h-9 border border-[#bcc7c1] px-2 text-xs" /><input type="password" value={supervisorPassword} onChange={(event) => setSupervisorPassword(event.target.value)} placeholder="Password" className="h-9 border border-[#bcc7c1] px-2 text-xs" /></div></div>}</div><div className="mt-5 flex items-end justify-between border-t border-[#d9e0dc] pt-4"><span className="text-sm font-bold">Total</span><span className="text-2xl font-bold">₹{(cartTotal / 100).toFixed(2)}</span></div><div className="mt-4 grid grid-cols-2 gap-2"><button type="button" onClick={handleHold} disabled={busy} className="h-11 border border-[#bcc7c1] bg-white text-sm font-bold">Hold</button><button type="submit" disabled={busy || printing || !cart.length} className="h-11 bg-[#1f7252] text-sm font-bold text-white">{autoPrintEnabled ? "Save & print" : "Save bill"}</button></div><p className="mt-2 text-xs text-[#617068]">{autoPrintEnabled ? "Save & print sends the receipt straight to the selected Windows thermal printer." : "Automatic printing is off. Enable it in Settings > Printers to print receipts after each sale."}</p></aside>
        </form>
      )}

      {tab === "held" && (
        <>
          <FilterBar
            shown={filteredHeld.length}
            total={heldBills.length}
            hasFilters={Boolean(heldSearch || heldFrom || heldTo)}
            onReset={() => { setHeldSearch(""); setHeldFrom(""); setHeldTo(""); }}
          >
            <SearchInput value={heldSearch} onChange={setHeldSearch} placeholder="Search customer, phone, item or amount" />
            <DateRangeFilter from={heldFrom} to={heldTo} onFrom={setHeldFrom} onTo={setHeldTo} />
          </FilterBar>
          {filteredHeld.length === 0 ? (
            <p className="border border-[#d9e0dc] bg-white p-5 text-sm text-[#617068]">No held bills match these filters.</p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {filteredHeld.map((bill) => (
                <article key={bill.id} className="border border-[#d9e0dc] bg-white p-4">
                  <div className="flex justify-between gap-3">
                    <div>
                      <p className="font-bold">Held bill</p>
                      <p className="text-sm text-[#617068]">{bill.customer_name ?? "Walk-in"}{bill.customer_phone ? ` · ${bill.customer_phone}` : ""}</p>
                      <p className="text-xs text-[#617068]">{bill.sale_date} · {bill.lines.length} item(s)</p>
                    </div>
                    <p className="font-bold">₹{(bill.total_paise / 100).toFixed(2)}</p>
                  </div>
                  {heldDetailId === bill.id && (
                    <div className="mt-3 border-t border-[#e7ece9] pt-3 text-sm">
                      {bill.prescriber_name && <p className="mb-2 text-xs text-[#617068]">Prescriber: {bill.prescriber_name} {bill.prescriber_reg_no ?? ""}</p>}
                      {bill.lines.map((line) => (
                        <p key={line.id} className="flex justify-between gap-2 text-xs">
                          <span>{line.product_name} · {line.batch_no} · qty {line.quantity_base}</span>
                          <span>₹{(line.total_paise / 100).toFixed(2)}</span>
                        </p>
                      ))}
                    </div>
                  )}
                  <div className="mt-4 flex flex-wrap gap-2">
                    <button type="button" onClick={() => handleResumeHeld(bill)} disabled={busy} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Resume</button>
                    <button type="button" onClick={() => handleFinaliseHeld(bill)} disabled={busy} className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white">Finalise cash</button>
                    <button type="button" onClick={() => setHeldDetailId((current) => (current === bill.id ? "" : bill.id))} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">{heldDetailId === bill.id ? "Hide items" : "View items"}</button>
                    <button type="button" onClick={() => handleDiscardHeld(bill)} disabled={busy} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Discard</button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}

      {tab === "invoices" && (
        <>
          {detailLoading && <p className="mb-4 text-sm font-semibold text-[#617068]">Loading invoice details...</p>}
          {detailInvoice && (
            <div className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#e7ece9] pb-4">
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Invoice details</p>
                  <h2 className="mt-1 text-xl font-bold">{detailInvoice.invoice_no}</h2>
                  <p className="text-sm text-[#617068]">
                    {detailInvoice.sale_date} · {detailInvoice.status} · {detailInvoice.customer_name ?? "Walk-in"}{detailInvoice.customer_phone ? ` · ${detailInvoice.customer_phone}` : ""}
                  </p>
                  {detailInvoice.prescriber_name && (
                    <p className="text-xs text-[#617068]">Prescriber: {detailInvoice.prescriber_name} {detailInvoice.prescriber_reg_no ?? ""}{detailInvoice.prescription_ref ? ` · Ref ${detailInvoice.prescription_ref}` : ""}</p>
                  )}
                  {detailInvoice.supervisor_username && <p className="text-xs text-[#617068]">Supervisor: {detailInvoice.supervisor_username}</p>}
                </div>
                <div className="flex flex-wrap items-center gap-4">
                  <div><p className="text-xs text-[#617068]">Total</p><p className="text-xl font-bold">₹{(detailInvoice.total_paise / 100).toFixed(2)}</p></div>
                  <div><p className="text-xs text-[#617068]">Paid</p><p className="font-bold">₹{(detailInvoice.paid_paise / 100).toFixed(2)}</p></div>
                  <div><p className="text-xs text-[#617068]">Balance</p><p className="font-bold">₹{((detailInvoice.total_paise - detailInvoice.paid_paise) / 100).toFixed(2)}</p></div>
                </div>
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-4">
                <div><p className="text-xs text-[#617068]">Gross</p><p className="font-bold">₹{(detailInvoice.gross_paise / 100).toFixed(2)}</p></div>
                <div><p className="text-xs text-[#617068]">Discount</p><p className="font-bold">₹{(detailInvoice.discount_paise / 100).toFixed(2)}</p></div>
                <div><p className="text-xs text-[#617068]">Taxable</p><p className="font-bold">₹{(detailInvoice.taxable_paise / 100).toFixed(2)}</p></div>
                <div><p className="text-xs text-[#617068]">Tax</p><p className="font-bold">₹{(detailInvoice.tax_paise / 100).toFixed(2)}</p><p className="text-xs text-[#617068]">CGST ₹{(detailInvoice.cgst_paise / 100).toFixed(2)} · SGST ₹{(detailInvoice.sgst_paise / 100).toFixed(2)} · IGST ₹{(detailInvoice.igst_paise / 100).toFixed(2)}</p></div>
              </div>

              <div className="mt-4 overflow-x-auto border border-[#e3e8e5]">
                <table className="w-full text-left text-sm">
                  <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]">
                    <tr><th className="px-3 py-2">Item</th><th className="px-3 py-2">Batch / expiry</th><th className="px-3 py-2">Qty</th><th className="px-3 py-2">Rate</th><th className="px-3 py-2">Discount</th><th className="px-3 py-2">GST</th><th className="px-3 py-2">Tax</th><th className="px-3 py-2">Total</th></tr>
                  </thead>
                  <tbody>
                    {detailInvoice.lines.map((line) => (
                      <tr key={line.id} className="border-t border-[#edf0ee]">
                        <td className="px-3 py-2 font-bold">{line.product_name}</td>
                        <td className="px-3 py-2">{line.batch_no}<div className="text-xs text-[#617068]">{line.expiry_date}</div></td>
                        <td className="px-3 py-2">{line.quantity_base}</td>
                        <td className="px-3 py-2">₹{(line.unit_price_paise / 100).toFixed(2)}</td>
                        <td className="px-3 py-2">₹{(line.discount_paise / 100).toFixed(2)}</td>
                        <td className="px-3 py-2">{(line.gst_rate_basis_points / 100).toFixed(2)}%</td>
                        <td className="px-3 py-2">₹{(line.tax_paise / 100).toFixed(2)}</td>
                        <td className="px-3 py-2 font-bold">₹{(line.total_paise / 100).toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="mt-4 grid gap-5 lg:grid-cols-2">
                <div>
                  <h3 className="mb-2 text-sm font-bold">Payments ({detailInvoice.payments.length})</h3>
                  <div className="overflow-x-auto border border-[#e3e8e5]">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]"><tr><th className="px-3 py-2">Mode</th><th className="px-3 py-2">Reference</th><th className="px-3 py-2">Amount</th></tr></thead>
                      <tbody>
                        {detailInvoice.payments.length === 0 ? <EmptyRow colSpan={3} text="No payment rows." /> : detailInvoice.payments.map((payment) => (
                          <tr key={payment.id} className="border-t border-[#edf0ee]"><td className="px-3 py-2">{payment.mode}</td><td className="px-3 py-2">{payment.reference ?? "-"}</td><td className="px-3 py-2 font-bold">₹{(payment.amount_paise / 100).toFixed(2)}</td></tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                <div>
                  <h3 className="mb-2 text-sm font-bold">Print attempts ({detailJobs.length})</h3>
                  <div className="overflow-x-auto border border-[#e3e8e5]">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]"><tr><th className="px-3 py-2">Time</th><th className="px-3 py-2">Attempt</th><th className="px-3 py-2">Status</th><th className="px-3 py-2">Windows job</th></tr></thead>
                      <tbody>
                        {detailJobs.length === 0 ? <EmptyRow colSpan={4} text="No print attempts." /> : detailJobs.map((job) => (
                          <tr key={job.id} className="border-t border-[#edf0ee]">
                            <td className="px-3 py-2">{new Date(job.created_at).toLocaleString()}</td>
                            <td className="px-3 py-2">{job.attempt}</td>
                            <td className="px-3 py-2">{job.status}{job.error_message ? `: ${job.error_message}` : ""}</td>
                            <td className="px-3 py-2">{job.windows_job_id ?? "-"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={() => { void printSavedInvoice(detailInvoice); }} disabled={busy || printing} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold disabled:opacity-50">{printing ? "Printing..." : "Reprint"}</button>
                {detailInvoice.customer_id && onNavigate && (
                  <button type="button" onClick={() => onNavigate("customers", { customerId: detailInvoice.customer_id ?? undefined })} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">View customer</button>
                )}
                <button type="button" onClick={() => setDetailInvoice(null)} className="ml-auto h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Close details</button>
              </div>
            </div>
          )}

          <FilterBar
            shown={filteredInvoices.length}
            total={invoices.length}
            hasFilters={Boolean(invoiceSearch || invoiceStatus !== "finalised" || invoicePayment !== "all" || invoiceFrom || invoiceTo)}
            onReset={() => { setInvoiceSearch(""); setInvoiceStatus("finalised"); setInvoicePayment("all"); setInvoiceFrom(""); setInvoiceTo(""); }}
          >
            <SearchInput value={invoiceSearch} onChange={setInvoiceSearch} placeholder="Search invoice, customer, phone or prescriber" />
            <SelectFilter
              label="Status"
              value={invoiceStatus}
              onChange={setInvoiceStatus}
              options={[["finalised", "Finalised"], ["all", "All"], ["held", "Held"], ["draft", "Draft"]]}
            />
            <SelectFilter
              label="Payment"
              value={invoicePayment}
              onChange={setInvoicePayment}
              options={[["all", "All"], ["paid", "Fully paid"], ["credit", "Credit balance"], ["cash", "Cash"], ["upi", "UPI"], ["card", "Card"]]}
            />
            <DateRangeFilter from={invoiceFrom} to={invoiceTo} onFrom={setInvoiceFrom} onTo={setInvoiceTo} />
          </FilterBar>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr><th className="px-4 py-3">Invoice</th><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Total</th><th className="px-4 py-3">Balance</th><th className="px-4 py-3">Details</th><th className="px-4 py-3">Reprint</th></tr>
              </thead>
              <tbody>
                {filteredInvoices.length === 0 ? (
                  <EmptyRow colSpan={8} text="No invoices match these filters." />
                ) : filteredInvoices.map((invoice) => (
                  <tr key={invoice.id} className={`border-t border-[#e7ece9] ${detailInvoice?.id === invoice.id ? "bg-[#f2f8f4]" : ""}`}>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => { void openInvoiceDetail(invoice.id); }} className="font-bold text-[#17362b] underline-offset-2 hover:underline">{invoice.invoice_no}</button>
                    </td>
                    <td className="px-4 py-3">
                      {invoice.customer_id && onNavigate ? (
                        <button type="button" onClick={() => onNavigate("customers", { customerId: invoice.customer_id ?? undefined })} className="text-left underline-offset-2 hover:underline">{invoice.customer_name ?? "Walk-in"}</button>
                      ) : (invoice.customer_name ?? "Walk-in")}
                    </td>
                    <td className="px-4 py-3">{invoice.sale_date}</td>
                    <td className="px-4 py-3">{invoice.status}</td>
                    <td className="px-4 py-3 font-bold">₹{(invoice.total_paise / 100).toFixed(2)}</td>
                    <td className="px-4 py-3">₹{((invoice.total_paise - invoice.paid_paise) / 100).toFixed(2)}</td>
                    <td className="px-4 py-3"><button type="button" onClick={() => { void openInvoiceDetail(invoice.id); }} className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">View</button></td>
                    <td className="px-4 py-3"><button type="button" onClick={() => { void printSavedInvoice(invoice); }} disabled={busy || printing} className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold disabled:cursor-not-allowed disabled:opacity-50">{printing ? "Printing..." : "Reprint"}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "h1" && (
        <>
          <FilterBar
            shown={filteredH1.length}
            total={h1Rows.length}
            hasFilters={Boolean(h1Search || h1From || h1To)}
            onReset={() => { setH1Search(""); setH1From(""); setH1To(""); }}
          >
            <SearchInput value={h1Search} onChange={setH1Search} placeholder="Search invoice, medicine, batch, patient or prescriber" />
            <DateRangeFilter from={h1From} to={h1To} onFrom={setH1From} onTo={setH1To} />
          </FilterBar>
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr><th className="px-4 py-3">Invoice</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Medicine</th><th className="px-4 py-3">Batch</th><th className="px-4 py-3">Qty</th><th className="px-4 py-3">Patient</th><th className="px-4 py-3">Prescriber</th></tr>
              </thead>
              <tbody>
                {filteredH1.length === 0 ? (
                  <EmptyRow colSpan={7} text="No H1 register rows match these filters." />
                ) : filteredH1.map((row, index) => (
                  <tr key={`${row.invoice_id}-${index}`} className="border-t border-[#e7ece9]">
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => { void openInvoiceDetail(row.invoice_id); setTab("invoices"); }} className="font-bold text-[#17362b] underline-offset-2 hover:underline">{row.invoice_no}</button>
                    </td>
                    <td className="px-4 py-3">{row.sale_date}</td>
                    <td className="px-4 py-3">{row.product_name}</td>
                    <td className="px-4 py-3">{row.batch_no}</td>
                    <td className="px-4 py-3">{row.quantity_base}</td>
                    <td className="px-4 py-3">{row.patient_name ?? "-"}</td>
                    <td className="px-4 py-3">{row.prescriber_name ?? "-"}<div className="text-xs text-[#617068]">{row.prescriber_reg_no ?? ""}</div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "returns" && <><form onSubmit={handlePostReturn} className="mb-5 border border-[#d9e0dc] bg-white p-5"><div className="grid gap-4 md:grid-cols-4"><label className="text-sm font-semibold">Invoice<select value={returnInvoiceId} onChange={(event) => setReturnInvoiceId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select invoice</option>{invoices.map((invoice) => <option key={invoice.id} value={invoice.id}>{invoice.invoice_no}</option>)}</select></label><label className="text-sm font-semibold">Line<select value={returnLineId} onChange={(event) => setReturnLineId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select line</option>{invoices.find((invoice) => invoice.id === returnInvoiceId)?.lines.map((line) => <option key={line.id} value={line.id}>{line.product_name} - {line.batch_no}</option>)}</select></label><label className="text-sm font-semibold">Quantity<input type="number" min="1" value={returnQty} onChange={(event) => setReturnQty(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Refund mode<select value={refundMode} onChange={(event) => setRefundMode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option><option value="credit">Credit</option></select></label><label className="text-sm font-semibold md:col-span-2">Reason<input value={returnReason} onChange={(event) => setReturnReason(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Refund reference<input value={refundReference} onChange={(event) => setRefundReference(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="flex h-10 items-end pb-2 text-sm"><input type="checkbox" checked={returnRestock} onChange={(event) => setReturnRestock(event.target.checked)} className="mr-2" />Restock as saleable</label></div><button type="submit" disabled={busy || !returnInvoiceId || !returnLineId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Post return</button></form><FilterBar
          shown={filteredReturns.length}
          total={saleReturns.length}
          hasFilters={Boolean(returnSearch || returnMode !== "all" || returnFrom || returnTo)}
          onReset={() => { setReturnSearch(""); setReturnMode("all"); setReturnFrom(""); setReturnTo(""); }}
        >
          <SearchInput value={returnSearch} onChange={setReturnSearch} placeholder="Search credit note, invoice, reason or refund" />
          <SelectFilter
            label="Refund mode"
            value={returnMode}
            onChange={setReturnMode}
            options={[["all", "All"], ["cash", "Cash"], ["upi", "UPI"], ["card", "Card"], ["credit", "Credit"]]}
          />
          <DateRangeFilter from={returnFrom} to={returnTo} onFrom={setReturnFrom} onTo={setReturnTo} />
        </FilterBar>
        {selectedReturn && (
          <div className="mb-5 border border-[#d9e0dc] bg-white p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase text-[#617068]">Credit note details</p>
                <h2 className="mt-1 text-xl font-bold">{selectedReturn.credit_note_no}</h2>
                <p className="text-sm text-[#617068]">
                  Invoice {selectedReturn.invoice_no} · {selectedReturn.return_date} · {selectedReturn.reason} · Refund {selectedReturn.refund_mode}{selectedReturn.refund_reference ? ` (${selectedReturn.refund_reference})` : ""}
                </p>
              </div>
              <button type="button" onClick={() => setSelectedReturnId("")} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Close details</button>
            </div>
            <div className="mt-4 overflow-x-auto border border-[#e3e8e5]">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#f4f7f5] text-xs uppercase text-[#617068]">
                  <tr><th className="px-3 py-2">Product</th><th className="px-3 py-2">Batch</th><th className="px-3 py-2">Qty</th><th className="px-3 py-2">Restock</th><th className="px-3 py-2">Taxable</th><th className="px-3 py-2">Tax</th><th className="px-3 py-2">Total</th></tr>
                </thead>
                <tbody>
                  {selectedReturn.lines.map((line) => (
                    <tr key={line.id} className="border-t border-[#edf0ee]">
                      <td className="px-3 py-2 font-bold">{line.product_name}</td>
                      <td className="px-3 py-2">{line.batch_no}</td>
                      <td className="px-3 py-2">{line.quantity_base}</td>
                      <td className="px-3 py-2">{line.restock ? "Yes" : "No"}</td>
                      <td className="px-3 py-2">₹{(line.taxable_paise / 100).toFixed(2)}</td>
                      <td className="px-3 py-2">₹{(line.tax_paise / 100).toFixed(2)}</td>
                      <td className="px-3 py-2 font-bold">₹{(line.total_paise / 100).toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
              <tr><th className="px-4 py-3">Credit note</th><th className="px-4 py-3">Invoice</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Reason</th><th className="px-4 py-3">Refund</th><th className="px-4 py-3">Total</th><th className="px-4 py-3">Details</th></tr>
            </thead>
            <tbody>
              {filteredReturns.length === 0 ? (
                <EmptyRow colSpan={7} text="No sale returns match these filters." />
              ) : filteredReturns.map((item) => (
                <tr key={item.id} className={`border-t border-[#e7ece9] ${item.id === selectedReturnId ? "bg-[#f2f8f4]" : ""}`}>
                  <td className="px-4 py-3 font-bold">{item.credit_note_no}</td>
                  <td className="px-4 py-3">
                    <button type="button" onClick={() => { void openInvoiceDetail(item.invoice_id); setTab("invoices"); }} className="font-semibold text-[#17362b] underline-offset-2 hover:underline">{item.invoice_no}</button>
                  </td>
                  <td className="px-4 py-3">{item.return_date}</td>
                  <td className="px-4 py-3">{item.reason}</td>
                  <td className="px-4 py-3">{item.refund_mode}{item.refund_reference ? ` · ${item.refund_reference}` : ""}</td>
                  <td className="px-4 py-3 font-bold">₹{(item.total_paise / 100).toFixed(2)}</td>
                  <td className="px-4 py-3"><button type="button" onClick={() => setSelectedReturnId((current) => (current === item.id ? "" : item.id))} className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">{selectedReturnId === item.id ? "Hide" : "View"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>}
    </section>
  );
}
