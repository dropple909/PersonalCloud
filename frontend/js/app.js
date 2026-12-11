const API_ROOT = "/api/v1";
const INVALID_API_RESPONSE_MESSAGE =
    "Le serveur a répondu dans un format inattendu. Vérifiez que Personal Cloud est bien démarré.";
const elements = {
    app: document.querySelector(".app-shell"),
    auth: document.querySelector("[data-auth-screen]"),
    loginForm: document.querySelector("[data-login-form]"),
    loginError: document.querySelector("[data-login-error]"),
    registrationLink: document.querySelector("[data-registration-link]"),
    showRegistration: document.querySelector("[data-show-registration]"),
    registrationForm: document.querySelector("[data-registration-form]"),
    registrationError: document.querySelector("[data-registration-error]"),
    registrationResult: document.querySelector("[data-registration-result]"),
    backToLogin: document.querySelector("[data-back-to-login]"),
    username: document.querySelector("[data-user-name]"),
    userRole: document.querySelector("[data-user-role]"),
    userInitials: document.querySelector("[data-user-initials]"),
    connectionState: document.querySelector("[data-connection-state]"),
    connectionLabel: document.querySelector("[data-connection-label]"),
    pageTitle: document.querySelector("[data-page-title]"),
    pageDescription: document.querySelector("[data-page-description]"),
    pageHeading: document.querySelector(".page-heading"),
    fileBrowser: document.querySelector(".file-browser"),
    privacyNote: document.querySelector("[data-status]"),
    adminNav: document.querySelector('[data-view="admin"]'),
    adminPanel: document.querySelector("[data-admin-panel]"),
    adminStatus: document.querySelector("[data-admin-status]"),
    adminUsers: document.querySelector("[data-admin-users]"),
    adminUserDialog: document.querySelector("[data-admin-user-dialog]"),
    adminUserForm: document.querySelector("[data-admin-user-form]"),
    adminUserError: document.querySelector("[data-admin-user-error]"),
    adminEditDialog: document.querySelector("[data-admin-edit-dialog]"),
    adminEditForm: document.querySelector("[data-admin-edit-form]"),
    adminEditError: document.querySelector("[data-admin-edit-error]"),
    adminArchiveDialog: document.querySelector("[data-admin-archive-dialog]"),
    adminArchiveForm: document.querySelector("[data-admin-archive-form]"),
    adminArchiveDescription: document.querySelector("[data-admin-archive-description]"),
    adminArchiveError: document.querySelector("[data-admin-archive-error]"),
    permissionForm: document.querySelector("[data-permission-form]"),
    permissionUser: document.querySelector("[data-permission-user]"),
    permissionOptions: document.querySelector("[data-permission-options]"),
    permissionError: document.querySelector("[data-permission-error]"),
    storageOwner: document.querySelector("[data-storage-owner]"),
    adminStorage: document.querySelector("[data-admin-storage]"),
    serverSettingsForm: document.querySelector("[data-server-settings-form]"),
    settingsError: document.querySelector("[data-settings-error]"),
    readonlySettings: document.querySelector("[data-readonly-settings]"),
    adminAudit: document.querySelector("[data-admin-audit]"),
    pendingCount: document.querySelector("[data-pending-count]"),
    breadcrumb: document.querySelector("[data-breadcrumb]"),
    location: document.querySelector("[data-location]"),
    apiBadge: document.querySelector("[data-api-badge]"),
    status: document.querySelector("[data-status]"),
    fileList: document.querySelector("[data-file-list]"),
    fileGrid: document.querySelector("[data-file-grid]"),
    itemCount: document.querySelector("[data-item-count]"),
    search: document.querySelector("[data-search]"),
    filePicker: document.querySelector("[data-file-picker]"),
    uploadButton: document.querySelector("[data-upload-trigger]"),
    createFolderButton: document.querySelector("[data-create-folder]"),
    folderDialog: document.querySelector("[data-folder-dialog]"),
    folderForm: document.querySelector("[data-folder-form]"),
    folderError: document.querySelector("[data-folder-error]"),
    itemDialog: document.querySelector("[data-item-dialog]"),
    itemForm: document.querySelector("[data-item-form]"),
    itemError: document.querySelector("[data-item-error]"),
    itemName: document.querySelector("#item-name"),
    itemDestination: document.querySelector("#item-destination"),
    deleteDialog: document.querySelector("[data-delete-dialog]"),
    deleteForm: document.querySelector("[data-delete-form]"),
    deleteDescription: document.querySelector("[data-delete-description]"),
    deleteError: document.querySelector("[data-delete-error]"),
    recursiveLabel: document.querySelector("[data-recursive-label]"),
    recursiveConfirm: document.querySelector("[data-recursive-confirm]"),
    menuButton: document.querySelector("[data-open-sidebar]"),
    closeSidebarButton: document.querySelector("[data-close-sidebar]"),
};

