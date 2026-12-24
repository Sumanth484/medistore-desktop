import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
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
  updateManufacturer,
  updateProduct,
  updateSalt,
  type BatchOut,
  type LedgerOut,
  type ManufacturerOut,
  type ProductOut,
  type SaltOut,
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

type Tab = "products" | "opening" | "stock" | "ledger";

const referenceLabels: Record<string, string> = {
  sale_invoice: "Sale invoice",
  sale_return: "Sale return",
  purchase_invoice: "Purchase invoice",
  purchase_return: "Purchase return",
  stock_count: "Stock count",
};

export default function Catalogue({
  token,
  nav,
  onNavigate,
}: {
  token: string;
  nav?: ModuleNav | null;
  onNavigate?: NavigateFn;
}) {
  const [tab, setTab] = useState<Tab>("products");
  const [products, setProducts] = useState<ProductOut[]>([]);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [ledger, setLedger] = useState<LedgerOut[]>([]);
  const [manufacturers, setManufacturers] = useState<ManufacturerOut[]>([]);
  const [salts, setSalts] = useState<SaltOut[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showProductForm, setShowProductForm] = useState(false);

  const [productSearch, setProductSearch] = useState("");
  const [productStatus, setProductStatus] = useState("all");
  const [selectedProductId, setSelectedProductId] = useState("");
  const [batchSearch, setBatchSearch] = useState("");
  const [batchStatus, setBatchStatus] = useState("all");
  const [ledgerSearch, setLedgerSearch] = useState("");
  const [ledgerType, setLedgerType] = useState("all");
  const [ledgerFrom, setLedgerFrom] = useState("");
  const [ledgerTo, setLedgerTo] = useState("");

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

  const [selectedProductIdForBatch, setSelectedProductIdForBatch] = useState("");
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

  const loadProducts = () => listProducts(token, "", true).then(setProducts);
  const loadBatches = () => listBatches(token).then(setBatches);
  const loadReference = async () => {
    const [manufacturerRows, saltRows] = await Promise.all([
      listManufacturers(token, true),
      listSalts(token, true),
    ]);
    setManufacturers(manufacturerRows);
    setSalts(saltRows);
  };

  useEffect(() => {
    Promise.all([
      listManufacturers(token, true),
      listSalts(token, true),
      listProducts(token, "", true),
      listBatches(token),
      listLedger(token, 500),
    ])
      .then(([manufacturerRows, saltRows, productRows, batchRows, ledgerRows]) => {
        setManufacturers(manufacturerRows);
        setSalts(saltRows);
        setProducts(productRows);
        setBatches(batchRows);
        setLedger(ledgerRows);
      })
      .catch(handleError);
  }, [token]);

  useEffect(() => {
    if (!nav) return;
    const target = nav.target;
    if (target.tab === "products" || target.tab === "opening" || target.tab === "stock" || target.tab === "ledger") {
      setTab(target.tab);
    }
    if (target.search) {
      if (target.tab === "ledger") setLedgerSearch(target.search);
      else if (target.tab === "products") setProductSearch(target.search);
      else setBatchSearch(target.search);
    }
  }, [nav]);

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
      await loadReference();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateSaltForm = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createSalt(token, newSalt.trim());
      setNewSalt("");
      await loadReference();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const toggleManufacturer = async (item: ManufacturerOut) => {
    setBusy(true);
    setError("");
    try {
      await updateManufacturer(token, item.id, { is_active: !item.is_active });
      await loadReference();
      await loadProducts();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const toggleSalt = async (item: SaltOut) => {
    setBusy(true);
    setError("");
    try {
      await updateSalt(token, item.id, { is_active: !item.is_active });
      await loadReference();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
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
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateBatch = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createBatch(token, {
        product_id: selectedProductIdForBatch,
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
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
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
      await Promise.all([loadBatches(), listLedger(token, 500).then(setLedger)]);
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async (product: ProductOut) => {
    setBusy(true);
    setError("");
    try {
      await updateProduct(token, product.id, { is_active: !product.is_active });
      await loadProducts();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const toggleQuarantine = async (batch: BatchOut) => {
    const reason = batch.is_quarantined ? window.prompt("Release note") ?? "" : window.prompt("Quarantine reason");
    if (reason === null) return;
    setBusy(true);
    setError("");
    try {
      if (batch.is_quarantined) await releaseBatch(token, batch.id, reason);
      else if (reason) await quarantineBatch(token, batch.id, reason);
      await Promise.all([loadBatches(), listLedger(token, 500).then(setLedger)]);
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const updateSelectedBatch = async (batch: BatchOut, field: "rack" | "mrp", value: string) => {
    setBusy(true);
    setError("");
    try {
      await updateBatch(
        token,
        batch.id,
        field === "rack" ? { rack: value || null } : { mrp_paise: Math.round(Number(value) * 100) },
      );
      await loadBatches();
    } catch (caught) {
      handleError(caught);
    } finally {
      setBusy(false);
    }
  };

  const openProductLedger = (productName: string) => {
    setLedgerType("all");
    setLedgerFrom("");
    setLedgerTo("");
    setLedgerSearch(productName);
    setTab("ledger");
  };

  const openBatchLedger = (batchNoValue: string) => {
    setLedgerType("all");
    setLedgerFrom("");
    setLedgerTo("");
    setLedgerSearch(batchNoValue);
    setTab("ledger");
  };

  const selectedProduct = products.find((product) => product.id === selectedProductId) ?? null;
  const activeProducts = products.filter((product) => product.is_active);
  const today = new Date().toISOString().slice(0, 10);

  const filteredProducts = products.filter((product) => {
    if (productStatus === "active" && !product.is_active) return false;
    if (productStatus === "inactive" && product.is_active) return false;
    return matchesQuery(productSearch, [
      product.name,
      product.manufacturer_name,
      product.base_unit,
      product.hsn_code,
      product.schedule,
      ...product.salts.map((salt) => `${salt.salt_name} ${salt.strength}`),
      ...product.pack_units.map((pack) => `${pack.name} ${pack.barcode ?? ""}`),
    ]);
  });

  const filteredBatches = batches.filter((batch) => {
    if (batchStatus === "in_stock" && batch.qty_on_hand <= 0) return false;
    if (batchStatus === "zero" && batch.qty_on_hand > 0) return false;
    if (batchStatus === "quarantined" && !batch.is_quarantined) return false;
    if (batchStatus === "expired" && batch.expiry_date > today) return false;
    return matchesQuery(batchSearch, [
      batch.product_name,
      batch.batch_no,
      batch.rack,
      batch.expiry_date,
    ]);
  });

  const ledgerTypes = Array.from(new Set(ledger.map((entry) => entry.movement_type))).sort();
  const filteredLedger = ledger.filter((entry) => {
    if (ledgerType !== "all" && entry.movement_type !== ledgerType) return false;
    if (!inDateRange(entry.created_at, ledgerFrom, ledgerTo)) return false;
    return matchesQuery(ledgerSearch, [
      entry.product_name,
      entry.batch_no,
      entry.movement_type,
      entry.reason,
      entry.reference_type,
      entry.reference_id,
      entry.quantity_delta,
      entry.balance_after,
    ]);
  });

  const openReference = (entry: LedgerOut) => {
    if (!onNavigate || !entry.reference_id) return;
    if (entry.reference_type === "sale_invoice") {
      onNavigate("billing", { tab: "invoices", invoiceId: entry.reference_id });
    } else if (entry.reference_type === "purchase_invoice") {
      onNavigate("purchases", { tab: "history", invoiceId: entry.reference_id });
    } else if (entry.reference_type === "sale_return") {
      onNavigate("billing", { tab: "returns", search: entry.reason ?? "" });
    } else if (entry.reference_type === "purchase_return") {
      onNavigate("purchases", { tab: "returns", search: entry.reason ?? "" });
    } else if (entry.reference_type === "stock_count") {
      onNavigate("inventory");
    }
  };

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Catalogue and stock</p>
          <h1 className="mt-1 text-2xl font-semibold">Medicine master and opening stock</h1>
        </div>
        {tab === "products" && (
          <button
            type="button"
            onClick={() => setShowProductForm((value) => !value)}
            className="h-9 bg-[#1f7252] px-3 text-sm font-bold text-white"
          >
            {showProductForm ? "Close form" : "Add product"}
          </button>
        )}
      </div>

      <div className="mb-5 flex overflow-x-auto border-b border-[#d9e0dc]">
        {([
          ["products", "Products"],
          ["opening", "Opening stock"],
          ["stock", "Batches"],
          ["ledger", "Stock ledger"],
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

      {tab === "products" && (
        <>
          {showProductForm && (
            <form onSubmit={handleCreateProduct} className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="grid gap-4 md:grid-cols-3">
                <label className="text-sm font-semibold">Product name
                  <input value={productName} onChange={(event) => setProductName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">Type
                  <select value={productType} onChange={(event) => setProductType(event.target.value as "medicine" | "other")} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                    <option value="medicine">Medicine</option>
                    <option value="other">Other</option>
                  </select>
                </label>
                <label className="text-sm font-semibold">Manufacturer
                  <select value={manufacturerId} onChange={(event) => setManufacturerId(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                    <option value="">None</option>
                    {manufacturers.filter((item) => item.is_active).map((item) => (
                      <option key={item.id} value={item.id}>{item.name}</option>
                    ))}
                  </select>
                </label>
                <label className="text-sm font-semibold">Base unit
                  <input value={baseUnit} onChange={(event) => setBaseUnit(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">HSN code
                  <input value={hsnCode} onChange={(event) => setHsnCode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">GST rate %
                  <input type="number" min="0" step="0.01" value={gstRate} onChange={(event) => setGstRate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">Schedule
                  <select value={schedule} onChange={(event) => setSchedule(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                    <option value="">None</option>
                    <option value="H">H</option>
                    <option value="H1">H1</option>
                    <option value="X">X</option>
                  </select>
                </label>
                <label className="text-sm font-semibold">Salt
                  <select value={saltId} onChange={(event) => setSaltId(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                    <option value="">None</option>
                    {salts.filter((item) => item.is_active).map((item) => (
                      <option key={item.id} value={item.id}>{item.name}</option>
                    ))}
                  </select>
                </label>
                <label className="text-sm font-semibold">Salt strength
                  <input value={saltStrength} onChange={(event) => setSaltStrength(event.target.value)} disabled={!saltId} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3 disabled:bg-[#edf0ee]" />
                </label>
                <label className="text-sm font-semibold">Pack unit
                  <input value={packName} onChange={(event) => setPackName(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">Units per pack
                  <input type="number" min="1" value={packFactor} onChange={(event) => setPackFactor(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">Barcode
                  <input value={packBarcode} onChange={(event) => setPackBarcode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
              </div>
              <button type="submit" disabled={busy} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Create product</button>
            </form>
          )}

          <div className="mb-5 grid gap-4 md:grid-cols-2">
            <div className="border border-[#d9e0dc] bg-white p-4">
              <form onSubmit={handleCreateManufacturer} className="flex gap-2">
                <input value={newManufacturer} onChange={(event) => setNewManufacturer(event.target.value)} placeholder="New manufacturer" required className="h-10 min-w-0 flex-1 border border-[#bcc7c1] bg-white px-3" />
                <button type="submit" disabled={busy} className="h-10 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Add</button>
              </form>
              <ul className="mt-3 max-h-40 space-y-1 overflow-y-auto">
                {manufacturers.map((item) => (
                  <li key={item.id} className="flex items-center justify-between gap-2 border-t border-[#edf0ee] pt-1 text-sm">
                    <span className={item.is_active ? "" : "text-[#a33a32] line-through"}>{item.name}{item.is_active ? "" : " (disabled)"}</span>
                    <button type="button" disabled={busy} onClick={() => toggleManufacturer(item)} className="h-7 border border-[#bcc7c1] bg-white px-2 text-xs font-bold disabled:opacity-50">
                      {item.is_active ? "Disable" : "Enable"}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
            <div className="border border-[#d9e0dc] bg-white p-4">
              <form onSubmit={handleCreateSaltForm} className="flex gap-2">
                <input value={newSalt} onChange={(event) => setNewSalt(event.target.value)} placeholder="New salt" required className="h-10 min-w-0 flex-1 border border-[#bcc7c1] bg-white px-3" />
                <button type="submit" disabled={busy} className="h-10 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Add</button>
              </form>
              <ul className="mt-3 max-h-40 space-y-1 overflow-y-auto">
                {salts.map((item) => (
                  <li key={item.id} className="flex items-center justify-between gap-2 border-t border-[#edf0ee] pt-1 text-sm">
                    <span className={item.is_active ? "" : "text-[#a33a32] line-through"}>{item.name}{item.is_active ? "" : " (disabled)"}</span>
                    <button type="button" disabled={busy} onClick={() => toggleSalt(item)} className="h-7 border border-[#bcc7c1] bg-white px-2 text-xs font-bold disabled:opacity-50">
                      {item.is_active ? "Disable" : "Enable"}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          {selectedProduct && (
            <div className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#e7ece9] pb-3">
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Product details</p>
                  <h2 className="mt-1 text-xl font-bold">{selectedProduct.name}</h2>
                  <p className="text-sm text-[#617068]">{selectedProduct.manufacturer_name ?? "No manufacturer"} · {selectedProduct.product_type}</p>
                </div>
                <button type="button" onClick={() => setSelectedProductId("")} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Close details</button>
              </div>
              <div className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
                <p><span className="text-[#617068]">Base unit:</span> {selectedProduct.base_unit}</p>
                <p><span className="text-[#617068]">HSN:</span> {selectedProduct.hsn_code ?? "-"}</p>
                <p><span className="text-[#617068]">GST:</span> {selectedProduct.gst_rate_basis_points / 100}%</p>
                <p><span className="text-[#617068]">Schedule:</span> {selectedProduct.schedule ?? "-"}</p>
                <p><span className="text-[#617068]">Status:</span> {selectedProduct.is_active ? "Active" : "Disabled"}</p>
                <div className="flex flex-wrap gap-2 sm:col-span-3">
                  <button type="button" onClick={() => { setBatchSearch(selectedProduct.name); setBatchStatus("all"); setTab("stock"); }} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">View batches</button>
                  <button type="button" onClick={() => openProductLedger(selectedProduct.name)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Open stock ledger</button>
                  <button type="button" disabled={busy} onClick={() => toggleActive(selectedProduct)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold disabled:opacity-50">{selectedProduct.is_active ? "Disable product" : "Enable product"}</button>
                </div>
              </div>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Salts</p>
                  {selectedProduct.salts.length === 0 ? <p className="mt-2 text-sm text-[#617068]">No salts.</p> : selectedProduct.salts.map((item) => (
                    <p key={item.salt_id} className="mt-1 text-sm">{item.salt_name} · {item.strength}</p>
                  ))}
                </div>
                <div>
                  <p className="text-xs font-bold uppercase text-[#617068]">Pack units</p>
                  {selectedProduct.pack_units.length === 0 ? <p className="mt-2 text-sm text-[#617068]">No pack units.</p> : selectedProduct.pack_units.map((pack) => (
                    <p key={pack.id} className="mt-1 text-sm">{pack.name} · factor {pack.factor}{pack.barcode ? ` · barcode ${pack.barcode}` : ""}</p>
                  ))}
                </div>
              </div>
            </div>
          )}

          <FilterBar
            shown={filteredProducts.length}
            total={products.length}
            hasFilters={Boolean(productSearch || productStatus !== "all")}
            onReset={() => { setProductSearch(""); setProductStatus("all"); }}
          >
            <SearchInput value={productSearch} onChange={setProductSearch} placeholder="Search product, manufacturer, salt, HSN or barcode" />
            <SelectFilter
              label="Status"
              value={productStatus}
              onChange={setProductStatus}
              options={[["all", "All"], ["active", "Active"], ["inactive", "Disabled"]]}
            />
          </FilterBar>

          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">Unit</th>
                  <th className="px-4 py-3">GST</th>
                  <th className="px-4 py-3">Schedule</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredProducts.length === 0 ? (
                  <EmptyRow colSpan={6} text="No products match these filters." />
                ) : filteredProducts.map((product) => (
                  <tr key={product.id} className="border-t border-[#e7ece9]">
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => setSelectedProductId(product.id)} className="text-left">
                        <span className="font-bold text-[#17362b] underline-offset-2 hover:underline">{product.name}</span>
                        <span className="block text-xs text-[#617068]">{product.manufacturer_name ?? "No manufacturer"}</span>
                      </button>
                    </td>
                    <td className="px-4 py-3">{product.base_unit}</td>
                    <td className="px-4 py-3">{product.gst_rate_basis_points / 100}%</td>
                    <td className="px-4 py-3">{product.schedule ?? "-"}</td>
                    <td className="px-4 py-3">
                      <span className={product.is_active ? "font-semibold text-[#1f7252]" : "font-semibold text-[#a33a32]"}>{product.is_active ? "Active" : "Disabled"}</span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-2">
                        <button type="button" onClick={() => setSelectedProductId(product.id)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">Details</button>
                        <button type="button" disabled={busy} onClick={() => toggleActive(product)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold disabled:opacity-50">
                          {product.is_active ? "Disable" : "Enable"}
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

      {tab === "opening" && (
        <form onSubmit={handleCreateBatch} className="max-w-4xl border border-[#d9e0dc] bg-white p-5">
          <div className="grid gap-4 md:grid-cols-3">
            <label className="text-sm font-semibold md:col-span-2">Product
              <select value={selectedProductIdForBatch} onChange={(event) => setSelectedProductIdForBatch(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                <option value="">Select product</option>
                {activeProducts.map((product) => (
                  <option key={product.id} value={product.id}>{product.name}</option>
                ))}
              </select>
            </label>
            <label className="text-sm font-semibold">Batch number
              <input value={batchNo} onChange={(event) => setBatchNo(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="text-sm font-semibold">Expiry date
              <input type="date" value={expiryDate} onChange={(event) => setExpiryDate(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="text-sm font-semibold">MRP (₹)
              <input type="number" min="0.01" step="0.01" value={mrpPaise} onChange={(event) => setMrpPaise(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="text-sm font-semibold">Cost (₹)
              <input type="number" min="0" step="0.01" value={costPaise} onChange={(event) => setCostPaise(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="text-sm font-semibold">Opening quantity (base units)
              <input type="number" min="0" value={openingQty} onChange={(event) => setOpeningQty(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
            <label className="text-sm font-semibold">Rack
              <input value={rack} onChange={(event) => setRack(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
            </label>
          </div>
          <button type="submit" disabled={busy || !selectedProductIdForBatch} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Create opening batch</button>
        </form>
      )}

      {tab === "stock" && (
        <>
          <FilterBar
            shown={filteredBatches.length}
            total={batches.length}
            hasFilters={Boolean(batchSearch || batchStatus !== "all")}
            onReset={() => { setBatchSearch(""); setBatchStatus("all"); }}
          >
            <SearchInput value={batchSearch} onChange={setBatchSearch} placeholder="Search batch, product, rack or expiry" />
            <SelectFilter
              label="Stock"
              value={batchStatus}
              onChange={setBatchStatus}
              options={[
                ["all", "All"],
                ["in_stock", "In stock"],
                ["zero", "Zero stock"],
                ["quarantined", "Quarantined"],
                ["expired", "Expired"],
              ]}
            />
          </FilterBar>
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Product / batch</th>
                  <th className="px-4 py-3">Expiry</th>
                  <th className="px-4 py-3">Stock</th>
                  <th className="px-4 py-3">MRP</th>
                  <th className="px-4 py-3">Rack</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredBatches.length === 0 ? (
                  <EmptyRow colSpan={6} text="No batches match these filters." />
                ) : filteredBatches.map((batch) => (
                  <tr key={batch.id} className="border-t border-[#e7ece9]">
                    <td className="px-4 py-3">
                      <div className="font-bold">{batch.product_name}</div>
                      <div className="text-xs text-[#617068]">{batch.batch_no}</div>
                    </td>
                    <td className="px-4 py-3">{batch.expiry_date}</td>
                    <td className="px-4 py-3">
                      <span className="font-bold">{batch.qty_on_hand}</span>
                      {batch.is_quarantined && <div className="text-xs text-[#a33a32]">Quarantined</div>}
                    </td>
                    <td className="px-4 py-3">
                      <input defaultValue={(batch.mrp_paise / 100).toFixed(2)} onBlur={(event) => updateSelectedBatch(batch, "mrp", event.target.value)} className="h-9 w-24 border border-[#bcc7c1] px-2" />
                    </td>
                    <td className="px-4 py-3">
                      <input defaultValue={batch.rack ?? ""} onBlur={(event) => updateSelectedBatch(batch, "rack", event.target.value)} className="h-9 w-24 border border-[#bcc7c1] px-2" />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-2">
                        <button type="button" disabled={busy} onClick={() => toggleQuarantine(batch)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">{batch.is_quarantined ? "Release" : "Quarantine"}</button>
                        <button type="button" onClick={() => openBatchLedger(batch.batch_no)} className="h-9 border border-[#bcc7c1] bg-white px-3 text-xs font-bold">Ledger</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <form onSubmit={handleAdjustment} className="mt-5 max-w-4xl border border-[#d9e0dc] bg-white p-5">
            <h2 className="mb-4 font-bold">Stock adjustment</h2>
            <div className="grid gap-4 md:grid-cols-4">
              <label className="text-sm font-semibold md:col-span-2">Batch
                <select value={adjustBatchId} onChange={(event) => setAdjustBatchId(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                  <option value="">Select batch</option>
                  {batches.map((batch) => (
                    <option key={batch.id} value={batch.id}>{batch.product_name} - {batch.batch_no}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">Quantity +/-
                <input type="number" value={adjustDelta} onChange={(event) => setAdjustDelta(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
              <label className="text-sm font-semibold">Reason code
                <select value={adjustCode} onChange={(event) => setAdjustCode(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                  <option value="count_correction">Count correction</option>
                  <option value="damage">Damage</option>
                  <option value="expiry_writeoff">Expiry write-off</option>
                  <option value="theft">Theft</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <label className="text-sm font-semibold md:col-span-3">Reason
                <input value={adjustReason} onChange={(event) => setAdjustReason(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
              </label>
            </div>
            <button type="submit" disabled={busy || !adjustBatchId} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Post adjustment</button>
          </form>
        </>
      )}

      {tab === "ledger" && (
        <>
          <FilterBar
            shown={filteredLedger.length}
            total={ledger.length}
            hasFilters={Boolean(ledgerSearch || ledgerType !== "all" || ledgerFrom || ledgerTo)}
            onReset={() => { setLedgerSearch(""); setLedgerType("all"); setLedgerFrom(""); setLedgerTo(""); }}
          >
            <SearchInput value={ledgerSearch} onChange={setLedgerSearch} placeholder="Search product, batch, type, reason or reference" />
            <SelectFilter
              label="Movement"
              value={ledgerType}
              onChange={setLedgerType}
              options={[["all", "All"], ...ledgerTypes.map((type) => [type, type] as [string, string])]}
            />
            <DateRangeFilter from={ledgerFrom} to={ledgerTo} onFrom={setLedgerFrom} onTo={setLedgerTo} />
          </FilterBar>
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
                <tr>
                  <th className="px-4 py-3">Time</th>
                  <th className="px-4 py-3">Product / batch</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Change</th>
                  <th className="px-4 py-3">Balance</th>
                  <th className="px-4 py-3">Reason</th>
                  <th className="px-4 py-3">Reference</th>
                </tr>
              </thead>
              <tbody>
                {filteredLedger.length === 0 ? (
                  <EmptyRow colSpan={7} text="No stock ledger entries match these filters." />
                ) : filteredLedger.map((entry) => (
                  <tr key={entry.id} className="border-t border-[#e7ece9]">
                    <td className="px-4 py-3">{new Date(entry.created_at).toLocaleString()}</td>
                    <td className="px-4 py-3">
                      <div className="font-bold">{entry.product_name}</div>
                      <div className="text-xs text-[#617068]">{entry.batch_no}</div>
                    </td>
                    <td className="px-4 py-3">{entry.movement_type}</td>
                    <td className="px-4 py-3">{entry.quantity_delta > 0 ? "+" : ""}{entry.quantity_delta}</td>
                    <td className="px-4 py-3">{entry.balance_after}</td>
                    <td className="px-4 py-3">{entry.reason ?? "-"}</td>
                    <td className="px-4 py-3">
                      {entry.reference_type && entry.reference_id && onNavigate ? (
                        <button type="button" onClick={() => openReference(entry)} className="text-left text-xs font-bold text-[#1f7252] underline-offset-2 hover:underline">
                          {referenceLabels[entry.reference_type] ?? entry.reference_type}
                        </button>
                      ) : (
                        <span className="text-xs text-[#617068]">{entry.reference_type ? referenceLabels[entry.reference_type] ?? entry.reference_type : "-"}</span>
                      )}
                    </td>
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
