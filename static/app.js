const state = {
  token: localStorage.getItem("inventory.token"),
  username: localStorage.getItem("inventory.username") || "",
  role: localStorage.getItem("inventory.role") || "viewer",
  view: "dashboard",
  authMode: "login",
  data: {
    products: [],
    categories: [],
    inventory: [],
    warehouses: [],
    customers: [],
    orders: [],
    purchases: [],
    movements: [],
    transfers: [],
  },
};

const viewTitles = {
  dashboard: "Overview",
  products: "Products",
  inventory: "Inventory",
  warehouses: "Warehouses",
  customers: "Customers",
  activity: "Activity",
};
const LOW_STOCK_LIMIT = 5;
const content = document.querySelector("#content");
const modalRoot = document.querySelector("#modal-root");

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function money(value) {
  return value == null ? "—" : new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "EUR",
  }).format(Number(value));
}

function quantity(value) {
  return new Intl.NumberFormat().format(Number(value || 0));
}

function canManage() {
  return ["manager", "admin"].includes(state.role);
}

function api(path, options = {}) {
  const headers = { ...options.headers };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body) headers["Content-Type"] = "application/json";
  return fetch(path, { ...options, headers }).then(async (response) => {
    const body = response.status === 204 ? null : await response.json().catch(() => null);
    if (!response.ok) {
      const detail = body?.detail;
      const message = Array.isArray(detail)
        ? detail.map((item) => item.msg).join(", ")
        : detail || `Request failed (${response.status})`;
      throw new Error(message);
    }
    return body;
  });
}

function toast(message, isError = false) {
  const region = document.querySelector("#toast-region");
  const item = document.createElement("div");
  item.className = `toast${isError ? " is-error" : ""}`;
  item.textContent = message;
  region.append(item);
  window.setTimeout(() => item.remove(), 3800);
}

function showAuth() {
  document.querySelector("#app-shell").hidden = true;
  document.querySelector("#auth-screen").hidden = false;
}

function showApp() {
  document.querySelector("#auth-screen").hidden = true;
  document.querySelector("#app-shell").hidden = false;
  document.querySelector("#user-label").textContent = state.username || "User";
  document.querySelector("#user-avatar").textContent = (state.username || "U").slice(0, 1).toUpperCase();
  document.querySelector("#user-role").textContent = state.role;
}

async function loadData() {
  const [
    products, categories, inventory, warehouses, customers, orders, purchases,
    movements, transfers,
  ] = await Promise.all([
    api("/products"),
    api("/categories"),
    api("/inventory"),
    api("/warehouses"),
    api("/customers"),
    api("/orders"),
    api("/purchases"),
    api("/stock/movements"),
    api("/stock/transfers"),
  ]);
  state.data = { products, categories, inventory, warehouses, customers, orders, purchases, movements, transfers };
  showApp();
  render();
}

