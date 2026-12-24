import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createCustomer,
  customerAgeing,
  customerLedger,
  listCustomerPayments,
  listCustomers,
  recordCustomerPayment,
  updateCustomer,
  type CustomerAgeingOut,
  type CustomerLedgerOut,
  type CustomerOut,
  type CustomerPaymentOut,
} from "./api";
import { EmptyRow, FilterBar, SearchInput, SelectFilter, matchesQuery } from "./ListFilters";
import type { ModuleNav, NavigateFn } from "./navigation";

type Tab = "customers" | "collections" | "ageing";

const money = (paise: number) => `₹${(paise / 100).toFixed(2)}`;

export default function Customers({
  token,
  nav,
  onNavigate,
}: {
  token: string;
  nav?: ModuleNav | null;
  onNavigate?: NavigateFn;
}) {
  const [tab, setTab] = useState<Tab>("customers");
  const [customers, setCustomers] = useState<CustomerOut[]>([]);
  const [ageing, setAgeing] = useState<CustomerAgeingOut[]>([]);
  const [ledger, setLedger] = useState<CustomerLedgerOut[]>([]);
  const [payments, setPayments] = useState<CustomerPaymentOut[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [ageingSearch, setAgeingSearch] = useState("");
  const [ageingBucket, setAgeingBucket] = useState("all");
  const [ledgerSearch, setLedgerSearch] = useState("");
  const [ledgerType, setLedgerType] = useState("all");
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

  const loadCustomers = () => listCustomers(token, "", true).then(setCustomers);

  useEffect(() => {
    Promise.all([listCustomers(token, "", true), customerAgeing(token)])
      .then(([customerRows, ageingRows]) => {
        setCustomers(customerRows);
        setAgeing(ageingRows);
      })
      .catch(handleError);
  }, [token]);

  useEffect(() => {
    setError("");
    if (tab === "ageing") customerAgeing(token).then(setAgeing).catch(handleError);
  }, [tab, token]);

  useEffect(() => {
    if (!selectedCustomerId) {
      setLedger([]);
      setPayments([]);
      return;
    }
    customerLedger(token, selectedCustomerId).then(setLedger).catch(handleError);
    listCustomerPayments(token, selectedCustomerId).then(setPayments).catch(handleError);
  }, [selectedCustomerId, token]);

  useEffect(() => {
    if (!nav) return;
    const target = nav.target;
    if (target.tab === "customers" || target.tab === "collections" || target.tab === "ageing") {
      setTab(target.tab);
    }
    if (target.customerId) {
      setSelectedCustomerId(target.customerId);
      setTab("collections");
    }
  }, [nav]);

  function handleError(caught: unknown) {
    setError(caught instanceof ApiError ? caught.detail : "Unable to load customer data");
  }

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createCustomer(token, {
        name: name.trim(),
        phone: phone.trim(),
        credit_limit_paise: Math.round(Number(creditLimit || 0) * 100),
      });
      setName("");
      setPhone("");
      setCreditLimit("");
      setShowForm(false);
      await loadCustomers();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const handleCollection = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await recordCustomerPayment(token, selectedCustomerId, {
        amount_paise: Math.round(Number(paymentAmount) * 100),
        received_on: paymentDate,
        mode: paymentMode,
        reference: paymentReference.trim() || null,
        note: paymentNote.trim() || null,
      });
      setPaymentAmount("");
      setPaymentReference("");
      setPaymentNote("");
      await Promise.all([
        loadCustomers(),
        customerAgeing(token).then(setAgeing),
        customerLedger(token, selectedCustomerId).then(setLedger),
        listCustomerPayments(token, selectedCustomerId).then(setPayments),
      ]);
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const toggleCustomer = async (customer: CustomerOut) => {
    setBusy(true);
    setError("");
    try {
      await updateCustomer(token, customer.id, { is_active: !customer.is_active });
      await loadCustomers();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const openCustomer = (customerId: string) => {
    setSelectedCustomerId(customerId);
    setLedgerSearch("");
    setLedgerType("all");
    setTab("collections");
  };

  const filteredCustomers = customers.filter((customer) => {
    if (statusFilter === "active" && !customer.is_active) return false;
    if (statusFilter === "inactive" && customer.is_active) return false;
    return matchesQuery(search, [customer.name, customer.phone]);
  });

  const filteredAgeing = ageing.filter((row) => {
    if (!matchesQuery(ageingSearch, [row.customer_name, row.phone])) return false;
    if (ageingBucket === "over_90") return row.over_90_paise > 0;
    if (ageingBucket === "61_90") return row.days_61_90_paise > 0;
    if (ageingBucket === "31_60") return row.days_31_60_paise > 0;
    if (ageingBucket === "current") return row.current_paise > 0;
    if (ageingBucket === "overdue") {
      return row.days_31_60_paise + row.days_61_90_paise + row.over_90_paise > 0;
    }
    return true;
  });

  const ledgerTypes = Array.from(new Set(ledger.map((entry) => entry.entry_type))).sort();
  const filteredLedger = ledger.filter((entry) => {
    if (ledgerType !== "all" && entry.entry_type !== ledgerType) return false;
    return matchesQuery(ledgerSearch, [
      entry.entry_type,
      entry.entry_date,
      entry.reference_type,
      entry.reference_id,
      entry.note,
      entry.amount_paise,
    ]);
  });

  const selectedCustomer = customers.find((customer) => customer.id === selectedCustomerId) ?? null;

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Customers</p>
          <h1 className="mt-1 text-2xl font-semibold">Profiles, credit and collections</h1>
        </div>
        {tab === "customers" && (
          <button
            type="button"
            onClick={() => setShowForm((value) => !value)}
            className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white"
          >
            {showForm ? "Close form" : "Add customer"}
          </button>
        )}
      </div>

      <div className="mb-5 flex overflow-x-auto border-b border-[#d9e0dc]">
        {([
          ["customers", "Customers"],
          ["collections", "Collections"],
          ["ageing", "Ageing"],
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

      {tab === "customers" && (
        <>
          {showForm && (
            <form onSubmit={handleCreate} className="mb-5 grid gap-4 border border-[#d9e0dc] bg-white p-5 md:grid-cols-3">
              <label className="text-sm font-semibold">Name
                <input value={name} onChange={(event) => setName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Phone
                <input value={phone} onChange={(event) => setPhone(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Credit limit (₹)
                <input type="number" min="0" step="0.01" value={creditLimit} onChange={(event) => setCreditLimit(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <div className="md:col-span-3">
                <button type="submit" disabled={busy} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Create customer</button>
              </div>
            </form>
          )}

          <FilterBar
            shown={filteredCustomers.length}
            total={customers.length}
            hasFilters={Boolean(search || statusFilter !== "all")}
            onReset={() => { setSearch(""); setStatusFilter("all"); }}
          >
            <SearchInput value={search} onChange={setSearch} placeholder="Search name or phone" />
            <SelectFilter
              label="Status"
              value={statusFilter}
              onChange={setStatusFilter}
              options={[["all", "All"], ["active", "Active"], ["inactive", "Disabled"]]}
            />
          </FilterBar>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Credit limit</th>
                  <th className="px-4 py-3">Balance</th>
                  <th className="px-4 py-3">Available credit</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredCustomers.length === 0 ? (
                  <EmptyRow colSpan={6} text="No customers match these filters." />
                ) : filteredCustomers.map((customer) => (
                  <tr key={customer.id} className="border-t border-[#e7ece9]">
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => openCustomer(customer.id)} className="text-left">
                        <span className="font-bold text-[#17362b] underline-offset-2 hover:underline">{customer.name}</span>
                        <span className="block text-xs text-[#617068]">{customer.phone}</span>
                      </button>
                    </td>
                    <td className="px-4 py-3">{money(customer.credit_limit_paise)}</td>
                    <td className="px-4 py-3 font-bold">{money(customer.balance_paise)}</td>
                    <td className="px-4 py-3">{money(customer.available_credit_paise)}</td>
                    <td className="px-4 py-3">
                      <span className={customer.is_active ? "font-semibold text-[#1f7252]" : "font-semibold text-[#a33a32]"}>
                        {customer.is_active ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => toggleCustomer(customer)}
                        className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold disabled:opacity-50"
                      >
                        {customer.is_active ? "Disable" : "Enable"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "collections" && (
        <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
          <aside className="border border-[#d9e0dc] bg-white p-5">
            <h2 className="mb-4 font-bold">Record collection</h2>
            <form onSubmit={handleCollection}>
              <label className="block text-sm font-semibold">Customer
                <select
                  value={selectedCustomerId}
                  onChange={(event) => setSelectedCustomerId(event.target.value)}
                  required
                  className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"
                >
                  <option value="">Select customer</option>
                  {customers.map((customer) => (
                    <option key={customer.id} value={customer.id}>
                      {customer.name}{customer.is_active ? "" : " (disabled)"}
                    </option>
                  ))}
                </select>
              </label>
              <label className="mt-4 block text-sm font-semibold">Amount (₹)
                <input type="number" min="0.01" step="0.01" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="mt-4 block text-sm font-semibold">Received on
                <input type="date" value={paymentDate} onChange={(event) => setPaymentDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="mt-4 block text-sm font-semibold">Mode
                <select value={paymentMode} onChange={(event) => setPaymentMode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                  <option value="cash">Cash</option>
                  <option value="upi">UPI</option>
                  <option value="card">Card</option>
                  <option value="bank">Bank</option>
                  <option value="cheque">Cheque</option>
                </select>
              </label>
              <label className="mt-4 block text-sm font-semibold">Reference
                <input value={paymentReference} onChange={(event) => setPaymentReference(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="mt-4 block text-sm font-semibold">Note
                <input value={paymentNote} onChange={(event) => setPaymentNote(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <button type="submit" disabled={busy || !selectedCustomerId} className="mt-5 h-10 w-full bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">
                Record collection
              </button>
            </form>
          </aside>

          <div>
            {selectedCustomer ? (
              <>
                <div className="mb-4 flex flex-wrap items-start justify-between gap-3 border border-[#d9e0dc] bg-white p-4">
                  <div>
                    <p className="text-xs font-bold uppercase text-[#617068]">Customer</p>
                    <p className="text-lg font-bold">{selectedCustomer.name}</p>
                    <p className="text-sm text-[#617068]">{selectedCustomer.phone}</p>
                    <p className={`mt-1 text-sm font-semibold ${selectedCustomer.is_active ? "text-[#1f7252]" : "text-[#a33a32]"}`}>
                      {selectedCustomer.is_active ? "Active" : "Disabled"}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-end gap-4">
                    <div><p className="text-xs text-[#617068]">Credit limit</p><p className="font-bold">{money(selectedCustomer.credit_limit_paise)}</p></div>
                    <div><p className="text-xs text-[#617068]">Balance</p><p className="font-bold">{money(selectedCustomer.balance_paise)}</p></div>
                    <div><p className="text-xs text-[#617068]">Available credit</p><p className="font-bold">{money(selectedCustomer.available_credit_paise)}</p></div>
                    {onNavigate && (
                      <button
                        type="button"
                        onClick={() => onNavigate("billing", { tab: "invoices", search: selectedCustomer.name })}
                        className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold"
                      >
                        View invoices
                      </button>
                    )}
                  </div>
                </div>

                <FilterBar
                  shown={filteredLedger.length}
                  total={ledger.length}
                  hasFilters={Boolean(ledgerSearch || ledgerType !== "all")}
                  onReset={() => { setLedgerSearch(""); setLedgerType("all"); }}
                >
                  <SearchInput value={ledgerSearch} onChange={setLedgerSearch} placeholder="Search ledger: type, date, note" />
                  <SelectFilter
                    label="Entry"
                    value={ledgerType}
                    onChange={setLedgerType}
                    options={[["all", "All"], ...ledgerTypes.map((type) => [type, type] as [string, string])]}
                  />
                </FilterBar>

                <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                      <tr>
                        <th className="px-4 py-3">Date</th>
                        <th className="px-4 py-3">Type</th>
                        <th className="px-4 py-3">Amount</th>
                        <th className="px-4 py-3">Balance</th>
                        <th className="px-4 py-3">Note</th>
                        <th className="px-4 py-3">Reference</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredLedger.length === 0 ? (
                        <EmptyRow colSpan={6} text="No ledger entries match these filters." />
                      ) : filteredLedger.map((entry) => (
                        <tr key={entry.id} className="border-t border-[#e7ece9]">
                          <td className="px-4 py-3">{entry.entry_date}</td>
                          <td className="px-4 py-3">{entry.entry_type}</td>
                          <td className={`px-4 py-3 font-bold ${entry.amount_paise < 0 ? "text-[#1f7252]" : ""}`}>{money(entry.amount_paise)}</td>
                          <td className="px-4 py-3">{money(entry.balance_after)}</td>
                          <td className="px-4 py-3">{entry.note ?? "-"}</td>
                          <td className="px-4 py-3">
                            {entry.reference_type === "sale_invoice" && entry.reference_id && onNavigate ? (
                              <button
                                type="button"
                                onClick={() => onNavigate("billing", { tab: "invoices", invoiceId: entry.reference_id ?? undefined })}
                                className="text-xs font-bold text-[#1f7252] underline-offset-2 hover:underline"
                              >
                                Open invoice
                              </button>
                            ) : (
                              <span className="text-xs text-[#617068]">{entry.reference_type ?? "-"}</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <h3 className="mb-2 mt-5 font-bold">Collections received</h3>
                <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                      <tr>
                        <th className="px-4 py-3">Received on</th>
                        <th className="px-4 py-3">Mode</th>
                        <th className="px-4 py-3">Reference</th>
                        <th className="px-4 py-3">Note</th>
                        <th className="px-4 py-3">Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {payments.length === 0 ? (
                        <EmptyRow colSpan={5} text="No collections recorded for this customer." />
                      ) : payments.map((payment) => (
                        <tr key={payment.id} className="border-t border-[#e7ece9]">
                          <td className="px-4 py-3">{payment.received_on}</td>
                          <td className="px-4 py-3">{payment.mode}</td>
                          <td className="px-4 py-3">{payment.reference ?? "-"}</td>
                          <td className="px-4 py-3">{payment.note ?? "-"}</td>
                          <td className="px-4 py-3 font-bold">{money(payment.amount_paise)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <p className="border border-[#d9e0dc] bg-white p-5 text-sm text-[#617068]">
                Select a customer to see profile, ledger and collections. Click a customer name in the Customers or Ageing tab.
              </p>
            )}
          </div>
        </div>
      )}

      {tab === "ageing" && (
        <>
          <FilterBar
            shown={filteredAgeing.length}
            total={ageing.length}
            hasFilters={Boolean(ageingSearch || ageingBucket !== "all")}
            onReset={() => { setAgeingSearch(""); setAgeingBucket("all"); }}
          >
            <SearchInput value={ageingSearch} onChange={setAgeingSearch} placeholder="Search customer or phone" />
            <SelectFilter
              label="Ageing"
              value={ageingBucket}
              onChange={setAgeingBucket}
              options={[
                ["all", "All"],
                ["overdue", "Any overdue"],
                ["current", "Current"],
                ["31_60", "31-60 days"],
                ["61_90", "61-90 days"],
                ["over_90", "Over 90 days"],
              ]}
            />
          </FilterBar>
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Outstanding</th>
                  <th className="px-4 py-3">Current</th>
                  <th className="px-4 py-3">31-60</th>
                  <th className="px-4 py-3">61-90</th>
                  <th className="px-4 py-3">Over 90</th>
                </tr>
              </thead>
              <tbody>
                {filteredAgeing.length === 0 ? (
                  <EmptyRow colSpan={6} text="No customers match these filters." />
                ) : filteredAgeing.map((row) => (
                  <tr key={row.customer_id} className="border-t border-[#e7ece9] hover:bg-[#f7f9f7]">
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => openCustomer(row.customer_id)} className="text-left">
                        <span className="font-bold text-[#17362b] underline-offset-2 hover:underline">{row.customer_name}</span>
                        <span className="block text-xs text-[#617068]">{row.phone}</span>
                      </button>
                    </td>
                    <td className="px-4 py-3 font-bold">{money(row.outstanding_paise)}</td>
                    <td className="px-4 py-3">{money(row.current_paise)}</td>
                    <td className="px-4 py-3">{money(row.days_31_60_paise)}</td>
                    <td className="px-4 py-3">{money(row.days_61_90_paise)}</td>
                    <td className="px-4 py-3">{money(row.over_90_paise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