const navigationButtons = [...document.querySelectorAll("[data-view]")];
const layoutButtons = [...document.querySelectorAll("[data-layout]")];
const adminTabButtons = [...document.querySelectorAll("[data-admin-tab]")];
const adminViews = [...document.querySelectorAll("[data-admin-view]")];
let currentUser = null;
let currentScope = "personal";
let currentPath = "";
let currentItems = [];
let selectedItem = null;
let selectedAction = "move";
let currentLayout = "list";
let signupMode = "disabled";
let adminUsers = [];
let selectedAdminUser = null;

class ApiError extends Error {
    constructor(message, status) {
        super(message);
        this.status = status;
    }
}

async function apiRequest(path, options = {}) {
    const response = await fetch(`${API_ROOT}${path}`, {
        credentials: "same-origin",
        ...options,
    });
    if (response.status === 204) return null;

    const contentType = response.headers.get("content-type") || "";
    if (!contentType.toLocaleLowerCase("en-US").includes("application/json")) {
        if (response.status === 401 && !path.includes("/auth/login")) showLogin();
        throw new ApiError(INVALID_API_RESPONSE_MESSAGE, response.status);
    }

    let body;
    try {
        body = await response.json();
    } catch {
        throw new ApiError(INVALID_API_RESPONSE_MESSAGE, response.status);
    }
    if (!response.ok) {
        if (response.status === 401 && !path.includes("/auth/login")) showLogin();
        const message = typeof body?.detail === "string" ? body.detail : "";
        const safeMessage = /<\/?[a-z][^>]*>/i.test(message)
            ? INVALID_API_RESPONSE_MESSAGE
            : message.slice(0, 500);
        throw new ApiError(safeMessage || "La requête a échoué.", response.status);
    }
    return body;
}

function showLogin(message = "") {
    currentUser = null;
    elements.app.hidden = true;
    elements.auth.hidden = false;
    elements.loginForm.hidden = false;
    elements.registrationForm.hidden = true;
    elements.registrationLink.hidden = signupMode === "disabled";
    elements.loginForm.reset();
    elements.loginForm.querySelector("[name=password]").value = "";
    elements.loginError.textContent = message;
    elements.loginForm.querySelector("[name=username]").focus();
}

function showWorkspace(user) {
    currentUser = user;
    currentScope = "personal";
    currentPath = "";
    elements.search.value = "";
    navigationButtons.forEach((button) => {
        const selected = button.dataset.view === "files";
        button.classList.toggle("is-active", selected);
        if (selected) button.setAttribute("aria-current", "page");
        else button.removeAttribute("aria-current");
    });
    elements.auth.hidden = true;
    elements.app.hidden = false;
    elements.pageHeading.hidden = false;
    elements.fileBrowser.hidden = false;
    elements.privacyNote.hidden = false;
    elements.adminPanel.hidden = true;
    elements.adminNav.hidden = !user.is_admin;
    elements.username.textContent = user.display_name;
    elements.userRole.textContent = user.is_admin ? "Administrateur" : "Espace privé";
    elements.userInitials.textContent = user.display_name
        .split(/\s+/)
        .slice(0, 2)
        .map((part) => part[0])
        .join("")
        .toLocaleUpperCase("fr-FR");
    elements.connectionLabel.textContent = "Serveur personnel";
    elements.connectionState.textContent = "Connecté";
    elements.apiBadge.lastChild.textContent = "Connecté";
    elements.uploadButton.disabled = false;
    elements.createFolderButton.disabled = false;
    loadDirectory();
}

function currentTitle() {
    return currentScope === "shared" ? "Partagés" : "Mes fichiers";
}

function setScope(scope) {
    elements.pageHeading.hidden = false;
    elements.fileBrowser.hidden = false;
    elements.privacyNote.hidden = false;
    elements.adminPanel.hidden = true;
    currentScope = scope;
    currentPath = "";
    elements.pageTitle.textContent = currentTitle();
    elements.pageDescription.textContent = scope === "shared"
        ? "Fichiers accessibles dans l’espace partagé public."
        : "Retrouvez ici les fichiers de votre espace privé.";
    elements.location.textContent = currentTitle();
    elements.uploadButton.disabled = scope === "shared" && !currentUser.is_admin;
    elements.createFolderButton.disabled = scope === "shared" && !currentUser.is_admin;
    navigationButtons.forEach((button) => {
        const active = button.dataset.view === (scope === "shared" ? "shared" : "files");
        button.classList.toggle("is-active", active);
        if (active) button.setAttribute("aria-current", "page");
        else button.removeAttribute("aria-current");
    });
    closeSidebar();
    loadDirectory();
}

