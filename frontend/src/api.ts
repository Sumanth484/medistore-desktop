export type UserInfo = {
  id: string;
  username: string;
  full_name: string;
  role: string;
  permissions: string[];
  must_change_password: boolean;
};

export type LoginResponse = {
  token: string;
  expires_at: string;
  user: UserInfo;
};

export type UserOut = {
  id: string;
  username: string;
  full_name: string;
  role: string;
  is_active: boolean;
  must_change_password: boolean;
  failed_login_count: number;
  locked_until: string | null;
  last_login_at: string | null;
  created_at: string;
};

export type RoleOut = {
  id: string;
  name: string;
  description: string;
  is_system: boolean;
  permissions: string[];
};

export type AuditEntryOut = {
  seq: number;
  id: string;
  created_at: string;
  username: string | null;
  action: string;
  entity_type: string | null;
  summary: string;
  detail: string | null;
};

export type AuditVerifyResponse = {
  valid: boolean;
  entries: number;
  broken_at_seq: number | null;
  head_hash: string;
};

export type ManufacturerOut = { id: string; name: string; is_active: boolean };
export type SaltOut = { id: string; name: string; is_active: boolean };
export type PackUnitOut = { id: string; product_id: string; name: string; factor: number; barcode: string | null };
export type ProductSaltOut = { salt_id: string; salt_name: string; strength: string };
export type ProductOut = {
  id: string;
  name: string;
  product_type: "medicine" | "other";
  manufacturer_id: string | null;
  manufacturer_name: string | null;
  base_unit: string;
  hsn_code: string | null;
  schedule: string | null;
  gst_rate_basis_points: number;
  is_active: boolean;
  salts: ProductSaltOut[];
  pack_units: PackUnitOut[];
};
export type DuplicateProductOut = { id: string; name: string; manufacturer_name: string | null; is_active: boolean };
export type BatchOut = {
  id: string;
  product_id: string;
  product_name: string;
  batch_no: string;
  expiry_date: string;
  mrp_paise: number;
  purchase_rate_paise: number;
  qty_on_hand: number;
  rack: string | null;
  is_quarantined: boolean;
  quarantine_reason: string | null;
  quarantined_at: string | null;
};
export type LedgerOut = {
  id: string;
  product_id: string;
  product_name: string;
  batch_id: string;
  batch_no: string;
  movement_type: string;
  quantity_delta: number;
  balance_after: number;
  reference_type: string | null;
  reference_id: string | null;
  reason: string | null;
  created_at: string;
};

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const apiPrefix = import.meta.env.DEV ? "/api" : "";
  const response = await fetch(`${apiPrefix}${path}`, { ...options, headers });
  if (response.status === 204) return undefined as T;

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    let detail = "Request failed";
    if (typeof body?.detail === "string") detail = body.detail;
    else if (Array.isArray(body?.detail)) {
      const parts = body.detail.map((item: { msg?: string }) => item?.msg ?? "").filter(Boolean);
      if (parts.length) detail = parts.join(" ");
    }
    throw new ApiError(response.status, detail);
  }
  return body as T;
}

