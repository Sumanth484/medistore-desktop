export type ModuleKey =
  | "home"
  | "alerts"
  | "billing"
  | "customers"
  | "cash"
  | "purchases"
  | "inventory"
  | "catalogue"
  | "reports"
  | "admin"
  | "settings"
  | "configuration"
  | "system";

export type NavTarget = {
  tab?: string;
  id?: string;
  search?: string;
  supplierId?: string;
  customerId?: string;
  invoiceId?: string;
};

export type ModuleNav = {
  target: NavTarget;
  seq: number;
};

export type NavigateFn = (module: ModuleKey, target?: NavTarget) => void;