function showAdminPanel() {
    if (!currentUser?.is_admin) return;
    elements.pageHeading.hidden = true;
    elements.fileBrowser.hidden = true;
    elements.privacyNote.hidden = true;
    elements.adminPanel.hidden = false;
    navigationButtons.forEach((button) => {
        const selected = button.dataset.view === "admin";
        button.classList.toggle("is-active", selected);
        if (selected) button.setAttribute("aria-current", "page");
        else button.removeAttribute("aria-current");
    });
    closeSidebar();
    loadAdminView("dashboard");
}

async function loadAdminView(name) {
    adminTabButtons.forEach((button) => {
        const selected = button.dataset.adminTab === name;
        button.classList.toggle("is-active", selected);
        if (selected) button.setAttribute("aria-current", "page");
        else button.removeAttribute("aria-current");
    });
    adminViews.forEach((view) => {
        view.hidden = view.dataset.adminView !== name;
    });
    elements.adminStatus.textContent = "Chargement…";
    try {
        if (name === "dashboard") await loadAdminDashboard();
        if (name === "users") await loadAdminUsers();
        if (name === "permissions") await loadPermissionEditor();
        if (name === "storage") await loadAdminStorageOptions();
        if (name === "settings") await loadAdminSettings();
        if (name === "audit") await loadAdminAudit();
        elements.adminStatus.textContent = "";
    } catch (error) {
        elements.adminStatus.textContent = error.message;
    }
}

async function loadAdminDashboard() {
    const [dashboard, server] = await Promise.all([
        apiRequest("/admin/dashboard"),
        apiRequest("/admin/status"),
    ]);
    document.querySelector("[data-metric-users]").textContent = dashboard.users_total;
    document.querySelector("[data-metric-active]").textContent = dashboard.users_active;
    document.querySelector("[data-metric-pending]").textContent = dashboard.registrations_pending;
    document.querySelector("[data-metric-storage]").textContent = formatSize(dashboard.storage_bytes_used, false);
    document.querySelector("[data-metric-items]").textContent = `${dashboard.storage_items} fichiers`;
    document.querySelector("[data-server-status]").textContent = "Serveur actif";
    document.querySelector("[data-server-bind]").textContent = `${server.bind_address}:${server.port}`;
    document.querySelector("[data-server-version]").textContent = `Version ${server.version}`;
    elements.adminPanel.querySelector("[data-admin-version]").textContent = `v${server.version}`;
    elements.pendingCount.textContent = dashboard.registrations_pending
        ? `(${dashboard.registrations_pending})`
        : "";
}

function makeAdminAction(label, action, user) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = action === "archive" ? "admin-action admin-action-danger" : "admin-action";
    button.textContent = label;
    button.dataset.adminAction = action;
    button.dataset.userId = user.id;
    return button;
}

function appendAdminCell(row, value, className = "") {
    const cell = document.createElement("td");
    if (className) cell.className = className;
    cell.textContent = value;
    row.append(cell);
    return cell;
}

function displayUserStatus(user) {
    if (user.deleted_at) return "Archivé";
    if (user.approval_status === "pending") return "En attente";
    if (user.approval_status === "rejected") return "Refusé";
    if (!user.is_active) return "Suspendu";
    return user.is_admin ? "Administrateur" : "Actif";
}

async function loadAdminUsers() {
    adminUsers = await apiRequest("/admin/users");
    elements.adminUsers.replaceChildren();
    for (const user of adminUsers) {
        const row = document.createElement("tr");
        const accountCell = appendAdminCell(row, "", "admin-account-cell");
        const username = document.createElement("strong");
        username.textContent = user.display_name;
        const handle = document.createElement("span");
        handle.textContent = `@${user.username}`;
        accountCell.append(username, handle);
        appendAdminCell(row, displayUserStatus(user));
        appendAdminCell(row, formatDate(user.last_login_at));
        appendAdminCell(row, formatDate(user.created_at));
        appendAdminCell(row, formatSize(user.storage_bytes_used, false));
        const actionCell = document.createElement("td");
        actionCell.className = "admin-actions-cell";
        if (!user.deleted_at) {
            actionCell.append(makeAdminAction("Modifier", "edit", user));
            if (user.approval_status === "pending") {
                actionCell.append(
                    makeAdminAction("Approuver", "approve", user),
                    makeAdminAction("Refuser", "reject", user),
                );
            } else {
                actionCell.append(makeAdminAction(user.is_active ? "Suspendre" : "Réactiver", "toggle", user));
            }
            if (user.id !== currentUser.id) actionCell.append(makeAdminAction("Archiver", "archive", user));
        }
        row.append(actionCell);
        elements.adminUsers.append(row);
    }
    elements.pendingCount.textContent = adminUsers.some((user) => user.approval_status === "pending")
        ? `(${adminUsers.filter((user) => user.approval_status === "pending").length})`
        : "";
}