export function login(username: string, password: string) {
  return request<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function getCurrentUser(token: string) {
  return request<UserInfo>("/auth/me", {}, token);
}

export function unlock(token: string, password: string) {
  return request<UserInfo>("/auth/unlock", {
    method: "POST",
    body: JSON.stringify({ password }),
  }, token);
}

export function logout(token: string) {
  return request<void>("/auth/logout", { method: "POST" }, token);
}

export function changePassword(token: string, currentPassword: string, newPassword: string) {
  return request<UserInfo>("/auth/change-password", {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  }, token);
}

export function setupOwner(username: string, fullName: string, password: string) {
  return request<UserOut>("/setup/owner", {
    method: "POST",
    body: JSON.stringify({ username, full_name: fullName, password }),
  });
}

export function listUsers(token: string) {
  return request<UserOut[]>("/users", {}, token);
}

export function createUser(
  token: string,
  username: string,
  fullName: string,
  password: string,
  role: string,
  mustChangePassword: boolean,
) {
  return request<UserOut>("/users", {
    method: "POST",
    body: JSON.stringify({
      username,
      full_name: fullName,
      password,
      role,
      must_change_password: mustChangePassword,
    }),
  }, token);
}

export function updateUser(
  token: string,
  userId: string,
  changes: { full_name?: string; role?: string; is_active?: boolean },
) {
  return request<UserOut>(`/users/${userId}`, {
    method: "PATCH",
    body: JSON.stringify(changes),
  }, token);
}

export function resetPassword(token: string, userId: string, newPassword: string) {
  return request<UserOut>(`/users/${userId}/reset-password`, {
    method: "POST",
    body: JSON.stringify({ new_password: newPassword }),
  }, token);
}

export function unlockUser(token: string, userId: string) {
  return request<UserOut>(`/users/${userId}/unlock`, { method: "POST" }, token);
}

export function listRoles(token: string) {
  return request<RoleOut[]>("/roles", {}, token);
}

export function updateRolePermissions(token: string, roleId: string, permissions: string[]) {
  return request<RoleOut>(`/roles/${roleId}/permissions`, {
    method: "PUT",
    body: JSON.stringify({ permissions }),
  }, token);
}

export function listAudit(token: string, limit = 50) {
  return request<AuditEntryOut[]>(`/audit?limit=${limit}`, {}, token);
}

export function verifyAudit(token: string) {
  return request<AuditVerifyResponse>("/audit/verify", {}, token);
}

export function listManufacturers(token: string, includeInactive = false) {
  const query = includeInactive ? "?include_inactive=true" : "";
  return request<ManufacturerOut[]>(`/catalogue/manufacturers${query}`, {}, token);
}
export function createManufacturer(token: string, name: string) {
  return request<ManufacturerOut>("/catalogue/manufacturers", { method: "POST", body: JSON.stringify({ name }) }, token);
}
export function updateManufacturer(token: string, manufacturerId: string, payload: Partial<{ name: string; is_active: boolean }>) {
  return request<ManufacturerOut>(`/catalogue/manufacturers/${manufacturerId}`, { method: "PATCH", body: JSON.stringify(payload) }, token);
}
export function listSalts(token: string, includeInactive = false) {
  const query = includeInactive ? "?include_inactive=true" : "";
  return request<SaltOut[]>(`/catalogue/salts${query}`, {}, token);
}
export function createSalt(token: string, name: string) {
  return request<SaltOut>("/catalogue/salts", { method: "POST", body: JSON.stringify({ name }) }, token);
}
export function updateSalt(token: string, saltId: string, payload: Partial<{ name: string; is_active: boolean }>) {
  return request<SaltOut>(`/catalogue/salts/${saltId}`, { method: "PATCH", body: JSON.stringify(payload) }, token);
}
export function listProducts(token: string, search = "", includeInactive = false) {
  const query = queryString({ search, include_inactive: includeInactive ? "true" : undefined });
  return request<ProductOut[]>(`/catalogue/products${query}`, {}, token);
}
export function duplicateCheck(token: string, name: string) {
  return request<DuplicateProductOut[]>(`/catalogue/products/duplicate-check?name=${encodeURIComponent(name)}`, {}, token);
}
export function createProduct(token: string, payload: {
  name: string;
  product_type: "medicine" | "other";
  manufacturer_id: string | null;
  base_unit: string;
  hsn_code: string | null;
  schedule: string | null;
  gst_rate_basis_points: number;
  salts: { salt_id: string; strength: string }[];
  pack_units: { name: string; factor: number; barcode: string | null }[];
}) {
  return request<ProductOut>("/catalogue/products", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function updateProduct(token: string, productId: string, payload: Partial<{
  name: string;
  manufacturer_id: string | null;
  base_unit: string;
  hsn_code: string | null;
  schedule: string | null;
  gst_rate_basis_points: number;
  is_active: boolean;
  salts: { salt_id: string; strength: string }[];
}>) {
  return request<ProductOut>(`/catalogue/products/${productId}`, { method: "PATCH", body: JSON.stringify(payload) }, token);
}
export function addPackUnit(token: string, productId: string, payload: { name: string; factor: number; barcode: string | null }) {
  return request<PackUnitOut>(`/catalogue/products/${productId}/pack-units`, { method: "POST", body: JSON.stringify(payload) }, token);
}
export function listBatches(token: string, search = "") {
  const query = search ? `?search=${encodeURIComponent(search)}&in_stock_only=false` : "";
  return request<BatchOut[]>(`/stock/batches${query}`, {}, token);
}
export function createBatch(token: string, payload: {
  product_id: string;
  batch_no: string;
  expiry_date: string;
  mrp_paise: number;
  purchase_rate_paise: number;
  opening_qty_base: number;
  rack: string | null;
}) {
  return request<BatchOut>("/stock/batches", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function updateBatch(token: string, batchId: string, payload: { mrp_paise?: number; purchase_rate_paise?: number; rack?: string | null }) {
  return request<BatchOut>(`/stock/batches/${batchId}`, { method: "PATCH", body: JSON.stringify(payload) }, token);
}
export function adjustStock(token: string, payload: { batch_id: string; quantity_delta: number; reason: string; reason_code: string }) {
  return request<LedgerOut>("/stock/adjustments", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function quarantineBatch(token: string, batchId: string, reason: string) {
  return request<BatchOut>(`/stock/batches/${batchId}/quarantine`, { method: "POST", body: JSON.stringify({ reason }) }, token);
}
export function releaseBatch(token: string, batchId: string, note: string) {
  return request<BatchOut>(`/stock/batches/${batchId}/release`, { method: "POST", body: JSON.stringify({ note }) }, token);
}
export function listLedger(token: string, limit = 500) {
  return request<LedgerOut[]>(`/stock/ledger?limit=${limit}`, {}, token);
}

export type SupplierOut = { id: string; name: string; phone: string | null; gstin: string | null; address: string | null; is_active: boolean; balance_paise: number };
export type PurchaseInvoiceLineOut = { id: string; product_id: string; product_name: string; batch_id: string; batch_no: string; expiry_date: string; quantity_base: number; free_qty_base: number; purchase_rate_paise: number; gst_rate_basis_points: number; line_total_paise: number; tax_amount_paise: number; total_paise: number; effective_cost_paise: number };
export type PurchaseInvoiceOut = { id: string; invoice_no: string; supplier_id: string; supplier_name: string; supplier_invoice_no: string; invoice_date: string; subtotal_paise: number; tax_paise: number; total_paise: number; lines: PurchaseInvoiceLineOut[] };
export type SupplierPaymentOut = { id: string; supplier_id: string; amount_paise: number; paid_on: string; mode: string; reference: string | null; note: string | null };
export type SupplierAgeingOut = { supplier_id: string; supplier_name: string; outstanding_paise: number; current_paise: number; days_31_60_paise: number; days_61_90_paise: number; over_90_paise: number; as_of: string };
export type PurchaseReturnLineOut = { id: string; invoice_line_id: string; product_id: string; product_name: string; batch_id: string; quantity_base: number; line_total_paise: number; tax_amount_paise: number; total_paise: number };
export type PurchaseReturnOut = { id: string; debit_note_no: string; supplier_id: string; supplier_name: string; invoice_id: string; return_date: string; total_paise: number; reason: string; lines: PurchaseReturnLineOut[] };

export function listSuppliers(token: string, search = "", includeInactive = false) {
  const query = queryString({ search, include_inactive: includeInactive ? "true" : undefined });
  return request<SupplierOut[]>(`/suppliers${query}`, {}, token);
}
export function createSupplier(token: string, payload: { name: string; phone: string | null; gstin: string | null; address: string | null }) {
  return request<SupplierOut>("/suppliers", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function updateSupplier(token: string, supplierId: string, payload: Partial<{ name: string; phone: string | null; gstin: string | null; address: string | null; is_active: boolean }>) {
  return request<SupplierOut>(`/suppliers/${supplierId}`, { method: "PATCH", body: JSON.stringify(payload) }, token);
}
export function listPurchaseInvoices(token: string, filters: { supplier_id?: string; from_date?: string; to_date?: string } = {}) {
  return request<PurchaseInvoiceOut[]>(`/purchases/invoices${queryString(filters)}`, {}, token);
}
export function postPurchaseInvoice(token: string, payload: { supplier_id: string; supplier_invoice_no: string; invoice_date: string; lines: { product_id: string; batch_no: string; expiry_date: string; mrp_paise: number; quantity_base: number; free_qty_base: number; purchase_rate_paise: number; gst_rate_basis_points: number }[] }) {
  return request<PurchaseInvoiceOut>("/purchases/invoices", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function listPurchaseReturns(token: string, supplierId?: string) {
  return request<PurchaseReturnOut[]>(`/purchases/returns${queryString({ supplier_id: supplierId })}`, {}, token);
}
export function postPurchaseReturn(token: string, payload: { invoice_id: string; return_date: string; reason: string; lines: { invoice_line_id: string; quantity_base: number }[] }) {
  return request<PurchaseReturnOut>("/purchases/returns", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function recordSupplierPayment(token: string, supplierId: string, payload: { amount_paise: number; paid_on: string; mode: string; reference: string | null; note: string | null }) {
  return request<SupplierPaymentOut>(`/suppliers/${supplierId}/payments`, { method: "POST", body: JSON.stringify(payload) }, token);
}
export function listSupplierPayments(token: string, supplierId: string) {
  return request<SupplierPaymentOut[]>(`/suppliers/${supplierId}/payments`, {}, token);
}
export function supplierDues(token: string) {
  return request<SupplierAgeingOut[]>("/purchases/dues", {}, token);
}

export type SaleLineOut = { id: string; product_id: string; product_name: string; batch_id: string; batch_no: string; expiry_date: string; schedule: string | null; hsn_code: string | null; quantity_base: number; mrp_paise: number; unit_price_paise: number; discount_paise: number; gst_rate_basis_points: number; gross_paise: number; taxable_paise: number; tax_paise: number; cgst_paise: number; sgst_paise: number; igst_paise: number; total_paise: number; batch_override_reason: string | null };
export type SalePaymentOut = { id: string; mode: string; amount_paise: number; reference: string | null };
export type SaleInvoiceOut = { id: string; invoice_no: string | null; financial_year: string | null; status: string; request_key: string; customer_id: string | null; sale_date: string; customer_name: string | null; customer_phone: string | null; customer_state: string | null; prescriber_name: string | null; prescriber_reg_no: string | null; prescription_ref: string | null; inter_state: boolean; gross_paise: number; discount_paise: number; taxable_paise: number; tax_paise: number; cgst_paise: number; sgst_paise: number; igst_paise: number; total_paise: number; paid_paise: number; supervisor_username: string | null; finalised_at: string | null; lines: SaleLineOut[]; payments: SalePaymentOut[] };
export type H1RegisterRowOut = { invoice_id: string; invoice_no: string; sale_date: string; product_name: string; batch_no: string; expiry_date: string; quantity_base: number; patient_name: string | null; prescriber_name: string | null; prescriber_reg_no: string | null };
export type SaleReturnOut = { id: string; credit_note_no: string; invoice_id: string; invoice_no: string; return_date: string; reason: string; refund_mode: string; refund_reference: string | null; total_paise: number; lines: { id: string; invoice_line_id: string; product_id: string; product_name: string; batch_id: string; batch_no: string; quantity_base: number; restock: boolean; gst_rate_basis_points: number; taxable_paise: number; tax_paise: number; cgst_paise: number; sgst_paise: number; igst_paise: number; total_paise: number }[] };
export type CustomerOut = { id: string; name: string; phone: string; credit_limit_paise: number; balance_paise: number; available_credit_paise: number; is_active: boolean };
export type CustomerLedgerOut = { id: string; customer_id: string; entry_type: string; entry_date: string; amount_paise: number; balance_after: number; reference_type: string | null; reference_id: string | null; note: string | null; created_at: string };
export type CustomerAgeingOut = { customer_id: string; customer_name: string; phone: string; outstanding_paise: number; current_paise: number; days_31_60_paise: number; days_61_90_paise: number; over_90_paise: number; as_of: string };

export type SaleLineInput = { product_id: string; batch_id: string | null; quantity_base: number; unit_price_paise: number; discount_paise: number; batch_override_reason: string | null };
export type SalePaymentInput = { mode: string; amount_paise: number; reference: string | null };

export function listBatchesForProduct(token: string, productId: string) {
  return request<BatchOut[]>(`/stock/batches?product_id=${encodeURIComponent(productId)}&in_stock_only=true`, {}, token);
}
export function createSaleInvoice(token: string, payload: { sale_date: string | null; customer_id: string | null; customer_name: string | null; customer_phone: string | null; customer_state: string | null; prescriber_name: string | null; prescriber_reg_no: string | null; prescription_ref: string | null; lines: SaleLineInput[]; payments: SalePaymentInput[]; request_key: string; supervisor_username: string | null; supervisor_password: string | null }) {
  return request<SaleInvoiceOut>("/sales/invoices", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function listSaleInvoices(token: string) {
  return request<SaleInvoiceOut[]>("/sales/invoices", {}, token);
}
export function getSaleInvoice(token: string, invoiceId: string) {
  return request<SaleInvoiceOut>(`/sales/invoices/${invoiceId}`, {}, token);
}
export function createHeldBill(token: string, payload: { sale_date: string | null; customer_id: string | null; customer_name: string | null; customer_phone: string | null; customer_state: string | null; prescriber_name: string | null; prescriber_reg_no: string | null; prescription_ref: string | null; lines: SaleLineInput[]; request_key: string }) {
  return request<SaleInvoiceOut>("/sales/held-bills", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function listHeldBills(token: string) {
  return request<SaleInvoiceOut[]>("/sales/held-bills", {}, token);
}
export function finaliseHeldBill(token: string, billId: string, payload: { payments: SalePaymentInput[]; supervisor_username: string | null; supervisor_password: string | null }) {
  return request<SaleInvoiceOut>(`/sales/held-bills/${billId}/finalise`, { method: "POST", body: JSON.stringify(payload) }, token);
}
export function discardHeldBill(token: string, billId: string) {
  return request<void>(`/sales/held-bills/${billId}`, { method: "DELETE" }, token);
}
export function listH1Register(token: string) {
  return request<H1RegisterRowOut[]>("/sales/h1-register", {}, token);
}
export function postSaleReturn(token: string, payload: { request_key: string; invoice_id: string; return_date: string | null; reason: string; refund_mode: string; refund_reference: string | null; lines: { invoice_line_id: string; quantity_base: number; restock: boolean }[] }) {
  return request<SaleReturnOut>("/sales/returns", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function listSaleReturns(token: string) {
  return request<SaleReturnOut[]>("/sales/returns", {}, token);
}
export function listCustomers(token: string, search = "", includeInactive = false) {
  const query = queryString({ search, include_inactive: includeInactive ? "true" : undefined });
  return request<CustomerOut[]>(`/customers${query}`, {}, token);
}
export type CustomerPaymentOut = { id: string; customer_id: string; amount_paise: number; received_on: string; mode: string; reference: string | null; note: string | null };
export function listCustomerPayments(token: string, customerId: string) {
  return request<CustomerPaymentOut[]>(`/customers/${customerId}/payments`, {}, token);
}
export function createCustomer(token: string, payload: { name: string; phone: string; credit_limit_paise: number }) {
  return request<CustomerOut>("/customers", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function updateCustomer(token: string, customerId: string, payload: Partial<{ name: string; phone: string; credit_limit_paise: number; is_active: boolean }>) {
  return request<CustomerOut>(`/customers/${customerId}`, { method: "PATCH", body: JSON.stringify(payload) }, token);
}
export function recordCustomerPayment(token: string, customerId: string, payload: { amount_paise: number; received_on: string; mode: string; reference: string | null; note: string | null }) {
  return request<{ id: string }>(`/customers/${customerId}/payments`, { method: "POST", body: JSON.stringify(payload) }, token);
}
export function customerLedger(token: string, customerId: string) {
  return request<CustomerLedgerOut[]>(`/customers/${customerId}/ledger`, {}, token);
}
export function customerAgeing(token: string) {
  return request<CustomerAgeingOut[]>("/customers/ageing", {}, token);
}

export type CashShiftOut = { id: string; counter_name: string; status: string; opening_float_paise: number; opened_by: string | null; opened_by_username: string | null; opened_at: string; closed_by: string | null; closed_by_username: string | null; closed_at: string | null; cash_sales_paise: number; cash_refunds_paise: number; expenses_paise: number; withdrawals_paise: number; expected_cash_paise: number | null; counted_cash_paise: number | null; difference_paise: number | null; closing_note: string | null };
export type CashMovementOut = { id: string; shift_id: string; movement_type: string; amount_paise: number; happened_at: string; reason: string; reference: string | null };

export function listCashShifts(token: string) { return request<CashShiftOut[]>("/cash-shifts", {}, token); }
export function getCurrentCashShift(token: string) { return request<CashShiftOut>("/cash-shifts/current", {}, token); }
export function openCashShift(token: string, counterName: string, openingFloatPaise: number) { return request<CashShiftOut>("/cash-shifts", { method: "POST", body: JSON.stringify({ counter_name: counterName, opening_float_paise: openingFloatPaise }) }, token); }
export function closeCashShift(token: string, shiftId: string, countedCashPaise: number, closingNote: string | null) { return request<CashShiftOut>(`/cash-shifts/${shiftId}/close`, { method: "POST", body: JSON.stringify({ counted_cash_paise: countedCashPaise, closing_note: closingNote }) }, token); }
export function listCashMovements(token: string, shiftId: string) { return request<CashMovementOut[]>(`/cash-shifts/${shiftId}/movements`, {}, token); }
export function recordCashMovement(token: string, shiftId: string, movementType: "expense" | "withdrawal", amountPaise: number, reason: string, reference: string | null) { return request<CashMovementOut>(`/cash-shifts/${shiftId}/movements`, { method: "POST", body: JSON.stringify({ movement_type: movementType, amount_paise: amountPaise, reason, reference }) }, token); }

export type StockCountLineOut = { id: string; batch_id: string; product_id: string; product_name: string; batch_no: string; expiry_date: string | null; rack: string | null; system_qty_base: number; counted_qty_base: number | null; difference_qty_base: number | null };
export type StockCountOut = { id: string; rack: string; status: string; note: string | null; created_at: string; difference_units: number; difference_value_paise: number; lines: StockCountLineOut[] };
export type RecallResultOut = { query: string; batches: BatchOut[]; purchases: { invoice_no: string; supplier_name: string; supplier_invoice_no: string; invoice_date: string; product_id: string; product_name: string; batch_no: string; expiry_date: string; quantity_base: number; free_qty_base: number }[]; sales: { invoice_no: string; sale_date: string; product_id: string; product_name: string; batch_no: string; expiry_date: string; quantity_base: number; customer_name: string | null; customer_phone: string | null }[] };

export function listStockCounts(token: string) { return request<StockCountOut[]>("/stock/counts", {}, token); }
export function createStockCount(token: string, rack: string, note: string | null) { return request<StockCountOut>("/stock/counts", { method: "POST", body: JSON.stringify({ rack, note }) }, token); }
export function getStockCount(token: string, countId: string) { return request<StockCountOut>(`/stock/counts/${countId}`, {}, token); }
export function recordStockCount(token: string, countId: string, lines: { line_id: string; counted_qty_base: number }[]) { return request<StockCountOut>(`/stock/counts/${countId}/counts`, { method: "PUT", body: JSON.stringify({ lines }) }, token); }
export function reviewStockCount(token: string, countId: string) { return request<StockCountOut>(`/stock/counts/${countId}/review`, { method: "POST" }, token); }
export function reconcileStockCount(token: string, countId: string) { return request<StockCountOut>(`/stock/counts/${countId}/reconcile`, { method: "POST" }, token); }
export function batchRecall(token: string, batchNo: string) { return request<RecallResultOut>(`/stock/recall?batch_no=${encodeURIComponent(batchNo)}`, {}, token); }

export type TaxRateOut = { id: string; name: string; rate_basis_points: number; effective_from: string; effective_to: string | null };
export type NumberSeriesOut = { id: string; doc_type: string; financial_year: string; prefix: string; next_number: number; width: number };
export function listTaxRates(token: string) { return request<TaxRateOut[]>("/catalogue/tax-rates", {}, token); }
export function createTaxRate(token: string, payload: { name: string; rate_basis_points: number; effective_from: string; effective_to: string | null }) { return request<TaxRateOut>("/catalogue/tax-rates", { method: "POST", body: JSON.stringify(payload) }, token); }
export function updateTaxRate(token: string, rateId: string, payload: { name?: string; effective_to?: string | null }) { return request<TaxRateOut>(`/catalogue/tax-rates/${rateId}`, { method: "PATCH", body: JSON.stringify(payload) }, token); }
export function listNumberSeries(token: string) { return request<NumberSeriesOut[]>("/catalogue/number-series", {}, token); }
export function createNumberSeries(token: string, payload: { doc_type: string; financial_year: string | null; prefix: string; next_number: number; width: number }) { return request<NumberSeriesOut>("/catalogue/number-series", { method: "POST", body: JSON.stringify(payload) }, token); }
export function updateNumberSeries(token: string, seriesId: string, payload: { prefix?: string; next_number?: number; width?: number }) { return request<NumberSeriesOut>(`/catalogue/number-series/${seriesId}`, { method: "PATCH", body: JSON.stringify(payload) }, token); }

export type SettingsResponse = { shop_profile: Record<string, unknown>; gst: Record<string, unknown>; drug_licences: Record<string, unknown>; invoice_layout: Record<string, unknown>; printers: Record<string, unknown>; backup_targets: Record<string, unknown> };
export function getSettings(token: string) { return request<SettingsResponse>("/settings", {}, token); }
export function updateSettingsGroup(token: string, group: string, payload: Record<string, unknown>) { return request<Record<string, unknown>>(`/settings/${group}`, { method: "PUT", body: JSON.stringify(payload) }, token); }

export type HealthResponse = { status: string; app: string; version: string; database: string; schema_revision: string | null };
export function getHealth() { return request<HealthResponse>("/health"); }

export type LowStockAlertOut = { product_id: string; product_name: string; total_qty_base: number; threshold_base: number };
export type ExpiryAlertOut = { batch_id: string; product_id: string; product_name: string; batch_no: string; expiry_date: string; qty_on_hand: number; days_left: number; bucket: string };
export type NonMovingAlertOut = { batch_id: string; product_id: string; product_name: string; batch_no: string; expiry_date: string; qty_on_hand: number; days_without_sale: number; bucket: string };
export type AlertsOut = { as_of: string; low_stock_threshold_base: number; low_stock: LowStockAlertOut[]; expired: ExpiryAlertOut[]; expiring_30: ExpiryAlertOut[]; expiring_60: ExpiryAlertOut[]; expiring_90: ExpiryAlertOut[]; non_moving: NonMovingAlertOut[] };

export type SalesSummaryOut = { from_date: string | null; to_date: string | null; user_id: string | null; invoice_count: number; gross_paise: number; discount_paise: number; taxable_paise: number; tax_paise: number; cgst_paise: number; sgst_paise: number; igst_paise: number; total_paise: number; paid_paise: number; credit_paise: number; return_count: number; return_total_paise: number; return_taxable_paise: number; return_tax_paise: number };
export type PurchaseSummaryOut = { from_date: string | null; to_date: string | null; supplier_id: string | null; invoice_count: number; subtotal_paise: number; tax_paise: number; total_paise: number; return_count: number; return_total_paise: number; net_purchase_paise: number };
export type GstRateRowOut = { rate_basis_points: number; taxable_paise: number; cgst_paise: number; sgst_paise: number; igst_paise: number; tax_paise: number };
export type GstSummaryOut = { from_date: string | null; to_date: string | null; output_rows: GstRateRowOut[]; input_rows: GstRateRowOut[]; output_tax_paise: number; input_tax_paise: number; net_tax_paise: number };
export type ProfitSummaryOut = { from_date: string | null; to_date: string | null; sales_taxable_paise: number; returns_taxable_paise: number; net_revenue_paise: number; cost_of_goods_sold_paise: number; returns_cost_paise: number; net_cost_paise: number; gross_profit_paise: number; expenses_paise: number; net_profit_paise: number };
export type StaffSalesRowOut = { user_id: string | null; username: string; invoice_count: number; gross_paise: number; discount_paise: number; taxable_paise: number; tax_paise: number; total_paise: number; credit_paise: number };
export type StockValuationRowOut = { batch_id: string; product_id: string; product_name: string; batch_no: string; expiry_date: string; qty_on_hand: number; purchase_rate_paise: number; value_paise: number; is_quarantined: boolean; is_expired: boolean };
export type StockValuationOut = { as_of: string; rows: StockValuationRowOut[]; total_qty_base: number; total_value_paise: number };
export type ReportFilters = { from_date?: string; to_date?: string; user_id?: string; supplier_id?: string; as_of?: string };
export type ReportName = "sales-summary" | "purchases-summary" | "gst-summary" | "profit" | "stock-valuation" | "staff-sales";
export type ExportFormat = "csv" | "xlsx" | "pdf";

export type BackupOut = { file_name: string; created_at: string; size_bytes: number; app_version: string; schema_revision: string; label: string; sha256: string; last_audit_hash: string; last_audit_seq: number; last_sale_invoice_no: string | null; stock_value_paise: number; copied_to: string[] };
export type BackupVerifyOut = { file_name: string; schema_revision: string };
export type BackupRestoreOut = { file_name: string; schema_revision: string; safety_copy: string; message: string };
export type LicenceBootstrapOut = { state: string; read_only: boolean; message: string; device_id: string | null; fingerprint_hint: string; trial_ends_at: string | null };
export type LicenceStatusOut = { state: string; read_only: boolean; message: string; licence_id: string | null; expires_at: string | null; trial_ends_at: string | null; last_validation_at: string | null };
export type LicenceOut = LicenceStatusOut;
export type UpdateOut = { version: string; released_at: string; notes: string; sha256: string; url: string; current_version: string; is_newer: boolean };
export type IntegrityOut = { ok: boolean; database_ok: boolean; stock_ok: boolean; mismatched_batches: string[]; audit_ok: boolean; audit_entries: number; audit_head_hash: string; checked_at: string };
export type DiagnosticsOut = { app_version: string; schema_revision: string; database_size_bytes: number; integrity: IntegrityOut; counts: Record<string, number>; licence: LicenceOut; latest_backup: BackupOut | null; backup_count: number };
export type JobRunOut = { ran_at: string; integrity_ok: boolean; sessions_revoked: number; backup: string | null };

function queryString(params: Record<string, string | undefined>): string {
  const entries = Object.entries(params).filter(([, value]) => value !== undefined && value !== "");
  if (!entries.length) return "";
  return `?${entries.map(([key, value]) => `${key}=${encodeURIComponent(value ?? "")}`).join("&")}`;
}

export function getAlerts(token: string, asOf?: string) {
  return request<AlertsOut>(`/alerts${queryString({ as_of: asOf })}`, {}, token);
}
export function getSalesSummary(token: string, filters: ReportFilters = {}) {
  return request<SalesSummaryOut>(`/reports/sales-summary${queryString(filters)}`, {}, token);
}
export function getPurchasesSummary(token: string, filters: ReportFilters = {}) {
  return request<PurchaseSummaryOut>(`/reports/purchases-summary${queryString(filters)}`, {}, token);
}
export function getGstSummary(token: string, filters: ReportFilters = {}) {
  return request<GstSummaryOut>(`/reports/gst-summary${queryString(filters)}`, {}, token);
}
export function getProfitSummary(token: string, filters: ReportFilters = {}) {
  return request<ProfitSummaryOut>(`/reports/profit${queryString(filters)}`, {}, token);
}
export function getStockValuation(token: string, filters: ReportFilters = {}) {
  return request<StockValuationOut>(`/reports/stock-valuation${queryString(filters)}`, {}, token);
}
export function getStaffSales(token: string, filters: ReportFilters = {}) {
  return request<StaffSalesRowOut[]>(`/reports/staff-sales${queryString(filters)}`, {}, token);
}
type NativeSaveApi = {
  save_file?: (fileName: string, contentBase64: string) => Promise<string | null>;
};

declare global {
  interface Window {
    pywebview?: { api?: NativeSaveApi };
  }
}

async function blobToBase64(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let binary = "";
  const chunkSize = 0x8000;
  for (let offset = 0; offset < bytes.length; offset += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize));
  }
  return btoa(binary);
}

export async function exportReport(token: string, report: ReportName, format: ExportFormat, filters: ReportFilters = {}): Promise<string | null> {
  const apiPrefix = import.meta.env.DEV ? "/api" : "";
  const query = queryString({ ...filters, format });
  const response = await fetch(`${apiPrefix}/reports/${report}/export${query}`, {
    headers: { Authorization: `Bearer ${token}`, Accept: "*/*" },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(response.status, typeof body?.detail === "string" ? body.detail : "Export failed");
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const fileName = match ? decodeURIComponent(match[1]) : `${report}.${format}`;
  const nativeApi = window.pywebview?.api;
  if (nativeApi?.save_file) {
    const savedPath = await nativeApi.save_file(fileName, await blobToBase64(blob));
    return savedPath ?? null;
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  return null;
}

export function listBackups(token: string) { return request<BackupOut[]>("/backups", {}, token); }
export function createBackup(token: string, passphrase: string | null) {
  return request<BackupOut>("/backups", { method: "POST", body: JSON.stringify(passphrase ? { passphrase } : {}) }, token);
}
export function getBackupPassphrase(token: string) { return request<{ passphrase: string }>("/backups/passphrase", {}, token); }
export function verifyBackup(token: string, payload: { passphrase: string; file_name?: string | null; path?: string | null }) {
  return request<BackupVerifyOut>("/backups/verify", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function restoreBackup(token: string, payload: { passphrase: string; file_name?: string | null; path?: string | null }) {
  return request<BackupRestoreOut>("/backups/restore", { method: "POST", body: JSON.stringify(payload) }, token);
}
export function deleteBackup(token: string, fileName: string) {
  return request<void>(`/backups/${encodeURIComponent(fileName)}`, { method: "DELETE" }, token);
}
export function getLicenceBootstrap() { return request<LicenceBootstrapOut>("/licence/bootstrap"); }
export function getLicence(token: string) { return request<LicenceOut>("/licence", {}, token); }
export function activateLicence(licenceKey: string) {
  return request<LicenceOut>("/licence/activate", { method: "POST", body: JSON.stringify({ licence_key: licenceKey }) });
}
export function revalidateLicence(token: string) {
  return request<LicenceOut>("/licence/revalidate", { method: "POST" }, token);
}
export function activateOwnerLicence(token: string, licenceKey: string) {
  return request<LicenceOut>("/licence/activate-owner", { method: "POST", body: JSON.stringify({ licence_key: licenceKey }) }, token);
}
export function verifyUpdate(token: string, pkg: string) {
  return request<UpdateOut>("/updates/verify", { method: "POST", body: JSON.stringify({ package: pkg }) }, token);
}
export function getIntegrity(token: string) { return request<IntegrityOut>("/system/integrity", {}, token); }
export function getDiagnostics(token: string) { return request<DiagnosticsOut>("/system/diagnostics", {}, token); }
export function runJobs(token: string, runBackup: boolean) {
  return request<JobRunOut>("/jobs/run", { method: "POST", body: JSON.stringify({ run_backup: runBackup }) }, token);
}
export type PrinterQueueOut = { name: string; port_name: string; status_flags: number; status_text: string; is_default: boolean };
export type PrinterStatusOut = { configured: boolean; printer_name: string; available: boolean; online: boolean; status_text: string; pending_jobs: number; message: string };
export type PrinterSettingsOut = {
  invoice_printer: string;
  report_printer: string;
  label_printer: string;
  paper_width_mm: number;
  chars_per_line: number;
  auto_print: boolean;
  copies: number;
  cutter_enabled: boolean;
  cut_mode: "partial" | "full";
  code_page: "cp437" | "cp850" | "cp858" | "cp1252";
  feed_lines: number;
};
export type PrinterSettingsUpdate = Partial<Pick<PrinterSettingsOut, "invoice_printer" | "paper_width_mm" | "chars_per_line" | "auto_print" | "copies" | "cutter_enabled" | "cut_mode" | "code_page" | "feed_lines">>;
export type PrintJobOut = { id: string; invoice_id: string | null; invoice_no: string | null; windows_job_id: number | null; status: "submitted" | "failed"; attempt: number; copies: number; error_message: string | null; created_at: string };

export function listPrinterQueues(token: string) {
  return request<PrinterQueueOut[]>("/printer/queues", {}, token);
}
export function getPrinterStatus(token: string) {
  return request<PrinterStatusOut>("/printer/status", {}, token);
}
export function getPrinterSettings(token: string) {
  return request<PrinterSettingsOut>("/printer/settings", {}, token);
}
export function updatePrinterSettings(token: string, payload: PrinterSettingsUpdate) {
  return request<PrinterSettingsOut>("/printer/settings", { method: "PUT", body: JSON.stringify(payload) }, token);
}
export function testPrint(token: string) {
  return request<PrintJobOut>("/printer/test", { method: "POST" }, token);
}
export function printInvoice(token: string, invoiceId: string, payload: { copies?: number; request_key?: string } = {}) {
  return request<PrintJobOut>(`/sales/invoices/${invoiceId}/print`, { method: "POST", body: JSON.stringify(payload) }, token);
}
export function getInvoicePrintJobs(token: string, invoiceId: string) {
  return request<PrintJobOut[]>(`/sales/invoices/${invoiceId}/print-jobs`, {}, token);
}
export function listPrintJobs(token: string, limit = 20) {
  return request<PrintJobOut[]>(`/printer/jobs?limit=${limit}`, {}, token);
}