function table(headers, rows, emptyTitle, emptyText) {
  if (!rows.length) {
    return `<div class="empty-state"><strong>${escapeHtml(emptyTitle)}</strong><p>${escapeHtml(emptyText)}</p></div>`;
  }
  return `<div class="table-wrap"><table><thead><tr>${headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

function heading(kicker, title, subtitle, action = "") {
  return `<div class="page-heading"><div><p class="eyebrow">${escapeHtml(kicker)}</p><h1>${escapeHtml(title)}</h1><p class="page-subtitle">${escapeHtml(subtitle)}</p></div>${action}</div>`;
}

function metric(label, value, note, alert = false) {
  return `<div class="metric"><span class="metric-label">${escapeHtml(label)}</span><span class="metric-value">${escapeHtml(value)}</span><span class="metric-note${alert ? " is-alert" : ""}">${escapeHtml(note)}</span></div>`;
}

function productName(id) {
  return state.data.products.find((product) => product.id === id)?.name || `Product ${id}`;
}

function warehouseName(id) {
  return state.data.warehouses.find((warehouse) => warehouse.id === id)?.name || `Warehouse ${id}`;
}

function categoryName(id) {
  return state.data.categories.find((category) => category.id === id)?.name || "Uncategorized";
}

function inventoryName(row) {
  return `${productName(row.product_id)} ${warehouseName(row.warehouse_id)}`;
}

function renderDashboard() {
  const activeProducts = state.data.products.filter((product) => product.is_active !== false);
  const lowStock = state.data.inventory.filter((item) => item.quantity_available <= LOW_STOCK_LIMIT);
  const action = canManage()
    ? `<button class="button button-dark" type="button" data-action="add-product"><span aria-hidden="true">＋</span> Add product</button>`
    : "";
  const latestInventory = state.data.inventory.slice(0, 5).map((item) => {
    const low = item.quantity_available <= LOW_STOCK_LIMIT;
    return `<tr><td class="primary-cell">${escapeHtml(productName(item.product_id))}<span class="secondary-cell">${escapeHtml(item.product_id ? state.data.products.find((product) => product.id === item.product_id)?.sku || "" : "")}</span></td><td>${escapeHtml(warehouseName(item.warehouse_id))}</td><td class="stock-value${low ? " stock-low" : ""}">${quantity(item.quantity_on_hand)}</td><td>${quantity(item.quantity_reserved)}</td><td><span class="status-label${low ? " is-low" : ""}">${low ? "Low stock" : "In stock"}</span></td></tr>`;
  });
  const attention = lowStock.slice(0, 5).map((item) => `<div class="attention-row"><div class="attention-name">${escapeHtml(productName(item.product_id))}<span class="attention-detail">${escapeHtml(warehouseName(item.warehouse_id))} · available</span></div><span class="attention-qty">${quantity(item.quantity_available)}</span></div>`).join("");
  return `${heading("Workspace overview", "Your stock, in order.", "A clear view of what you have and what needs attention.", action)}
    <section class="metrics" aria-label="Inventory summary">
      ${metric("Active products", quantity(activeProducts.length), "in your catalogue")}
      ${metric("Units on hand", quantity(state.data.inventory.reduce((sum, item) => sum + item.quantity_on_hand, 0)), "across all locations")}
      ${metric("Low stock", quantity(lowStock.length), `at or below ${LOW_STOCK_LIMIT} available`, lowStock.length > 0)}
      ${metric("Warehouses", quantity(state.data.warehouses.length), "active locations")}
    </section>
    <section class="split-sections">
      <div>
        <div class="section-heading"><div><h2>Stock overview</h2><p>Current quantities by product and location</p></div><button class="text-link" type="button" data-view-link="inventory">View inventory →</button></div>
        ${table(["Product", "Location", "On hand", "Reserved", "Status"], latestInventory, "No stock recorded yet", "Add products and receive stock to see it here.")}
      </div>
      <div>
        <div class="section-heading"><div><h2>Needs attention</h2><p>Items with 5 or fewer available</p></div></div>
        <div class="attention-list">${attention || `<div class="empty-state"><strong>All in good shape</strong><p>No items are currently running low.</p></div>`}</div>
      </div>
    </section>
    <section>
      <div class="section-heading"><div><h2>Recent orders</h2><p>Latest customer activity</p></div><button class="text-link" type="button" data-view-link="activity">View activity →</button></div>
      ${table(["Order", "Customer", "Warehouse", "Status"], state.data.orders.slice(-4).reverse().map((order) => {
        const customer = state.data.customers.find((item) => item.id === order.customer_id);
        return `<tr><td class="primary-cell">#${quantity(order.id)}</td><td>${escapeHtml(customer?.name || `Customer ${order.customer_id}`)}</td><td>${escapeHtml(warehouseName(order.warehouse_id))}</td><td><span class="status-label">${escapeHtml(order.status)}</span></td></tr>`;
      }), "No orders yet", "Customer orders will appear here.")}</section>`;
}

function renderProducts() {
  const action = canManage()
    ? `<div class="heading-actions"><button class="button button-light" type="button" data-action="add-category">New category</button><button class="button button-dark" type="button" data-action="add-product"><span aria-hidden="true">＋</span> Add product</button></div>`
    : "";
  const rows = state.data.products.filter((product) => product.is_active !== false).map((product) => `<tr data-search="${escapeHtml(`${product.name} ${product.sku} ${categoryName(product.category_id)}`.toLowerCase())}">
    <td class="primary-cell">${escapeHtml(product.name)}<span class="secondary-cell">${escapeHtml(product.sku)}</span></td>
    <td>${escapeHtml(categoryName(product.category_id))}</td><td>${money(product.purchase_price)}</td><td class="primary-cell">${money(product.selling_price)}</td>
    <td>${canManage() ? `<div class="inline-actions"><button class="table-action" type="button" data-action="edit-product" data-id="${product.id}">Edit</button><button class="table-action" type="button" data-action="archive-product" data-id="${product.id}">Archive</button></div>` : `<span class="status-label">Active</span>`}</td></tr>`);
  return `${heading("Catalogue", "Products", `${state.data.products.length} products in your catalogue.`, action)}
    <div class="table-toolbar"><p>Product details and pricing</p><label class="search-field"><span aria-hidden="true">⌕</span><input type="search" data-table-search placeholder="Search products" aria-label="Search products"></label></div>
    ${table(["Product / SKU", "Category", "Purchase price", "Selling price", ""], rows, "No products found", "Add a product to start building your catalogue.")}`;
}

function renderInventory() {
  const action = canManage()
    ? `<div class="heading-actions"><button class="button button-light" type="button" data-action="transfer-stock">Transfer stock</button><button class="button button-dark" type="button" data-action="stock-movement"><span aria-hidden="true">＋</span> Record movement</button></div>`
    : "";
  const rows = state.data.inventory.map((item) => {
    const low = item.quantity_available <= LOW_STOCK_LIMIT;
    return `<tr data-search="${escapeHtml(`${inventoryName(item)} ${item.quantity_available}`.toLowerCase())}">
      <td class="primary-cell">${escapeHtml(productName(item.product_id))}<span class="secondary-cell">${escapeHtml(state.data.products.find((product) => product.id === item.product_id)?.sku || "")}</span></td>
      <td>${escapeHtml(warehouseName(item.warehouse_id))}</td><td class="stock-value">${quantity(item.quantity_on_hand)}</td><td>${quantity(item.quantity_reserved)}</td>
      <td class="stock-value${low ? " stock-low" : ""}">${quantity(item.quantity_available)}</td>
      <td>${canManage() ? `<button class="table-action" type="button" data-action="reserve-stock" data-product-id="${item.product_id}" data-warehouse-id="${item.warehouse_id}">Reserve</button>` : `<span class="status-label${low ? " is-low" : ""}">${low ? "Low stock" : "Available"}</span>`}</td>
    </tr>`;
  });
  return `${heading("Stock control", "Inventory", "See what is available at each location.", action)}
    <div class="table-toolbar"><p>${state.data.inventory.length} product-location records · low stock at ${LOW_STOCK_LIMIT} or fewer</p><label class="search-field"><span aria-hidden="true">⌕</span><input type="search" data-table-search placeholder="Search inventory" aria-label="Search inventory"></label></div>
    ${table(["Product / SKU", "Location", "On hand", "Reserved", "Available", ""], rows, "No inventory records", "Record a stock movement or receive a purchase to add inventory.")}`;
}

function renderWarehouses() {
  const action = canManage() ? `<button class="button button-dark" type="button" data-action="add-warehouse"><span aria-hidden="true">＋</span> Add warehouse</button>` : "";
  const rows = state.data.warehouses.map((warehouse) => {
    const count = state.data.inventory.filter((item) => item.warehouse_id === warehouse.id).length;
    return `<tr data-search="${escapeHtml(`${warehouse.name} ${warehouse.location || ""}`.toLowerCase())}"><td class="primary-cell">${escapeHtml(warehouse.name)}</td><td>${escapeHtml(warehouse.location || "—")}</td><td>${quantity(count)} product${count === 1 ? "" : "s"}</td><td><span class="status-label">Active</span></td></tr>`;
  });
  return `${heading("Locations", "Warehouses", "Manage the places where your stock lives.", action)}
    <div class="table-toolbar"><p>${state.data.warehouses.length} locations</p><label class="search-field"><span aria-hidden="true">⌕</span><input type="search" data-table-search placeholder="Search warehouses" aria-label="Search warehouses"></label></div>
    ${table(["Warehouse", "Location", "Stock lines", "Status"], rows, "No warehouses yet", "Add a warehouse to organize stock by location.")}`;
}

function renderCustomers() {
  const action = canManage() ? `<button class="button button-dark" type="button" data-action="add-customer"><span aria-hidden="true">＋</span> Add customer</button>` : "";
  const rows = state.data.customers.map((customer) => `<tr data-search="${escapeHtml(`${customer.name} ${customer.email || ""} ${customer.phone || ""}`.toLowerCase())}"><td class="primary-cell">${escapeHtml(customer.name)}</td><td>${escapeHtml(customer.email || "—")}</td><td>${escapeHtml(customer.phone || "—")}</td></tr>`);
  return `${heading("Relationships", "Customers", "Keep customer details close to the orders they place.", action)}
    <div class="table-toolbar"><p>${state.data.customers.length} customers</p><label class="search-field"><span aria-hidden="true">⌕</span><input type="search" data-table-search placeholder="Search customers" aria-label="Search customers"></label></div>
    ${table(["Customer", "Email", "Phone"], rows, "No customers yet", "Add your first customer to get started.")}`;
}

function renderActivity() {
  const action = canManage() ? `<div class="heading-actions"><button class="button button-light" type="button" data-action="new-purchase">Receive stock</button><button class="button button-dark" type="button" data-action="new-order">＋ New order</button></div>` : "";
  const orderRows = state.data.orders.slice().reverse().map((order) => {
    const customer = state.data.customers.find((item) => item.id === order.customer_id);
    return `<tr><td class="primary-cell">Order #${quantity(order.id)}</td><td>${escapeHtml(customer?.name || `Customer ${order.customer_id}`)}</td><td>${escapeHtml(warehouseName(order.warehouse_id))}</td><td><span class="status-label">${escapeHtml(order.status)}</span></td></tr>`;
  });
  const purchaseRows = state.data.purchases.slice().reverse().map((purchase) => `<tr><td class="primary-cell">Purchase #${quantity(purchase.id)}</td><td>${escapeHtml(purchase.supplier)}</td><td>${escapeHtml(warehouseName(purchase.warehouse_id))}</td><td><span class="status-label">${escapeHtml(purchase.status)}</span></td></tr>`);
  const movementRows = state.data.movements.slice().reverse().map((movement) => `<tr><td class="primary-cell">${escapeHtml(movement.movement_type)}</td><td>${escapeHtml(productName(movement.product_id))}</td><td>${escapeHtml(warehouseName(movement.warehouse_id))}</td><td>${quantity(movement.quantity)}</td><td>${escapeHtml(movement.reference || "—")}</td></tr>`);
  const transferRows = state.data.transfers.slice().reverse().map((transfer) => `<tr><td class="primary-cell">${escapeHtml(productName(transfer.product_id))}</td><td>${escapeHtml(warehouseName(transfer.source_warehouse_id))} → ${escapeHtml(warehouseName(transfer.destination_warehouse_id))}</td><td>${quantity(transfer.quantity)}</td></tr>`);
  return `${heading("Operations", "Activity", "Purchases, orders, and stock movement in one place.", action)}
    <section><div class="section-heading"><div><h2>Customer orders</h2><p>${state.data.orders.length} orders</p></div></div>${table(["Order", "Customer", "Warehouse", "Status"], orderRows, "No orders yet", "Orders you create will be listed here.")}</section>
    <section><div class="section-heading"><div><h2>Purchases</h2><p>${state.data.purchases.length} receipts</p></div></div>${table(["Purchase", "Supplier", "Warehouse", "Status"], purchaseRows, "No purchases yet", "Received stock purchases will be listed here.")}</section>
    <section><div class="section-heading"><div><h2>Stock movements</h2><p>Adjustments and stock changes</p></div></div>${table(["Movement", "Product", "Warehouse", "Quantity", "Reference"], movementRows, "No movements recorded", "Stock adjustments will be listed here.")}</section>
    <section><div class="section-heading"><div><h2>Transfers</h2><p>Stock moved between locations</p></div></div>${table(["Product", "Route", "Quantity"], transferRows, "No transfers recorded", "Warehouse transfers will be listed here.")}</section>`;
}