async function loadPermissionEditor() {
    const eligibleUsers = adminUsers.length
        ? adminUsers.filter((user) => !user.is_admin && !user.deleted_at)
        : (adminUsers = await apiRequest("/admin/users"), adminUsers.filter((user) => !user.is_admin && !user.deleted_at));
    const previousValue = elements.permissionUser.value;
    elements.permissionUser.replaceChildren();
    for (const user of eligibleUsers) {
        const option = document.createElement("option");
        option.value = user.id;
        option.textContent = `${user.display_name} (@${user.username})`;
        elements.permissionUser.append(option);
    }
    if (eligibleUsers.length === 0) {
        elements.permissionOptions.replaceChildren();
        elements.permissionError.textContent = "Aucun compte standard à configurer.";
        return;
    }
    elements.permissionError.textContent = "";
    if (eligibleUsers.some((user) => String(user.id) === previousValue)) {
        elements.permissionUser.value = previousValue;
    }
    const [catalog, assigned] = await Promise.all([
        apiRequest("/admin/permissions/catalog"),
        apiRequest(`/admin/users/${elements.permissionUser.value}/permissions`),
    ]);
    renderPermissionOptions(catalog, new Set(assigned.permissions));
}

function renderPermissionOptions(catalog, assigned) {
    elements.permissionOptions.replaceChildren();
    for (const [permission, description] of Object.entries(catalog)) {
        const label = document.createElement("label");
        label.className = "permission-option";
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.value = permission;
        checkbox.checked = assigned.has(permission);
        const text = document.createElement("span");
        const title = document.createElement("strong");
        title.textContent = permission;
        const detail = document.createElement("small");
        detail.textContent = description;
        text.append(title, detail);
        label.append(checkbox, text);
        elements.permissionOptions.append(label);
    }
}

async function loadAdminStorageOptions() {
    if (!adminUsers.length) adminUsers = await apiRequest("/admin/users");
    const previous = elements.storageOwner.value;
    elements.storageOwner.replaceChildren();
    const sharedOption = document.createElement("option");
    sharedOption.value = "shared";
    sharedOption.textContent = "Partagé public";
    elements.storageOwner.append(sharedOption);
    for (const user of adminUsers.filter((entry) => !entry.deleted_at)) {
        const option = document.createElement("option");
        option.value = String(user.id);
        option.textContent = `${user.display_name} (@${user.username})`;
        elements.storageOwner.append(option);
    }
    if ([...elements.storageOwner.options].some((option) => option.value === previous)) {
        elements.storageOwner.value = previous;
    }
    await loadAdminStorage();
}

async function loadAdminStorage() {
    const selected = elements.storageOwner.value;
    const shared = selected === "shared";
    const query = new URLSearchParams(shared
        ? { scope: "shared" }
        : { scope: "personal", owner: adminUsers.find((user) => String(user.id) === selected)?.username || "" });
    const response = await apiRequest(`/files?${query}`);
    elements.adminStorage.replaceChildren();
    for (const item of response.items) {
        const row = document.createElement("tr");
        appendAdminCell(row, item.name);
        appendAdminCell(row, item.is_directory ? "Dossier" : item.media_type);
        appendAdminCell(row, formatSize(item.size_bytes, item.is_directory));
        appendAdminCell(row, formatDate(item.modified_at));
        elements.adminStorage.append(row);
    }
    if (response.items.length === 0) {
        const row = document.createElement("tr");
        const cell = appendAdminCell(row, "Aucun élément dans cet espace.");
        cell.colSpan = 4;
        elements.adminStorage.append(row);
    }
}

async function loadAdminSettings() {
    const settings = await apiRequest("/admin/settings");
    elements.serverSettingsForm.elements.signup_mode.value = settings.signup_mode;
    elements.serverSettingsForm.elements.max_upload_mib.value = Math.ceil(settings.max_upload_size_bytes / (1024 * 1024));
    elements.readonlySettings.textContent = `Écoute ${settings.bind_address}:${settings.server_port} · Session ${Math.round(settings.session_ttl_seconds / 60)} min · Cookie Secure ${settings.cookie_secure ? "oui" : "non"}`;
}

async function loadAdminAudit() {
    const events = await apiRequest("/admin/audit?limit=100");
    elements.adminAudit.replaceChildren();
    for (const event of events) {
        const row = document.createElement("tr");
        appendAdminCell(row, formatDate(event.created_at));
        appendAdminCell(row, event.event);
        appendAdminCell(row, event.actor_username || "Système");
        appendAdminCell(row, event.target_username || "—");
        appendAdminCell(row, JSON.stringify(event.details));
        elements.adminAudit.append(row);
    }
    if (events.length === 0) {
        const row = document.createElement("tr");
        const cell = appendAdminCell(row, "Aucun événement enregistré.");
        cell.colSpan = 5;
        elements.adminAudit.append(row);
    }
}

function directoryQuery(path = currentPath) {
    const query = new URLSearchParams({ scope: currentScope, path });
    return query.toString();
}

