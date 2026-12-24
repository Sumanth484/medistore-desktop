import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, api, getToken, login, logout, setToken, type ApiRecord } from "./api";

type Tab = "overview" | "customers" | "licences" | "devices" | "pending" | "history";

function value(record: ApiRecord, key: string): string {
  const item = record[key];
  return item === null || item === undefined ? "-" : String(item);
}

function App() {
  const [token, setSessionToken] = useState(getToken());
  const [tab, setTab] = useState<Tab>("overview");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [overview, setOverview] = useState<ApiRecord | null>(null);
  const [customers, setCustomers] = useState<ApiRecord[]>([]);
  const [licences, setLicences] = useState<ApiRecord[]>([]);
  const [devices, setDevices] = useState<ApiRecord[]>([]);
  const [pending, setPending] = useState<ApiRecord[]>([]);
  const [events, setEvents] = useState<ApiRecord[]>([]);
  const [audit, setAudit] = useState<ApiRecord[]>([]);
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [licenceCustomerId, setLicenceCustomerId] = useState("");
  const [licenceExpiry, setLicenceExpiry] = useState(() => {
    const date = new Date();
    date.setFullYear(date.getFullYear() + 1);
    return date.toISOString().slice(0, 10);
  });
  const [maxDevices, setMaxDevices] = useState("5");
  const [offlineGraceDays, setOfflineGraceDays] = useState("7");

  const load = async (nextTab = tab) => {
    setError("");
    setBusy(true);
    try {
      if (nextTab === "overview") setOverview(await api<ApiRecord>("/api/v1/admin/overview"));
      if (nextTab === "customers") setCustomers(await api<ApiRecord[]>("/api/v1/admin/customers"));
      if (nextTab === "licences") {
        const [licenceRows, customerRows] = await Promise.all([
          api<ApiRecord[]>("/api/v1/admin/licences"),
          api<ApiRecord[]>("/api/v1/admin/customers"),
        ]);
        setLicences(licenceRows);
        setCustomers(customerRows);
      }
      if (nextTab === "devices") setDevices(await api<ApiRecord[]>("/api/v1/admin/devices"));
      if (nextTab === "pending") setPending(await api<ApiRecord[]>("/api/v1/admin/devices/pending"));
      if (nextTab === "history") {
        setEvents(await api<ApiRecord[]>("/api/v1/admin/events?limit=200"));
        setAudit(await api<ApiRecord[]>("/api/v1/admin/audit?limit=200"));
      }
    } catch (caught) {
      const message = caught instanceof ApiError ? caught.detail : "Unable to load licensing data";
      setError(message);
      if (caught instanceof ApiError && caught.status === 401) {
        setToken(null);
        setSessionToken(null);
      }
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (token) void load(tab);
  }, [token]);

  const handleLogin = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await login(username.trim(), password);
      setToken(response.token);
      setSessionToken(response.token);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to sign in");
    } finally {
      setBusy(false);
    }
  };

  const handleLogout = async () => {
    try { await logout(); } catch { /* local UI logout still succeeds */ }
    setToken(null);
    setSessionToken(null);
  };

  const selectTab = (nextTab: Tab) => {
    setTab(nextTab);
    void load(nextTab);
  };

  const action = async (path: string, method = "POST", body?: ApiRecord) => {
    setBusy(true);
    setError("");
    try {
      await api<ApiRecord>(path, {
        method,
        body: body ? JSON.stringify(body) : undefined,
      });
      await load(tab);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Action failed");
      setBusy(false);
    }
  };

  const createCustomer = async (event: FormEvent) => {
    event.preventDefault();
    await action("/api/v1/admin/customers", "POST", { name: customerName, phone: customerPhone });
    setCustomerName("");
    setCustomerPhone("");
  };

  const createLicence = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await api<ApiRecord>("/api/v1/admin/licences", {
        method: "POST",
        body: JSON.stringify({
          customer_id: licenceCustomerId,
          expires_at: `${licenceExpiry}T23:59:59Z`,
          max_devices: Number(maxDevices),
          offline_grace_days: Number(offlineGraceDays),
        }),
      });
      const activationKey = created.activation_key;
      if (typeof activationKey === "string") {
        window.prompt("Activation key - copy it now", activationKey);
      }
      await load("licences");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to create licence");
      setBusy(false);
    }
  };

  if (!token) {
    return (
      <main className="grid min-h-screen place-items-center bg-[#17362b] px-6">
        <form onSubmit={handleLogin} className="w-full max-w-sm bg-[#fbfcfa] p-8 shadow-2xl">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">MediStore</p>
          <h1 className="mt-2 text-3xl font-semibold">Licensing admin</h1>
          <label className="mt-7 block text-sm font-semibold">Username<input value={username} onChange={(event) => setUsername(event.target.value)} required className="mt-2 h-11 w-full border border-[#bcc7c1] px-3" /></label>
          <label className="mt-4 block text-sm font-semibold">Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required className="mt-2 h-11 w-full border border-[#bcc7c1] px-3" /></label>
          {error && <p role="alert" className="mt-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
          <button type="submit" disabled={busy} className="mt-6 h-11 w-full bg-[#1f7252] text-sm font-bold text-white disabled:opacity-50">Sign in</button>
        </form>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-[#f3f5f2]">
      <header className="flex min-h-16 items-center justify-between border-b border-[#d9e0dc] bg-[#fbfcfa] px-4 sm:px-6">
        <div><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">MediStore</p><p className="font-bold">Licensing administration</p></div>
        <button type="button" onClick={handleLogout} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Sign out</button>
      </header>
      <nav className="flex gap-1 overflow-x-auto border-b border-[#d9e0dc] bg-white px-4 sm:px-6">
        {([["overview", "Overview"], ["customers", "Customers"], ["licences", "Licences"], ["devices", "Devices"], ["pending", "Pending"], ["history", "History"]] as const).map(([key, label]) => (
          <button type="button" key={key} onClick={() => selectTab(key)} className={`h-12 px-4 text-sm font-bold ${tab === key ? "border-b-2 border-[#1f7252] text-[#1f7252]" : "text-[#617068]"}`}>{label}</button>
        ))}
      </nav>
      <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}

        {tab === "overview" && overview && (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Object.entries(overview).filter(([key]) => typeof overview[key] === "number").map(([key, item]) => (
              <article key={key} className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">{key.replace(/_/g, " ")}</p><p className="mt-2 text-2xl font-bold">{String(item)}</p></article>
            ))}
          </div>
        )}

        {tab === "customers" && (
          <>
            <form onSubmit={createCustomer} className="mb-5 grid gap-3 border border-[#d9e0dc] bg-white p-4 md:grid-cols-[1fr_1fr_auto]">
              <input value={customerName} onChange={(event) => setCustomerName(event.target.value)} required placeholder="Customer name" className="h-11 border border-[#bcc7c1] px-3" />
              <input value={customerPhone} onChange={(event) => setCustomerPhone(event.target.value)} placeholder="Phone" className="h-11 border border-[#bcc7c1] px-3" />
              <button type="submit" disabled={busy} className="h-11 bg-[#1f7252] px-4 text-sm font-bold text-white">Add customer</button>
            </form>
            <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
              <table className="w-full text-left text-sm"><thead className="bg-[#eef2ef]"><tr><th className="p-3">Name</th><th className="p-3">Phone</th><th className="p-3">Licences</th><th className="p-3">Status</th></tr></thead><tbody>{customers.map((row) => <tr key={value(row, "id")} className="border-t border-[#d9e0dc]"><td className="p-3 font-bold">{value(row, "name")}</td><td className="p-3">{value(row, "phone")}</td><td className="p-3">{value(row, "licence_count")}</td><td className="p-3">{row.is_active ? "Active" : "Disabled"}</td></tr>)}</tbody></table>
            </div>
          </>
        )}

        {tab === "licences" && (
          <>
            <form onSubmit={createLicence} className="mb-5 grid gap-3 border border-[#d9e0dc] bg-white p-4 md:grid-cols-2 xl:grid-cols-[2fr_1fr_1fr_1fr_auto]">
              <label className="text-xs font-bold uppercase text-[#617068]">Customer
                <select value={licenceCustomerId} onChange={(event) => setLicenceCustomerId(event.target.value)} required className="mt-2 h-11 w-full border border-[#bcc7c1] bg-white px-3 text-sm font-normal text-[#17362b]">
                  <option value="">Select customer</option>
                  {customers.filter((customer) => customer.is_active).map((customer) => (
                    <option key={value(customer, "id")} value={value(customer, "id")}>{value(customer, "name")}</option>
                  ))}
                </select>
              </label>
              <label className="text-xs font-bold uppercase text-[#617068]">Expiry
                <input type="date" value={licenceExpiry} onChange={(event) => setLicenceExpiry(event.target.value)} required className="mt-2 h-11 w-full border border-[#bcc7c1] px-3 text-sm font-normal text-[#17362b]" />
              </label>
              <label className="text-xs font-bold uppercase text-[#617068]">Max devices
                <input type="number" min="1" max="100" value={maxDevices} onChange={(event) => setMaxDevices(event.target.value)} required className="mt-2 h-11 w-full border border-[#bcc7c1] px-3 text-sm font-normal text-[#17362b]" />
              </label>
              <label className="text-xs font-bold uppercase text-[#617068]">Grace days
                <input type="number" min="0" max="90" value={offlineGraceDays} onChange={(event) => setOfflineGraceDays(event.target.value)} required className="mt-2 h-11 w-full border border-[#bcc7c1] px-3 text-sm font-normal text-[#17362b]" />
              </label>
              <button type="submit" disabled={busy || !licenceCustomerId} className="h-11 self-end bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Add licence</button>
            </form>
            <div className="space-y-3">
            {licences.map((row) => (
              <article key={value(row, "id")} className="border border-[#d9e0dc] bg-white p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div><p className="font-bold">{value(row, "customer_name")}</p><p className="mt-1 font-mono text-xs text-[#617068]">{value(row, "id")}</p></div>
                  <p className="text-sm"><span className="font-bold">{value(row, "effective_status")}</span> · {value(row, "active_devices")}/{value(row, "max_devices")} devices</p>
                </div>
                <p className="mt-3 text-sm text-[#617068]">Expires {value(row, "expires_at")} · Key hint {value(row, "key_hint")}</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button type="button" onClick={() => void action(`/api/v1/admin/licences/${value(row, "id")}/renew`, "POST", { days: 30 })} className="h-9 border border-[#1f7252] px-3 text-xs font-bold text-[#1f7252]">Renew 30d</button>
                  <button type="button" onClick={() => void action(`/api/v1/admin/licences/${value(row, "id")}/suspend`)} className="h-9 border border-[#bcc7c1] px-3 text-xs font-bold">Suspend</button>
                  <button type="button" onClick={() => void action(`/api/v1/admin/licences/${value(row, "id")}/revoke`)} className="h-9 border border-[#a33a32] px-3 text-xs font-bold text-[#a33a32]">Revoke</button>
                  <button type="button" onClick={() => void action(`/api/v1/admin/licences/${value(row, "id")}/reactivate`)} className="h-9 border border-[#bcc7c1] px-3 text-xs font-bold">Reactivate</button>
                  <button type="button" onClick={async () => { const data = await api<ApiRecord>(`/api/v1/admin/licences/${value(row, "id")}/rotate-key`, { method: "POST" }); window.prompt("New activation key - copy it now", value(data, "activation_key")); await load("licences"); }} className="h-9 border border-[#bcc7c1] px-3 text-xs font-bold">Rotate key</button>
                </div>
              </article>
            ))}
            </div>
          </>
        )}

        {(tab === "devices" || tab === "pending") && (
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm"><thead className="bg-[#eef2ef]"><tr><th className="p-3">Computer</th><th className="p-3">Licence</th><th className="p-3">Status</th><th className="p-3">Last seen</th><th className="p-3">Actions</th></tr></thead><tbody>{(tab === "pending" ? pending : devices).map((row) => <tr key={value(row, "id")} className="border-t border-[#d9e0dc]"><td className="p-3 font-bold">{value(row, "display_name")}</td><td className="p-3">{value(row, "licence_customer_name")}</td><td className="p-3">{value(row, "status")}</td><td className="p-3">{value(row, "last_seen_at")}</td><td className="p-3"><div className="flex gap-2">{tab === "pending" ? <><button type="button" onClick={() => void action(`/api/v1/admin/devices/${value(row, "id")}/reject`)} className="h-8 border px-2 text-xs font-bold">Reject</button><button type="button" onClick={() => { const oldId = window.prompt("Old active device row ID"); if (oldId) void action(`/api/v1/admin/devices/${value(row, "id")}/approve-replacement`, "POST", { replace_device_id: oldId }); }} className="h-8 border border-[#1f7252] px-2 text-xs font-bold text-[#1f7252]">Approve replacement</button></> : <><button type="button" onClick={() => void action(`/api/v1/admin/devices/${value(row, "id")}/deactivate`)} className="h-8 border px-2 text-xs font-bold">Deactivate</button><button type="button" onClick={() => void action(`/api/v1/admin/devices/${value(row, "id")}/reactivate`)} className="h-8 border px-2 text-xs font-bold">Reactivate</button></>}</div></td></tr>)}</tbody></table>
          </div>
        )}

        {tab === "history" && (
          <div className="grid gap-5 xl:grid-cols-2">
            <section><h2 className="mb-3 font-bold">Licence events</h2><div className="space-y-2">{events.map((row) => <article key={value(row, "id")} className="border border-[#d9e0dc] bg-white p-3"><p className="text-sm font-bold">{value(row, "event_type")}</p><p className="mt-1 text-xs text-[#617068]">{value(row, "created_at")}</p></article>)}</div></section>
            <section><h2 className="mb-3 font-bold">Admin audit</h2><div className="space-y-2">{audit.map((row) => <article key={value(row, "id")} className="border border-[#d9e0dc] bg-white p-3"><p className="text-sm font-bold">{value(row, "action")}</p><p className="mt-1 text-xs text-[#617068]">{value(row, "admin_username")} · {value(row, "created_at")}</p></article>)}</div></section>
          </div>
        )}
      </section>
    </main>
  );
}

export default App;