function render() {
  document.querySelector("#current-section").textContent = viewTitles[state.view] || "Overview";
  document.querySelectorAll("[data-view-link]").forEach((link) => {
    link.classList.toggle("is-active", link.dataset.viewLink === state.view);
  });
  const renderers = {
    dashboard: renderDashboard,
    products: renderProducts,
    inventory: renderInventory,
    warehouses: renderWarehouses,
    customers: renderCustomers,
    activity: renderActivity,
  };
  content.innerHTML = renderers[state.view]();
}

function options(items, label, value = "id") {
  return items.map((item) => `<option value="${escapeHtml(item[value])}">${escapeHtml(label(item))}</option>`).join("");
}

function showModal(title, fields, onSubmit) {
  modalRoot.innerHTML = `<section class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
    <div class="modal-heading"><h2 id="modal-title">${escapeHtml(title)}</h2><button class="modal-close" type="button" data-action="close-modal" aria-label="Close dialog">×</button></div>
    <form class="modal-form">${fields}<p class="modal-error" role="alert" hidden></p><div class="modal-actions"><button class="button button-light" type="button" data-action="close-modal">Cancel</button><button class="button button-dark" type="submit">Save changes</button></div></form>
  </section>`;
  const form = modalRoot.querySelector("form");
  modalRoot.querySelector(".modal-close").focus();
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    const error = form.querySelector(".modal-error");
    submit.disabled = true;
    error.hidden = true;
    try {
      await onSubmit(form);
      closeModal();
      await loadData();
      toast("Changes saved.");
    } catch (requestError) {
      error.textContent = requestError.message;
      error.hidden = false;
      submit.disabled = false;
    }
  });
}