async function loadDirectory() {
    elements.status.textContent = "Chargement…";
    try {
        const result = await apiRequest(`/files?${directoryQuery()}`);
        currentItems = result.items;
        renderItems();
        renderBreadcrumb(result.path);
        elements.location.textContent = result.path || currentTitle();
        elements.status.textContent = `${currentItems.length} élément${currentItems.length === 1 ? "" : "s"}`;
    } catch (error) {
        if (error.status !== 401) elements.status.textContent = error.message;
        renderEmpty("Impossible de charger ce dossier", error.message);
    }
}

function filteredItems() {
    const search = elements.search.value.trim().toLocaleLowerCase("fr-FR");
    if (!search) return currentItems;
    return currentItems.filter((item) => item.name.toLocaleLowerCase("fr-FR").includes(search));
}

function formatSize(bytes, isDirectory) {
    if (isDirectory) return "—";
    if (bytes < 1024) return `${bytes} o`;
    const units = ["Ko", "Mo", "Go", "To"];
    let value = bytes / 1024;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
        value /= 1024;
        unit += 1;
    }
    return `${new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 }).format(value)} ${units[unit]}`;
}

function formatDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
        timeStyle: "short",
    }).format(date);
}

function actionButton(label, action, item, extraClass = "") {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `item-action ${extraClass}`.trim();
    button.textContent = label;
    button.dataset.itemAction = action;
    button.dataset.path = item.path;
    button.dataset.kind = item.kind;
    button.setAttribute("aria-label", `${label} : ${item.name}`);
    return button;
}

function createItemName(item) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "item-name-button";
    button.dataset.itemAction = item.is_directory ? "open" : "download";
    button.dataset.path = item.path;
    button.dataset.kind = item.kind;
    const icon = document.createElement("span");
    icon.className = item.is_directory ? "item-icon folder-icon" : "item-icon file-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = item.is_directory ? "▰" : "▤";
    const name = document.createElement("span");
    name.className = "item-name-text";
    name.textContent = item.name;
    button.append(icon, name);
    return button;
}

function displayAdminUserActionError(message) {
    elements.adminStatus.textContent = message;
}

async function handleAdminUserAction(event) {
    const button = event.target.closest("[data-admin-action]");
    if (!button) return;
    const user = adminUsers.find((entry) => String(entry.id) === button.dataset.userId);
    if (!user) return;

    try {
        if (button.dataset.adminAction === "edit") {
            selectedAdminUser = user;
            elements.adminEditForm.elements.display_name.value = user.display_name;
            elements.adminEditForm.elements.password.value = "";
            elements.adminEditForm.elements.is_admin.checked = user.is_admin;
            elements.adminEditError.textContent = "";
            elements.adminEditDialog.showModal();
            return;
        }
        if (button.dataset.adminAction === "archive") {
            selectedAdminUser = user;
            elements.adminArchiveDescription.textContent = `Le compte @${user.username} sera archivé. Son dossier personnel sera conservé.`;
            elements.adminArchiveError.textContent = "";
            elements.adminArchiveDialog.showModal();
            return;
        }
        if (button.dataset.adminAction === "toggle") {
            await apiRequest(`/admin/users/${user.id}/status`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ active: !user.is_active }),
            });
        }
        if (button.dataset.adminAction === "approve" || button.dataset.adminAction === "reject") {
            await apiRequest(`/admin/users/${user.id}/approval`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ approved: button.dataset.adminAction === "approve" }),
            });
        }
        await loadAdminUsers();
        elements.adminStatus.textContent = "Compte mis à jour.";
    } catch (error) {
        displayAdminUserActionError(error.message);
    }
}

function renderRow(item) {
    const row = document.createElement("tr");
    const nameCell = document.createElement("td");
    nameCell.append(createItemName(item));
    const dateCell = document.createElement("td");
    dateCell.textContent = formatDate(item.modified_at);
    const sizeCell = document.createElement("td");
    sizeCell.textContent = formatSize(item.size_bytes, item.is_directory);
    const typeCell = document.createElement("td");
    typeCell.textContent = item.is_directory ? "Dossier" : item.media_type;
    typeCell.className = "type-cell";
    const actionsCell = document.createElement("td");
    actionsCell.className = "item-actions-cell";
    actionsCell.append(
        actionButton("Organiser", "edit", item),
        actionButton("Supprimer", "delete", item, "item-action-danger"),
    );
    row.append(nameCell, dateCell, sizeCell, typeCell, actionsCell);
    return row;
}

function renderCard(item) {
    const card = document.createElement("article");
    card.className = "file-card";
    const openButton = createItemName(item);
    openButton.classList.add("file-card-open");
    const detail = document.createElement("span");
    detail.className = "file-card-detail";
    detail.textContent = item.is_directory ? "Dossier" : formatSize(item.size_bytes, false);
    const date = document.createElement("span");
    date.className = "file-card-date";
    date.textContent = formatDate(item.modified_at);
    const actions = document.createElement("div");
    actions.className = "file-card-actions";
    actions.append(
        actionButton("Organiser", "edit", item),
        actionButton("Supprimer", "delete", item, "item-action-danger"),
    );
    card.append(openButton, detail, date, actions);
    return card;
}

