import { useEffect, useState } from "react";

import { ApiError, listBatches, listCashShifts, listCustomers, listPurchaseInvoices, listSaleInvoices, supplierDues, type BatchOut, type CashShiftOut, type CustomerOut, type PurchaseInvoiceOut, type SaleInvoiceOut, type SupplierAgeingOut } from "./api";

export default function Reports({ token }: { token: string }) {
  const [sales, setSales] = useState<SaleInvoiceOut[]>([]);
  const [purchases, setPurchases] = useState<PurchaseInvoiceOut[]>([]);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [customers, setCustomers] = useState<CustomerOut[]>([]);
  const [supplierDuesRows, setSupplierDuesRows] = useState<SupplierAgeingOut[]>([]);
  const [shifts, setShifts] = useState<CashShiftOut[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([listSaleInvoices(token), listPurchaseInvoices(token), listBatches(token), listCustomers(token), supplierDues(token), listCashShifts(token)])
      .then(([salesRows, purchaseRows, batchRows, customerRows, dueRows, shiftRows]) => { setSales(salesRows); setPurchases(purchaseRows); setBatches(batchRows); setCustomers(customerRows); setSupplierDuesRows(dueRows); setShifts(shiftRows); })
      .catch((caught) => setError(caught instanceof ApiError ? caught.detail : "Unable to load reports"));
  }, [token]);

  const finalSales = sales.filter((sale) => sale.status === "finalised");
  const salesTotal = finalSales.reduce((sum, sale) => sum + sale.total_paise, 0);
  const taxTotal = finalSales.reduce((sum, sale) => sum + sale.tax_paise, 0);
  const purchaseTotal = purchases.reduce((sum, purchase) => sum + purchase.total_paise, 0);
  const stockValue = batches.reduce((sum, batch) => sum + batch.qty_on_hand * batch.purchase_rate_paise, 0);
  const customerOutstanding = customers.reduce((sum, customer) => sum + customer.balance_paise, 0);
  const supplierOutstanding = supplierDuesRows.reduce((sum, row) => sum + row.outstanding_paise, 0);
  const cashSales = finalSales.reduce((sum, sale) => sum + sale.payments.filter((payment) => payment.mode === "cash").reduce((paid, payment) => paid + payment.amount_paise, 0), 0);

  const cards = [
    ["Sales", `₹${(salesTotal / 100).toFixed(2)}`],
    ["GST collected", `₹${(taxTotal / 100).toFixed(2)}`],
    ["Purchases", `₹${(purchaseTotal / 100).toFixed(2)}`],
    ["Stock valuation", `₹${(stockValue / 100).toFixed(2)}`],
  ];

  return (
    <section><div className="mb-6"><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Reports</p><h1 className="mt-1 text-2xl font-semibold">Operational summary</h1></div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">{cards.map(([label, value]) => <article key={label} className="border border-[#d9e0dc] bg-white p-5"><p className="text-xs font-bold uppercase text-[#617068]">{label}</p><p className="mt-2 text-2xl font-bold">{value}</p></article>)}</div>
      <div className="mt-5 grid gap-5 xl:grid-cols-2"><article className="border border-[#d9e0dc] bg-white p-5"><h2 className="mb-4 font-bold">Counter and receivables</h2><dl className="space-y-3 text-sm"><div className="flex justify-between"><dt>Cash sales</dt><dd className="font-bold">₹{(cashSales / 100).toFixed(2)}</dd></div><div className="flex justify-between"><dt>Customer outstanding</dt><dd className="font-bold">₹{(customerOutstanding / 100).toFixed(2)}</dd></div><div className="flex justify-between"><dt>Supplier outstanding</dt><dd className="font-bold">₹{(supplierOutstanding / 100).toFixed(2)}</dd></div><div className="flex justify-between"><dt>Closed shifts</dt><dd className="font-bold">{shifts.filter((shift) => shift.status === "closed").length}</dd></div></dl></article>
        <article className="border border-[#d9e0dc] bg-white p-5"><h2 className="mb-4 font-bold">Stock attention</h2><dl className="space-y-3 text-sm"><div className="flex justify-between"><dt>Tracked batches</dt><dd className="font-bold">{batches.length}</dd></div><div className="flex justify-between"><dt>Quarantined batches</dt><dd className="font-bold">{batches.filter((batch) => batch.is_quarantined).length}</dd></div><div className="flex justify-between"><dt>Zero-stock batches</dt><dd className="font-bold">{batches.filter((batch) => batch.qty_on_hand === 0).length}</dd></div><div className="flex justify-between"><dt>Expired or near-expiry requires review</dt><dd className="font-bold">{batches.filter((batch) => batch.expiry_date <= new Date(Date.now() + 90 * 86400000).toISOString().slice(0, 10)).length}</dd></div></dl></article></div>
      <div className="mt-5 overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Invoice</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Tax</th><th className="px-4 py-3">Total</th></tr></thead><tbody>{finalSales.slice(0, 50).map((sale) => <tr key={sale.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3 font-bold">{sale.invoice_no}</td><td className="px-4 py-3">{sale.sale_date}</td><td className="px-4 py-3">{sale.customer_name ?? "Walk-in"}</td><td className="px-4 py-3">₹{(sale.tax_paise / 100).toFixed(2)}</td><td className="px-4 py-3 font-bold">₹{(sale.total_paise / 100).toFixed(2)}</td></tr>)}</tbody></table></div>
    </section>
  );
}