function field(label, name, attributes = "") {
  return `<label for="field-${escapeHtml(name)}">${escapeHtml(label)}</label><input id="field-${escapeHtml(name)}" name="${escapeHtml(name)}" ${attributes}>`;
}

function selectField(label, name, items, itemLabel, emptyLabel = "Select an option") {
  return `<label for="field-${escapeHtml(name)}">${escapeHtml(label)}</label><select id="field-${escapeHtml(name)}" name="${escapeHtml(name)}" required><option value="">${escapeHtml(emptyLabel)}</option>${options(items, itemLabel)}</select>`;
}

function productModal(product = null) {
  const categories = state.data.categories;
  const categoryOptions = categories.map((category) => `<option value="${category.id}"${product?.category_id === category.id ? " selected" : ""}>${escapeHtml(category.name)}</option>`).join("");
  showModal(product ? "Edit product" : "Add a product", `
    ${field("Product name", "name", `value="${escapeHtml(product?.name || "")}" maxlength="255" required`)}
    ${field("SKU", "sku", `value="${escapeHtml(product?.sku || "")}" maxlength="100" required`)}
    <label for="field-category_id">Category</label><select id="field-category_id" name="category_id"><option value="">Uncategorized</option>${categoryOptions}</select>
    ${field("Purchase price", "purchase_price", `type="number" min="0" step="0.01" value="${product?.purchase_price ?? ""}"`)}
    ${field("Selling price", "selling_price", `type="number" min="0" step="0.01" value="${product?.selling_price ?? ""}" required`)}
    ${field("Description", "description", `value="${escapeHtml(product?.description || "")}" maxlength="1000"`)}
  `, async (form) => {
    const data = Object.fromEntries(new FormData(form));
    data.category_id = data.category_id ? Number(data.category_id) : null;
    data.purchase_price = data.purchase_price ? Number(data.purchase_price) : null;
    data.selling_price = Number(data.selling_price);
    if (product) await api(`/products/${product.id}`, { method: "PATCH", body: JSON.stringify(data) });
    else await api("/products", { method: "POST", body: JSON.stringify(data) });
  });
}