function renderEmpty(title, description) {
    elements.fileList.replaceChildren();
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 5;
    const empty = document.createElement("div");
    empty.className = "empty-state";
    const kicker = document.createElement("p");
    kicker.className = "empty-kicker";
    kicker.textContent = "ESPACE DE STOCKAGE";
    const heading = document.createElement("h2");
    heading.textContent = title;
    const message = document.createElement("p");
    message.className = "empty-description";
    message.textContent = description;
    empty.append(kicker, heading, message);
    cell.append(empty);
    row.append(cell);
    elements.fileList.append(row);
    const gridEmpty = document.createElement("div");
    gridEmpty.className = "empty-state grid-empty-state";
    const gridKicker = document.createElement("p");
    gridKicker.className = "empty-kicker";
    gridKicker.textContent = "ESPACE DE STOCKAGE";
    const gridHeading = document.createElement("h2");
    gridHeading.textContent = title;
    const gridMessage = document.createElement("p");
    gridMessage.className = "empty-description";
    gridMessage.textContent = description;
    gridEmpty.append(gridKicker, gridHeading, gridMessage);
    elements.fileGrid.replaceChildren(gridEmpty);
    elements.itemCount.textContent = "0 élément";
}

function renderItems() {
    const items = filteredItems();
    elements.itemCount.textContent = `${items.length} élément${items.length === 1 ? "" : "s"}`;
    if (items.length === 0) {
        renderEmpty(
            elements.search.value ? "Aucun résultat" : "Ce dossier est vide",
            elements.search.value ? "Essayez un autre terme de recherche." : "Les fichiers de ce dossier apparaîtront ici.",
        );
        return;
    }
    elements.fileList.replaceChildren(...items.map(renderRow));
    elements.fileGrid.replaceChildren(...items.map(renderCard));
}

function renderBreadcrumb(path) {
    elements.breadcrumb.replaceChildren();
    const segments = path ? path.split("/") : [];
    const rootButton = document.createElement("button");
    rootButton.type = "button";
    rootButton.textContent = currentTitle();
    rootButton.dataset.breadcrumbPath = "";
    elements.breadcrumb.append(rootButton);

    let accumulated = "";
    segments.forEach((segment, index) => {
        const separator = document.createElement("span");
        separator.className = "breadcrumb-divider";
        separator.textContent = "/";
        const crumb = document.createElement("button");
        crumb.type = "button";
        crumb.textContent = segment;
        accumulated = accumulated ? `${accumulated}/${segment}` : segment;
        crumb.dataset.breadcrumbPath = accumulated;
        if (index === segments.length - 1) crumb.setAttribute("aria-current", "page");
        elements.breadcrumb.append(separator, crumb);
    });
}

function closeSidebar() {
    document.body.classList.remove("sidebar-open");
    elements.menuButton.setAttribute("aria-expanded", "false");
}

function openSidebar() {
    document.body.classList.add("sidebar-open");
    elements.menuButton.setAttribute("aria-expanded", "true");
}

function showDialog(dialog, errorElement) {
    errorElement.textContent = "";
    dialog.showModal();
}

async function handleItemAction(event) {
    const button = event.target.closest("[data-item-action]");
    if (!button) return;
    const { itemAction, path, kind } = button.dataset;
    if (itemAction === "open") {
        currentPath = path;
        await loadDirectory();
    } else if (itemAction === "download") {
        const query = new URLSearchParams({ scope: currentScope, path });
        window.location.assign(`${API_ROOT}/files/download?${query}`);
    } else if (itemAction === "edit") {
        selectedItem = currentItems.find((item) => item.path === path);
        if (!selectedItem) return;
        selectedAction = "move";
        elements.itemName.value = selectedItem.name;
        elements.itemDestination.value = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
        showDialog(elements.itemDialog, elements.itemError);
        elements.itemName.focus();
    } else if (itemAction === "delete") {
        selectedItem = currentItems.find((item) => item.path === path);
        if (!selectedItem) return;
        elements.deleteDescription.textContent = kind === "directory"
            ? `Le dossier « ${selectedItem.name} » et tout son contenu seront supprimés définitivement.`
            : `Le fichier « ${selectedItem.name} » sera supprimé définitivement.`;
        elements.recursiveLabel.hidden = kind !== "directory";
        elements.recursiveConfirm.checked = false;
        showDialog(elements.deleteDialog, elements.deleteError);
    }
}

async function refreshAfter(actionLabel) {
    await loadDirectory();
    elements.status.textContent = actionLabel;
}

