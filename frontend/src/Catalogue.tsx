import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  addPackUnit,
  adjustStock,
  createBatch,
  createManufacturer,
  createProduct,
  createSalt,
  duplicateCheck,
  listBatches,
  listLedger,
  listManufacturers,
  listProducts,
  listSalts,
  quarantineBatch,
  releaseBatch,
  updateBatch,
  updateProduct,
  type BatchOut,
  type LedgerOut,
  type ManufacturerOut,
  type ProductOut,
  type SaltOut,
} from "./api";

type Tab = "products" | "opening" | "stock" | "ledger";

export default function Catalogue({ token }: { token: string }) {
  const [tab, setTab] = useState<Tab>("products");
  const [products, setProducts] = useState<ProductOut[]>([]);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [ledger, setLedger] = useState<LedgerOut[]>([]);
  const [manufacturers, setManufacturers] = useState<ManufacturerOut[]>([]);
  const [salts, setSalts] = useState<SaltOut[]>([]);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showProductForm, setShowProductForm] = useState(false);

  const [productName, setProductName] = useState("");
  const [productType, setProductType] = useState<"medicine" | "other">("medicine");
  const [manufacturerId, setManufacturerId] = useState("");
  const [baseUnit, setBaseUnit] = useState("tablet");
  const [hsnCode, setHsnCode] = useState("");
  const [schedule, setSchedule] = useState("");
  const [gstRate, setGstRate] = useState("5");
  const [saltId, setSaltId] = useState("");
  const [saltStrength, setSaltStrength] = useState("");
  const [packName, setPackName] = useState("strip");
  const [packFactor, setPackFactor] = useState("10");
  const [packBarcode, setPackBarcode] = useState("");
  const [newManufacturer, setNewManufacturer] = useState("");
  const [newSalt, setNewSalt] = useState("");

  const [selectedProductId, setSelectedProductId] = useState("");
  const [batchNo, setBatchNo] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [mrpPaise, setMrpPaise] = useState("");
  const [costPaise, setCostPaise] = useState("");
  const [openingQty, setOpeningQty] = useState("");
  const [rack, setRack] = useState("");

  const [adjustBatchId, setAdjustBatchId] = useState("");
  const [adjustDelta, setAdjustDelta] = useState("");
  const [adjustReason, setAdjustReason] = useState("");
  const [adjustCode, setAdjustCode] = useState("count_difference");

  const loadProducts = () => listProducts(token, search).then(setProducts);
  const loadBatches = () => listBatches(token, search).then(setBatches);

  useEffect(() => {
    setError("");
    Promise.all([listManufacturers(token), listSalts(token), listProducts(token, search)])
      .then(([manufacturerRows, saltRows, productRows]) => {
        setManufacturers(manufacturerRows);
        setSalts(saltRows);
        setProducts(productRows);
      })
      .catch(handleError);
  }, [token]);

  useEffect(() => {
    setError("");
    if (tab === "products") loadProducts().catch(handleError);
    if (tab === "opening" || tab === "stock") loadBatches().catch(handleError);
    if (tab === "ledger") listLedger(token).then(setLedger).catch(handleError);
  }, [tab, search, token]);

  function handleError(caught: unknown) {
    setError(caught instanceof ApiError ? caught.detail : "Unable to load catalogue data");
  }

  const handleCreateManufacturer = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createManufacturer(token, newManufacturer.trim());
      setNewManufacturer("");
      setManufacturers(await listManufacturers(token));
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleCreateSaltForm = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createSalt(token, newSalt.trim());
      setNewSalt("");
      setSalts(await listSalts(token));
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleCreateProduct = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const duplicates = await duplicateCheck(token, productName.trim());
      if (duplicates.length > 0) {
        setError(`Possible duplicate: ${duplicates.map((item) => item.name).join(", ")}`);
        return;
      }
      await createProduct(token, {
        name: productName.trim(),
        product_type: productType,
        manufacturer_id: manufacturerId || null,
        base_unit: baseUnit.trim(),
        hsn_code: hsnCode.trim() || null,
        schedule: schedule || null,
        gst_rate_basis_points: Math.round(Number(gstRate) * 100),
        salts: saltId && saltStrength.trim() ? [{ salt_id: saltId, strength: saltStrength.trim() }] : [],
        pack_units: packName.trim() && Number(packFactor) > 0
          ? [{ name: packName.trim(), factor: Number(packFactor), barcode: packBarcode.trim() || null }]
          : [],
      });
      setProductName("");
      setHsnCode("");
      setSchedule("");
      setSaltId("");
      setSaltStrength("");
      setPackBarcode("");
      setShowProductForm(false);
      await loadProducts();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleCreateBatch = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createBatch(token, {
        product_id: selectedProductId,
        batch_no: batchNo.trim(),
        expiry_date: expiryDate,
        mrp_paise: Math.round(Number(mrpPaise) * 100),
        purchase_rate_paise: Math.round(Number(costPaise || "0") * 100),
        opening_qty_base: Number(openingQty),
        rack: rack.trim() || null,
      });
      setBatchNo("");
      setExpiryDate("");
      setMrpPaise("");
      setCostPaise("");
      setOpeningQty("");
      setRack("");
      await loadBatches();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const handleAdjustment = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await adjustStock(token, {
        batch_id: adjustBatchId,
        quantity_delta: Number(adjustDelta),
        reason: adjustReason.trim(),
        reason_code: adjustCode,
      });
      setAdjustDelta("");
      setAdjustReason("");
      await loadBatches();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const toggleActive = async (product: ProductOut) => {
    setBusy(true);
    setError("");
    try {
      await updateProduct(token, product.id, { is_active: !product.is_active });
      await loadProducts();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const toggleQuarantine = async (batch: BatchOut) => {
    const reason = batch.is_quarantined ? window.prompt("Release note") ?? "" : window.prompt("Quarantine reason");
    if (reason === null) return;
    setBusy(true);
    setError("");
    try {
      if (batch.is_quarantined) await releaseBatch(token, batch.id, reason);
      else if (reason) await quarantineBatch(token, batch.id, reason);
      await loadBatches();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  const updateSelectedBatch = async (batch: BatchOut, field: "rack" | "mrp", value: string) => {
    setBusy(true);
    setError("");
    try {
      await updateBatch(token, batch.id, field === "rack"
        ? { rack: value || null }
        : { mrp_paise: Math.round(Number(value) * 100) });
      await loadBatches();
    } catch (caught) { handleError(caught); } finally { setBusy(false); }
  };

  return (
    <section>
      <div className="mb-6 flex items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Catalogue and stock</p>
          <h1 className="mt-1 text-2xl font-semibold">Medicine master and opening stock</h1>
        </div>
        {tab === "products" && <button type="button" onClick={() => setShowProductForm((value) => !value)} className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white">{showProductForm ? "Close form" : "Add product"}</button>}
      </div>

      <div className="mb-5 flex border-b border-[#d9e0dc]">
        {([["products", "Products"], ["opening", "Opening stock"], ["stock", "Batches"], ["ledger", "Stock ledger"]] as const).map(([key, label]) => (
          <button key={key} type="button" onClick={() => setTab(key)} className={`h-11 border-b-2 px-4 text-sm font-bold ${tab === key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}>{label}</button>
        ))}
      </div>

      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}

      {tab === "products" && (
        <>
          {showProductForm && (
            <form onSubmit={handleCreateProduct} className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="grid gap-4 md:grid-cols-3">
                <label className="text-sm font-semibold">Product name<input value={productName} onChange={(event) => setProductName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
                <label className="text-sm font-semibold">Type<select value={productType} onChange={(event) => setProductType(event.target.value as "medicine" | "other")} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="medicine">Medicine</option><option value="other">Other</option></select></label>
                <label className="text-sm font-semibold">Manufacturer<select value={manufacturerId} onChange={(event) => setManufacturerId(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">None</option>{manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
                <label className="text-sm font-semibold">Base unit<input value={baseUnit} onChange={(event) => setBaseUnit(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
                <label className="text-sm font-semibold">HSN code<input value={hsnCode} onChange={(event) => setHsnCode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
                <label className="text-sm font-semibold">GST rate %<input type="number" min="0" step="0.01" value={gstRate} onChange={(event) => setGstRate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
                <label className="text-sm font-semibold">Schedule<select value={schedule} onChange={(event) => setSchedule(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">None</option><option value="H">H</option><option value="H1">H1</option><option value="X">X</option></select></label>
                <label className="text-sm font-semibold">Salt<select value={saltId} onChange={(event) => setSaltId(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">None</option>{salts.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
                <label className="text-sm font-semibold">Salt strength<input value={saltStrength} onChange={(event) => setSaltStrength(event.target.value)} disabled={!saltId} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3 disabled:bg-[#edf0ee]" /></label>
                <label className="text-sm font-semibold">Pack unit<input value={packName} onChange={(event) => setPackName(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
                <label className="text-sm font-semibold">Units per pack<input type="number" min="1" value={packFactor} onChange={(event) => setPackFactor(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
                <label className="text-sm font-semibold">Barcode<input value={packBarcode} onChange={(event) => setPackBarcode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
              </div>
              <button type="submit" disabled={busy} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Create product</button>
            </form>
          )}

          <div className="mb-4 grid gap-3 md:grid-cols-3">
            <form onSubmit={handleCreateManufacturer} className="flex gap-2"><input value={newManufacturer} onChange={(event) => setNewManufacturer(event.target.value)} placeholder="New manufacturer" required className="h-10 min-w-0 flex-1 border border-[#bcc7c1] bg-white px-3" /><button type="submit" disabled={busy} className="h-10 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Add</button></form>
            <form onSubmit={handleCreateSaltForm} className="flex gap-2"><input value={newSalt} onChange={(event) => setNewSalt(event.target.value)} placeholder="New salt" required className="h-10 min-w-0 flex-1 border border-[#bcc7c1] bg-white px-3" /><button type="submit" disabled={busy} className="h-10 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Add</button></form>
            <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search products" className="h-10 border border-[#bcc7c1] bg-white px-3" />
          </div>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Unit</th><th className="px-4 py-3">GST</th><th className="px-4 py-3">Schedule</th><th className="px-4 py-3">Status</th></tr></thead>
              <tbody>{products.map((product) => <tr key={product.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3"><div className="font-bold">{product.name}</div><div className="text-xs text-[#617068]">{product.manufacturer_name ?? "No manufacturer"}</div></td><td className="px-4 py-3">{product.base_unit}</td><td className="px-4 py-3">{product.gst_rate_basis_points / 100}%</td><td className="px-4 py-3">{product.schedule ?? "-"}</td><td className="px-4 py-3"><button type="button" disabled={busy} onClick={() => toggleActive(product)} className={product.is_active ? "font-bold text-[#1f7252]" : "font-bold text-[#a33a32]"}>{product.is_active ? "Active" : "Inactive"}</button></td></tr>)}</tbody>
            </table>
          </div>
        </>
      )}

      {tab === "opening" && (
        <form onSubmit={handleCreateBatch} className="max-w-4xl border border-[#d9e0dc] bg-white p-5">
          <div className="grid gap-4 md:grid-cols-3">
            <label className="text-sm font-semibold md:col-span-2">Product<select value={selectedProductId} onChange={(event) => setSelectedProductId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select product</option>{products.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
            <label className="text-sm font-semibold">Batch number<input value={batchNo} onChange={(event) => setBatchNo(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
            <label className="text-sm font-semibold">Expiry date<input type="date" value={expiryDate} onChange={(event) => setExpiryDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
            <label className="text-sm font-semibold">MRP (₹)<input type="number" min="0.01" step="0.01" value={mrpPaise} onChange={(event) => setMrpPaise(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
            <label className="text-sm font-semibold">Cost (₹)<input type="number" min="0" step="0.01" value={costPaise} onChange={(event) => setCostPaise(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
            <label className="text-sm font-semibold">Opening quantity (base units)<input type="number" min="0" value={openingQty} onChange={(event) => setOpeningQty(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
            <label className="text-sm font-semibold">Rack<input value={rack} onChange={(event) => setRack(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
          </div>
          <button type="submit" disabled={busy || !selectedProductId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Create opening batch</button>
        </form>
      )}

      {tab === "stock" && (
        <>
          <div className="mb-4"><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search batch or product" className="h-10 w-full max-w-sm border border-[#bcc7c1] bg-white px-3" /></div>
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Product / batch</th><th className="px-4 py-3">Expiry</th><th className="px-4 py-3">Stock</th><th className="px-4 py-3">MRP</th><th className="px-4 py-3">Rack</th><th className="px-4 py-3">Action</th></tr></thead>
            <tbody>{batches.map((batch) => <tr key={batch.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3"><div className="font-bold">{batch.product_name}</div><div className="text-xs text-[#617068]">{batch.batch_no}</div></td><td className="px-4 py-3">{batch.expiry_date}</td><td className="px-4 py-3"><span className="font-bold">{batch.qty_on_hand}</span>{batch.is_quarantined && <div className="text-xs text-[#a33a32]">Quarantined</div>}</td><td className="px-4 py-3"><input defaultValue={(batch.mrp_paise / 100).toFixed(2)} onBlur={(event) => updateSelectedBatch(batch, "mrp", event.target.value)} className="h-9 w-24 border border-[#bcc7c1] px-2" /></td><td className="px-4 py-3"><input defaultValue={batch.rack ?? ""} onBlur={(event) => updateSelectedBatch(batch, "rack", event.target.value)} className="h-9 w-24 border border-[#bcc7c1] px-2" /></td><td className="px-4 py-3"><button type="button" disabled={busy} onClick={() => toggleQuarantine(batch)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">{batch.is_quarantined ? "Release" : "Quarantine"}</button></td></tr>)}</tbody>
          </table></div>

          <form onSubmit={handleAdjustment} className="mt-5 max-w-4xl border border-[#d9e0dc] bg-white p-5"><h2 className="mb-4 font-bold">Stock adjustment</h2><div className="grid gap-4 md:grid-cols-4"><label className="text-sm font-semibold md:col-span-2">Batch<select value={adjustBatchId} onChange={(event) => setAdjustBatchId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="">Select batch</option>{batches.map((batch) => <option key={batch.id} value={batch.id}>{batch.product_name} - {batch.batch_no}</option>)}</select></label><label className="text-sm font-semibold">Quantity +/-<input type="number" value={adjustDelta} onChange={(event) => setAdjustDelta(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label><label className="text-sm font-semibold">Reason code<select value={adjustCode} onChange={(event) => setAdjustCode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="count_difference">Count difference</option><option value="damage">Damage</option><option value="breakage">Breakage</option><option value="expiry">Expiry</option><option value="other">Other</option></select></label><label className="text-sm font-semibold md:col-span-3">Reason<input value={adjustReason} onChange={(event) => setAdjustReason(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label></div><button type="submit" disabled={busy || !adjustBatchId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Post adjustment</button></form>
        </>
      )}

      {tab === "ledger" && (
        <div className="overflow-x-auto border border-[#d9e0dc] bg-white"><table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Time</th><th className="px-4 py-3">Product / batch</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Change</th><th className="px-4 py-3">Balance</th><th className="px-4 py-3">Reason</th></tr></thead><tbody>{ledger.map((entry) => <tr key={entry.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3">{new Date(entry.created_at).toLocaleString()}</td><td className="px-4 py-3"><div className="font-bold">{entry.product_name}</div><div className="text-xs text-[#617068]">{entry.batch_no}</div></td><td className="px-4 py-3">{entry.movement_type}</td><td className="px-4 py-3">{entry.quantity_delta > 0 ? "+" : ""}{entry.quantity_delta}</td><td className="px-4 py-3">{entry.balance_after}</td><td className="px-4 py-3">{entry.reason ?? "-"}</td></tr>)}</tbody></table></div>
      )}
    </section>
  );
}