function addCategoryModal() {
  showModal("Add a category", `${field("Category name", "name", "maxlength=\"255\" required")}${field("Description", "description", "maxlength=\"1000\"")}`, async (form) => {
    await api("/categories", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
  });
}

function addWarehouseModal() {
  showModal("Add a warehouse", `${field("Warehouse name", "name", "maxlength=\"255\" required")}${field("Location", "location", "maxlength=\"255\"")}`, async (form) => {
    await api("/warehouses", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
  });
}

function addCustomerModal() {
  showModal("Add a customer", `${field("Customer name", "name", "maxlength=\"255\" required")}${field("Email", "email", "type=\"email\" maxlength=\"255\"")}${field("Phone", "phone", "type=\"tel\" maxlength=\"50\"")}`, async (form) => {
    await api("/customers", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
  });
}

function reserveModal(productId, warehouseId) {
  showModal("Reserve inventory", `
    <p class="modal-hint">Available in ${escapeHtml(warehouseName(warehouseId))}: ${quantity(state.data.inventory.find((item) => item.product_id === productId && item.warehouse_id === warehouseId)?.quantity_available)}</p>
    ${field("Quantity to reserve", "quantity", 'type="number" min="1" step="1" required')}
  `, async (form) => {
    await api("/inventory/reservations", {
      method: "POST",
      body: JSON.stringify({ product_id: productId, warehouse_id: warehouseId, quantity: Number(form.elements.quantity.value) }),
    });
  });
}

function stockMovementModal() {
  showModal("Record stock movement", `
    ${selectField("Product", "product_id", state.data.products.filter((item) => item.is_active !== false), (item) => `${item.name} · ${item.sku}`)}
    ${selectField("Warehouse", "warehouse_id", state.data.warehouses, (item) => item.name)}
    <label for="field-movement_type">Movement type</label><select id="field-movement_type" name="movement_type" required><option value="in">Stock received</option><option value="out">Stock removed</option><option value="adjustment">Set counted stock</option></select>
    ${field("Quantity", "quantity", 'type="number" min="1" step="1" required')}
    ${field("Reference (optional)", "reference", 'maxlength="255"')}
    <p class="modal-hint">For “Set counted stock”, enter the new total on-hand amount.</p>
  `, async (form) => {
    const data = Object.fromEntries(new FormData(form));
    data.product_id = Number(data.product_id);
    data.warehouse_id = Number(data.warehouse_id);
    data.quantity = Number(data.quantity);
    await api("/stock/movements", { method: "POST", body: JSON.stringify(data) });
  });
}

function transferModal() {
  showModal("Transfer stock", `
    ${selectField("Product", "product_id", state.data.products.filter((item) => item.is_active !== false), (item) => `${item.name} · ${item.sku}`)}
    ${selectField("From warehouse", "source_warehouse_id", state.data.warehouses, (item) => item.name)}
    ${selectField("To warehouse", "destination_warehouse_id", state.data.warehouses, (item) => item.name)}
    ${field("Quantity", "quantity", 'type="number" min="1" step="1" required')}
  `, async (form) => {
    const data = Object.fromEntries(new FormData(form));
    data.product_id = Number(data.product_id);
    data.source_warehouse_id = Number(data.source_warehouse_id);
    data.destination_warehouse_id = Number(data.destination_warehouse_id);
    data.quantity = Number(data.quantity);
    await api("/stock/transfers", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify(data),
    });
  });
}

function operationFields(type) {
  const isOrder = type === "order";
  const itemLabel = (item) => `${item.name} · ${item.sku}`;
  return `${isOrder
    ? selectField("Customer", "customer_id", state.data.customers, (item) => item.name)
    : field("Supplier", "supplier", 'maxlength="255" required')}
    ${selectField("Warehouse", "warehouse_id", state.data.warehouses, (item) => item.name)}
    ${selectField("Product", "product_id", state.data.products.filter((item) => item.is_active !== false), itemLabel)}
    ${field("Quantity", "quantity", 'type="number" min="1" step="1" required')}
    ${field(isOrder ? "Unit selling price (optional)" : "Unit cost (optional)", isOrder ? "unit_price" : "unit_cost", 'type="number" min="0" step="0.01"')}
    <p class="modal-hint">${isOrder ? "Creating the order reduces available stock." : "Receiving a purchase increases stock at the selected warehouse."}</p>`;
}

function operationModal(type) {
  const isOrder = type === "order";
  showModal(isOrder ? "Create an order" : "Receive a purchase", operationFields(type), async (form) => {
    const values = Object.fromEntries(new FormData(form));
    const item = {
      product_id: Number(values.product_id),
      quantity: Number(values.quantity),
    };
    const priceField = isOrder ? "unit_price" : "unit_cost";
    if (values[priceField]) item[priceField] = Number(values[priceField]);
    const body = isOrder
      ? { customer_id: Number(values.customer_id), warehouse_id: Number(values.warehouse_id), items: [item] }
      : { supplier: values.supplier, warehouse_id: Number(values.warehouse_id), items: [item] };
    await api(isOrder ? "/orders" : "/purchases", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify(body),
    });
  });
}

function closeModal() {
  modalRoot.replaceChildren();
}

function signOut() {
  localStorage.removeItem("inventory.token");
  localStorage.removeItem("inventory.username");
  localStorage.removeItem("inventory.role");
  state.token = null;
  state.username = "";
  state.role = "viewer";
  showAuth();
}

document.addEventListener("click", async (event) => {
  if (event.target === modalRoot) {
    closeModal();
    return;
  }

  const viewLink = event.target.closest("[data-view-link]");
  if (viewLink) {
    event.preventDefault();
    state.view = viewLink.dataset.viewLink;
    render();
    return;
  }

  const authTab = event.target.closest("[data-auth-mode]");
  if (authTab) {
    state.authMode = authTab.dataset.authMode;
    document.querySelectorAll(".auth-tab").forEach((tab) => {
      const active = tab.dataset.authMode === state.authMode;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    document.querySelector("#auth-title").textContent = state.authMode === "login" ? "Welcome back." : "Start with inventory.";
    document.querySelector("#auth-submit").innerHTML = state.authMode === "login" ? 'Sign in <span aria-hidden="true">→</span>' : 'Create account <span aria-hidden="true">→</span>';
    document.querySelector("#register-note").hidden = state.authMode !== "register";
    document.querySelector("#auth-error").hidden = true;
    return;
  }

  const button = event.target.closest("[data-action]");
  if (!button) return;
  const { action } = button.dataset;
  if (action === "close-modal") closeModal();
  if (action === "sign-out") signOut();
  if (action === "refresh") {
    button.disabled = true;
    try {
      await loadData();
      toast("Workspace refreshed.");
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  }
  if (action === "add-product") productModal();
  if (action === "edit-product") {
    const product = state.data.products.find((item) => item.id === Number(button.dataset.id));
    if (product) productModal(product);
  }
  if (action === "archive-product") {
    const product = state.data.products.find((item) => item.id === Number(button.dataset.id));
    if (product && window.confirm(`Archive “${product.name}”? It will no longer appear in the active catalogue.`)) {
      try {
        await api(`/products/${product.id}/archive`, { method: "POST" });
        await loadData();
        toast("Product archived.");
      } catch (error) {
        toast(error.message, true);
      }
    }
  }
  if (action === "add-category") addCategoryModal();
  if (action === "add-warehouse") addWarehouseModal();
  if (action === "add-customer") addCustomerModal();
  if (action === "reserve-stock") reserveModal(Number(button.dataset.productId), Number(button.dataset.warehouseId));
  if (action === "stock-movement") stockMovementModal();
  if (action === "transfer-stock") transferModal();
  if (action === "new-order") operationModal("order");
  if (action === "new-purchase") operationModal("purchase");
});

document.addEventListener("input", (event) => {
  if (!event.target.matches("[data-table-search]")) return;
  const query = event.target.value.trim().toLowerCase();
  content.querySelectorAll("tbody tr[data-search]").forEach((row) => {
    row.hidden = !row.dataset.search.includes(query);
  });
});

document.querySelector("#auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const error = document.querySelector("#auth-error");
  const submit = document.querySelector("#auth-submit");
  submit.disabled = true;
  error.hidden = true;
  const credentials = Object.fromEntries(new FormData(form));
  try {
    const result = await api(state.authMode === "login" ? "/auth/login" : "/auth/register", {
      method: "POST",
      body: JSON.stringify(credentials),
    });
    state.token = result.access_token;
    state.username = credentials.username;
    state.role = result.role;
    localStorage.setItem("inventory.token", state.token);
    localStorage.setItem("inventory.username", state.username);
    localStorage.setItem("inventory.role", state.role);
    await loadData();
  } catch (requestError) {
    error.textContent = requestError.message;
    error.hidden = false;
  } finally {
    submit.disabled = false;
  }
});

if (state.token) {
  loadData().catch((error) => {
    showAuth();
    toast(error.message, true);
  });
} else {
  showAuth();
}