elements.loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    elements.loginError.textContent = "";
    const formData = new FormData(elements.loginForm);
    try {
        const user = await apiRequest("/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                username: formData.get("username"),
                password: formData.get("password"),
            }),
        });
        elements.loginForm.reset();
        showWorkspace(user);
    } catch (error) {
        elements.loginForm.querySelector("[name=password]").value = "";
        elements.loginError.textContent = error.message;
    }
});

elements.showRegistration.addEventListener("click", () => {
    elements.loginForm.hidden = true;
    elements.registrationLink.hidden = true;
    elements.registrationForm.hidden = false;
    elements.registrationError.textContent = "";
    elements.registrationResult.textContent = "";
    elements.registrationForm.querySelector("[name=username]").focus();
});

elements.backToLogin.addEventListener("click", () => {
    elements.registrationForm.hidden = true;
    elements.loginForm.hidden = false;
    elements.registrationLink.hidden = signupMode === "disabled";
    elements.registrationError.textContent = "";
    elements.registrationResult.textContent = "";
});

elements.registrationForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    elements.registrationError.textContent = "";
    elements.registrationResult.textContent = "";
    const values = new FormData(elements.registrationForm);
    try {
        const result = await apiRequest("/auth/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                username: values.get("username"),
                display_name: values.get("display_name"),
                password: values.get("password"),
            }),
        });
        elements.registrationForm.reset();
        if (result.status === "approved") {
            elements.registrationForm.hidden = true;
            elements.loginForm.hidden = false;
            elements.loginError.textContent = result.message;
            elements.registrationLink.hidden = signupMode === "disabled";
        } else {
            elements.registrationResult.textContent = result.message;
        }
    } catch (error) {
        elements.registrationError.textContent = error.message;
    }
});

document.querySelector("[data-logout]").addEventListener("click", async () => {
    try {
        await apiRequest("/auth/logout", { method: "POST" });
        showLogin("Vous êtes déconnecté.");
    } catch (error) {
        elements.status.textContent = `Déconnexion impossible : ${error.message}`;
    }
});

navigationButtons.forEach((button) => {
    button.addEventListener("click", () => {
        if (button.dataset.view === "admin") showAdminPanel();
        else setScope(button.dataset.view === "shared" ? "shared" : "personal");
    });
});

adminTabButtons.forEach((button) => {
    button.addEventListener("click", () => loadAdminView(button.dataset.adminTab));
});

elements.adminPanel.addEventListener("click", handleAdminUserAction);

document.querySelector("[data-admin-refresh]").addEventListener("click", () => loadAdminView("dashboard"));

document.querySelector("[data-admin-create-user]").addEventListener("click", () => {
    elements.adminUserForm.reset();
    elements.adminUserError.textContent = "";
    elements.adminUserDialog.showModal();
    elements.adminUserForm.elements.username.focus();
});

document.querySelector("[data-cancel-admin-user]").addEventListener("click", () => elements.adminUserDialog.close());
document.querySelector("[data-cancel-admin-edit]").addEventListener("click", () => elements.adminEditDialog.close());
document.querySelector("[data-cancel-admin-archive]").addEventListener("click", () => elements.adminArchiveDialog.close());

elements.adminUserForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = new FormData(elements.adminUserForm);
    try {
        await apiRequest("/admin/users", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                username: values.get("username"),
                display_name: values.get("display_name"),
                password: values.get("password"),
                is_admin: values.has("is_admin"),
            }),
        });
        elements.adminUserDialog.close();
        await loadAdminUsers();
        elements.adminStatus.textContent = "Compte créé.";
    } catch (error) {
        elements.adminUserError.textContent = error.message;
    }
});

elements.adminEditForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selectedAdminUser) return;
    const values = new FormData(elements.adminEditForm);
    const payload = {
        display_name: values.get("display_name"),
        is_admin: values.has("is_admin"),
    };
    if (values.get("password")) payload.password = values.get("password");
    try {
        await apiRequest(`/admin/users/${selectedAdminUser.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        elements.adminEditDialog.close();
        await loadAdminUsers();
        elements.adminStatus.textContent = "Compte modifié.";
    } catch (error) {
        elements.adminEditError.textContent = error.message;
    }
});

elements.adminArchiveForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selectedAdminUser) return;
    try {
        await apiRequest(`/admin/users/${selectedAdminUser.id}`, { method: "DELETE" });
        elements.adminArchiveDialog.close();
        await loadAdminUsers();
        elements.adminStatus.textContent = "Compte archivé; son espace disque est conservé.";
    } catch (error) {
        elements.adminArchiveError.textContent = error.message;
    }
});

elements.permissionUser.addEventListener("change", async () => {
    try {
        const [catalog, assigned] = await Promise.all([
            apiRequest("/admin/permissions/catalog"),
            apiRequest(`/admin/users/${elements.permissionUser.value}/permissions`),
        ]);
        renderPermissionOptions(catalog, new Set(assigned.permissions));
    } catch (error) {
        elements.permissionError.textContent = error.message;
    }
});

elements.permissionForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const permissions = [...elements.permissionOptions.querySelectorAll("input:checked")]
        .map((checkbox) => checkbox.value);
    try {
        await apiRequest(`/admin/users/${elements.permissionUser.value}/permissions`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ permissions }),
        });
        elements.permissionError.textContent = "Permissions enregistrées.";
    } catch (error) {
        elements.permissionError.textContent = error.message;
    }
});

elements.storageOwner.addEventListener("change", () => loadAdminStorage().catch((error) => {
    elements.adminStatus.textContent = error.message;
}));

elements.serverSettingsForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = new FormData(elements.serverSettingsForm);
    try {
        await apiRequest("/admin/settings", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                signup_mode: values.get("signup_mode"),
                max_upload_size_bytes: Number(values.get("max_upload_mib")) * 1024 * 1024,
            }),
        });
        await loadAdminSettings();
        elements.settingsError.textContent = "Paramètres enregistrés.";
    } catch (error) {
        elements.settingsError.textContent = error.message;
    }
});

elements.breadcrumb.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-breadcrumb-path]");
    if (!button) return;
    currentPath = button.dataset.breadcrumbPath;
    await loadDirectory();
});

elements.fileList.addEventListener("click", handleItemAction);
elements.fileGrid.addEventListener("click", handleItemAction);
elements.search.addEventListener("input", renderItems);

layoutButtons.forEach((button) => {
    button.addEventListener("click", () => {
        currentLayout = button.dataset.layout;
        layoutButtons.forEach((choice) => {
            const selected = choice === button;
            choice.classList.toggle("is-selected", selected);
            choice.setAttribute("aria-pressed", String(selected));
        });
        document.querySelector(".table-scroll").hidden = currentLayout !== "list";
        elements.fileGrid.hidden = currentLayout !== "grid";
    });
});

elements.uploadButton.addEventListener("click", () => elements.filePicker.click());
elements.filePicker.addEventListener("change", async () => {
    const file = elements.filePicker.files[0];
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file, file.name);
    const query = new URLSearchParams({ scope: currentScope, path: currentPath });
    elements.status.textContent = "Envoi en cours…";
    try {
        await apiRequest(`/files/upload?${query}`, { method: "POST", body: formData });
        await refreshAfter("Fichier envoyé.");
    } catch (error) {
        elements.status.textContent = error.message;
    } finally {
        elements.filePicker.value = "";
    }
});

elements.createFolderButton.addEventListener("click", () => {
    elements.folderForm.reset();
    showDialog(elements.folderDialog, elements.folderError);
    elements.folderForm.querySelector("[name=name]").focus();
});

elements.folderForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formData = new FormData(elements.folderForm);
    try {
        await apiRequest(`/files/folders?scope=${currentScope}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ parent_path: currentPath, name: formData.get("name") }),
        });
        elements.folderDialog.close();
        await refreshAfter("Dossier créé.");
    } catch (error) {
        elements.folderError.textContent = error.message;
    }
});

elements.itemForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selectedItem) return;
    const formData = new FormData(elements.itemForm);
    try {
        await apiRequest(`/files/items?scope=${currentScope}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                source_path: selectedItem.path,
                destination_directory: formData.get("destination").trim(),
                new_name: formData.get("name").trim(),
            }),
        });
        elements.itemDialog.close();
        await refreshAfter("Élément déplacé ou renommé.");
    } catch (error) {
        elements.itemError.textContent = error.message;
    }
});

elements.deleteForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selectedItem) return;
    try {
        await apiRequest(`/files/items?scope=${currentScope}`, {
            method: "DELETE",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                path: selectedItem.path,
                recursive: elements.recursiveConfirm.checked,
            }),
        });
        elements.deleteDialog.close();
        await refreshAfter("Élément supprimé.");
    } catch (error) {
        elements.deleteError.textContent = error.message;
    }
});

document.querySelector("[data-cancel-folder]").addEventListener("click", () => elements.folderDialog.close());
document.querySelector("[data-cancel-item]").addEventListener("click", () => elements.itemDialog.close());
document.querySelector("[data-cancel-delete]").addEventListener("click", () => elements.deleteDialog.close());
elements.menuButton.addEventListener("click", openSidebar);
elements.closeSidebarButton.addEventListener("click", closeSidebar);

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeSidebar();
    if (event.key === "/" && !elements.auth.hidden && document.activeElement !== elements.search) {
        event.preventDefault();
        elements.search.focus();
    }
});

async function initialize() {
    try {
        const user = await apiRequest("/auth/me");
        showWorkspace(user);
    } catch (error) {
        if (error.status !== 401) showLogin(error.message);
        else showLogin();
    }
}

initialize();