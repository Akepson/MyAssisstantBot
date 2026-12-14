"use strict";

const API_BASE = "/api/v1";
const state = {
  apiToken: null,
  conversationId: null,
  conversations: [],
  memories: [],
  memoryDatabaseAvailable: false,
  persistenceSettings: null,
  active: false,
  settingBusy: false,
  abortController: null,
};

const elements = {
  authForm: document.getElementById("auth-form"),
  authPanel: document.getElementById("auth-form"),
  authTokenInput: document.getElementById("auth-token-input"),
  authHelp: document.getElementById("auth-help"),
  authSubmitButton: document.getElementById("auth-submit-button"),
  authToggleButton: document.getElementById("auth-toggle-button"),
  statusDot: document.getElementById("status-dot"),
  connectionLabel: document.getElementById("connection-label"),
  modelSelect: document.getElementById("model-select"),
  newChatButton: document.getElementById("new-chat-button"),
  exportHistoryButton: document.getElementById("export-history-button"),
  clearHistoryButton: document.getElementById("clear-history-button"),
  conversationList: document.getElementById("conversation-list"),
  conversationCount: document.getElementById("conversation-count"),
  storageModeLabel: document.getElementById("storage-mode-label"),
  storageModeDescription: document.getElementById("storage-mode-description"),
  enableHistoryButton: document.getElementById("enable-history-button"),
  disableHistoryButton: document.getElementById("disable-history-button"),
  deleteLocalHistoryButton: document.getElementById("delete-local-history-button"),
  memoryPanel: document.getElementById("memory-panel"),
  memoryForm: document.getElementById("memory-form"),
  memoryContent: document.getElementById("memory-content"),
  memoryCategory: document.getElementById("memory-category"),
  memoryConsent: document.getElementById("memory-consent"),
  memorySaveButton: document.getElementById("memory-save-button"),
  memoryCount: document.getElementById("memory-count"),
  memoryList: document.getElementById("memory-list"),
  memoryExportButton: document.getElementById("memory-export-button"),
  memoryDeleteAllButton: document.getElementById("memory-delete-all-button"),
  messageList: document.getElementById("message-list"),
  welcomeCard: document.getElementById("welcome-card"),
  notice: document.getElementById("notice"),
  form: document.getElementById("composer-form"),
  messageInput: document.getElementById("message-input"),
  sendButton: document.getElementById("send-button"),
  stopButton: document.getElementById("stop-button"),
};

function setConnectionStatus(message, status) {
  elements.connectionLabel.textContent = message;
  elements.statusDot.className = "status-dot" + (status ? " " + status : "");
}

function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.apiToken) headers.set("Authorization", "Bearer " + state.apiToken);
  return fetch(url, { ...options, headers });
}

function requireAuthentication(message) {
  state.apiToken = null;
  state.conversationId = null;
  state.conversations = [];
  state.persistenceSettings = null;
  renderConversationList();
  elements.modelSelect.replaceChildren();
  const option = document.createElement("option");
  option.value = "";
  option.textContent = "Authentification requise";
  elements.modelSelect.append(option);
  elements.authPanel.hidden = false;
  elements.authHelp.textContent = message;
  elements.authTokenInput.value = "";
  elements.storageModeLabel.textContent = "Connexion requise";
  elements.storageModeLabel.dataset.mode = "";
  elements.storageModeDescription.textContent =
    "Connectez-vous pour consulter le mode de conservation actif.";
  elements.enableHistoryButton.hidden = true;
  elements.disableHistoryButton.hidden = true;
  elements.deleteLocalHistoryButton.hidden = true;
  state.memories = [];
  state.memoryDatabaseAvailable = false;
  renderMemories();
  elements.authToggleButton.hidden = true;
  setConnectionStatus("Authentification requise", "");
  updateControls();
}

function showNotice(message) {
  elements.notice.textContent = message;
  elements.notice.hidden = false;
}

function clearNotice() {
  elements.notice.textContent = "";
  elements.notice.hidden = true;
}

function updateControls() {
  const busy = state.active || state.settingBusy;
  const hasModels = Boolean(state.apiToken) && elements.modelSelect.options.length > 0
    && elements.modelSelect.value !== "";
  elements.messageInput.disabled = busy || !hasModels;
  elements.sendButton.disabled = busy || !hasModels
    || elements.messageInput.value.trim() === "";
  elements.modelSelect.disabled = busy || Boolean(state.conversationId) || !hasModels;
  elements.newChatButton.disabled = busy || !state.apiToken;
  const hasConversations = state.conversations.length > 0;
  elements.exportHistoryButton.disabled = busy || !state.apiToken || !hasConversations;
  elements.clearHistoryButton.disabled = busy || !state.apiToken || !hasConversations;
  const mode = state.persistenceSettings?.persistence_mode;
  elements.enableHistoryButton.hidden = !state.apiToken || mode !== "ephemeral";
  elements.disableHistoryButton.hidden = !state.apiToken || mode !== "local";
  elements.deleteLocalHistoryButton.hidden =
    !state.apiToken || state.persistenceSettings?.local_history_available !== true;
  elements.enableHistoryButton.disabled = busy;
  elements.disableHistoryButton.disabled = busy;
  elements.deleteLocalHistoryButton.disabled = busy;
  elements.memoryPanel.hidden = !state.apiToken;
  elements.memoryContent.disabled = busy || !state.apiToken;
  elements.memoryCategory.disabled = busy || !state.apiToken;
  elements.memoryConsent.disabled = busy || !state.apiToken;
  elements.memorySaveButton.disabled = busy || !state.apiToken
    || !elements.memoryContent.value.trim() || !elements.memoryConsent.checked;
  elements.memoryExportButton.disabled = busy || state.memories.length === 0;
  elements.memoryDeleteAllButton.disabled = busy || state.memories.length === 0;
  elements.authToggleButton.disabled = busy;
  elements.stopButton.hidden = !state.active;
  elements.conversationList.querySelectorAll("button").forEach((button) => {
    button.disabled = busy;
  });
}

function scrollToLatestMessage() {
  elements.messageList.scrollTop = elements.messageList.scrollHeight;
}

function resetConversationView() {
  state.conversationId = null;
  elements.messageList.replaceChildren(elements.welcomeCard);
  elements.welcomeCard.hidden = false;
  clearNotice();
  elements.messageInput.value = "";
  resizeComposer();
  updateControls();
}



function formatConversationDate(value) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "";
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(date);
}

function renderConversationList() {
  elements.conversationList.replaceChildren();
  elements.conversationCount.textContent = String(state.conversations.length);

  if (state.conversations.length === 0) {
    const empty = document.createElement("p");
    empty.className = "conversation-empty";
    empty.textContent = "Aucune discussion enregistrée.";
    elements.conversationList.append(empty);
    updateControls();
    return;
  }

  for (const conversation of state.conversations) {
    const row = document.createElement("div");
    row.className = "conversation-row";
    row.setAttribute("role", "listitem");

    const openButton = document.createElement("button");
    openButton.type = "button";
    openButton.className = "conversation-item";
    if (conversation.id === state.conversationId) {
      openButton.classList.add("conversation-item-active");
      openButton.setAttribute("aria-current", "page");
    }
    openButton.disabled = state.active;

    const title = document.createElement("span");
    title.className = "conversation-item-title";
    title.textContent = conversation.title;

    const meta = document.createElement("span");
    meta.className = "conversation-item-meta";
    meta.textContent = conversation.model + " · " + formatConversationDate(conversation.updated_at);

    openButton.append(title, meta);
    openButton.addEventListener("click", () => {
      void openConversation(conversation.id);
    });

    const renameButton = document.createElement("button");
    renameButton.type = "button";
    renameButton.className = "conversation-rename";
    renameButton.textContent = "✎";
    renameButton.setAttribute("aria-label", "Renommer la discussion : " + conversation.title);
    renameButton.title = "Renommer cette discussion";
    renameButton.disabled = state.active;
    renameButton.addEventListener("click", () => {
      void renameConversation(conversation.id, conversation.title);
    });

    const exportButton = document.createElement("button");
    exportButton.type = "button";
    exportButton.className = "conversation-export";
    exportButton.textContent = "↓";
    exportButton.setAttribute("aria-label", "Exporter la discussion : " + conversation.title);
    exportButton.title = "Exporter cette discussion";
    exportButton.disabled = state.active;
    exportButton.addEventListener("click", () => {
      void exportConversation(conversation.id);
    });

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "conversation-delete";
    deleteButton.textContent = "×";
    deleteButton.setAttribute("aria-label", "Supprimer la discussion : " + conversation.title);
    deleteButton.title = "Supprimer cette discussion";
    deleteButton.disabled = state.active;
    deleteButton.addEventListener("click", () => {
      void deleteConversation(conversation.id, conversation.title);
    });

    row.append(openButton, exportButton, renameButton, deleteButton);
    elements.conversationList.append(row);
  }
  updateControls();
}

async function loadConversations() {
  if (!state.apiToken) return;
  try {
    const response = await apiFetch(API_BASE + "/conversations", {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error(await apiErrorMessage(response));
    const payload = await response.json();
    state.conversations = Array.isArray(payload.conversations) ? payload.conversations : [];
    renderConversationList();
  } catch (error) {
    if (state.apiToken) {
      showNotice(error instanceof Error
        ? error.message
        : "Impossible de charger les discussions temporaires.");
    }
  }
}

function renderConversationDetail(conversation) {
  elements.messageList.replaceChildren();
  if (conversation.messages.length === 0) {
    elements.welcomeCard.hidden = false;
    elements.messageList.append(elements.welcomeCard);
    return;
  }

  elements.welcomeCard.hidden = true;
  for (const message of conversation.messages) {
    createMessage(message.role, message.content, false);
  }
  scrollToLatestMessage();
}

async function openConversation(conversationId) {
  if (state.active || conversationId === state.conversationId) return;
  state.active = true;
  updateControls();
  clearNotice();

  try {
    const response = await apiFetch(
      API_BASE + "/conversations/" + encodeURIComponent(conversationId),
      { headers: { Accept: "application/json" } },
    );
    if (!response.ok) throw new Error(await apiErrorMessage(response));
    const conversation = await response.json();

    state.conversationId = conversation.id;
    const hasModelOption = Array.from(elements.modelSelect.options)
      .some((option) => option.value === conversation.model);
    if (!hasModelOption) {
      const option = document.createElement("option");
      option.value = conversation.model;
      option.textContent = conversation.model;
      elements.modelSelect.append(option);
    }
    elements.modelSelect.value = conversation.model;
    renderConversationDetail(conversation);
    elements.messageInput.value = "";
    setConnectionStatus("Discussion chargée", "ready");
    await loadConversations();
  } catch (error) {
    showNotice(error instanceof Error
      ? error.message
      : "Impossible d’ouvrir cette discussion.");
  } finally {
    state.active = false;
    updateControls();
  }
}

async function renameConversation(conversationId, currentTitle) {
  if (state.active) return;

  const proposedTitle = window.prompt("Nouveau titre de la discussion :", currentTitle);
  if (proposedTitle === null) return;

  const title = proposedTitle.trim().replace(/\s+/g, " ");
  if (!title) {
    showNotice("Le titre ne peut pas être vide.");
    return;
  }
  if (title.length > 80) {
    showNotice("Le titre ne peut pas dépasser 80 caractères.");
    return;
  }
  if (title === currentTitle) return;

  state.active = true;
  updateControls();
  clearNotice();

  try {
    const response = await apiFetch(
      API_BASE + "/conversations/" + encodeURIComponent(conversationId),
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ title }),
      },
    );
    if (!response.ok) throw new Error(await apiErrorMessage(response));

    const renamed = await response.json();
    state.conversations = state.conversations.map((conversation) =>
      conversation.id === conversationId ? { ...conversation, ...renamed } : conversation
    );
    renderConversationList();
    setConnectionStatus("Discussion renommée", "ready");
  } catch (error) {
    showNotice(error instanceof Error
      ? error.message
      : "Impossible de renommer cette discussion.");
  } finally {
    state.active = false;
    updateControls();
  }
}

async function downloadExport(url, fallbackFilename) {
  const response = await apiFetch(url, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error(await apiErrorMessage(response));

  const disposition = response.headers.get("Content-Disposition") || "";
  const filenameMatch = /filename="([^"]+)"/i.exec(disposition);
  const filename = filenameMatch ? filenameMatch[1] : fallbackFilename;
  const file = await response.blob();
  const objectUrl = window.URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);
}

async function exportConversation(conversationId) {
  if (state.active) return;

  state.active = true;
  updateControls();
  clearNotice();
  try {
    await downloadExport(
      API_BASE + "/conversations/" + encodeURIComponent(conversationId) + "/export",
      "myassistant-conversation.json",
    );
    setConnectionStatus("Export de la discussion prêt", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible d’exporter cette discussion.");
  } finally {
    state.active = false;
    updateControls();
  }
}

async function exportAllConversations() {
  if (state.active || state.conversations.length === 0) return;

  state.active = true;
  updateControls();
  clearNotice();
  try {
    await downloadExport(
      API_BASE + "/conversations/export",
      "myassistant-conversations.json",
    );
    setConnectionStatus("Export de l’historique prêt", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible d’exporter l’historique.");
  } finally {
    state.active = false;
    updateControls();
  }
}

async function deleteAllConversations() {
  if (state.active || state.conversations.length === 0) return;

  const count = state.conversations.length;
  const localHistoryEnabled = state.persistenceSettings?.persistence_mode === "local";
  const scope = localHistoryEnabled
    ? " discussions et leurs messages enregistrés dans SQLite"
    : " discussions conservées dans la mémoire de cette session (les anciennes données SQLite ne seront pas supprimées)";
  const confirmed = window.confirm(
    "Effacer définitivement les " + count + scope +
    " ? Cette action est irréversible.",
  );
  if (!confirmed) return;

  state.active = true;
  updateControls();
  clearNotice();
  try {
    const response = await apiFetch(API_BASE + "/conversations", { method: "DELETE" });
    if (!response.ok) throw new Error(await apiErrorMessage(response));

    resetConversationView();
    await loadConversations();
    setConnectionStatus("Historique entièrement effacé", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible d’effacer l’historique.");
  } finally {
    state.active = false;
    updateControls();
  }
}

async function deleteConversation(conversationId, title) {
  if (state.active) return;
  if (!window.confirm("Supprimer cette discussion temporaire : " + title + " ?")) return;

  try {
    const response = await apiFetch(
      API_BASE + "/conversations/" + encodeURIComponent(conversationId),
      { method: "DELETE" },
    );
    if (!response.ok && response.status !== 404) {
      throw new Error(await apiErrorMessage(response));
    }

    if (state.conversationId === conversationId) resetConversationView();
    await loadConversations();
    setConnectionStatus("Discussion supprimée", "ready");
  } catch (error) {
    showNotice(error instanceof Error
      ? error.message
      : "Impossible de supprimer cette discussion.");
  }
}

function createMessage(role, content, pending) {
  const article = document.createElement("article");
  article.className = "message message-" + role;
  if (pending) article.classList.add("message-pending");

  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = role === "user" ? "Vous" : "Akepson";

  const body = document.createElement("p");
  body.className = "message-content";
  body.textContent = content;

  article.append(meta, body);
  elements.messageList.append(article);
  scrollToLatestMessage();
  return { article, body };
}

function resizeComposer() {
  elements.messageInput.style.height = "auto";
  elements.messageInput.style.height = Math.min(elements.messageInput.scrollHeight, 190) + "px";
  updateControls();
}

async function apiErrorMessage(response) {
  if (response.status === 401) {
    requireAuthentication("Jeton refusé. Vérifiez le jeton affiché dans le terminal du serveur.");
    return "Authentification requise : reconnectez-vous avec le jeton local.";
  }
  let payload;
  try {
    payload = await response.json();
  } catch {
    return "La requête a échoué (HTTP " + response.status + ").";
  }
  const detail = payload && payload.detail;
  if (detail && typeof detail === "object" && detail.message) return detail.message;
  if (typeof detail === "string") return detail;
  return "La requête a échoué (HTTP " + response.status + ").";
}

function renderPersistenceSettings(payload) {
  state.persistenceSettings = payload;
  const localHistoryEnabled = payload.persistence_mode === "local";
  elements.storageModeLabel.textContent = localHistoryEnabled
    ? "Historique local actif"
    : "Mode éphémère";
  elements.storageModeLabel.dataset.mode = payload.persistence_mode;
  const localHistoryAvailable = payload.local_history_available === true;
  elements.storageModeDescription.textContent = localHistoryEnabled
    ? "Les discussions terminées sont sauvegardées dans une base SQLite sur cet appareil. Désactiver l’historique arrête les prochaines lectures et écritures sans supprimer les données. Le bouton de suppression retire la base locale et désactive la persistance. SQLite n’est pas chiffrée par Akepson."
    : localHistoryAvailable
      ? "Aucune nouvelle conversation n’est écrite sur disque. Une ancienne base SQLite est conservée. Vous pouvez réactiver l’historique pour la consulter ou supprimer définitivement les données locales avec le bouton ci-dessous."
      : "Aucune nouvelle conversation n’est écrite sur disque et aucune base d’historique local n’est présente. Activer l’historique sauvegardera aussi les discussions actuellement ouvertes.";
  updateControls();
}

async function loadPersistenceSettings() {
  if (!state.apiToken) return;

  try {
    const response = await apiFetch(API_BASE + "/settings", {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error(await apiErrorMessage(response));

    const payload = await response.json();
    if (payload.persistence_mode !== "ephemeral" && payload.persistence_mode !== "local") {
      throw new Error("Le mode de conservation retourné par l’API est inconnu.");
    }
    renderPersistenceSettings(payload);
  } catch (error) {
    if (!state.apiToken) return;
    state.persistenceSettings = null;
    elements.storageModeLabel.textContent = "Indisponible";
    elements.storageModeLabel.dataset.mode = "";
    elements.storageModeDescription.textContent =
      error instanceof Error ? error.message : "Impossible de lire les réglages de confidentialité.";
    updateControls();
  }
}

function renderMemories() {
  elements.memoryList.replaceChildren();
  elements.memoryCount.textContent = String(state.memories.length);
  if (state.memories.length === 0) {
    const empty = document.createElement("p");
    empty.className = "conversation-empty";
    empty.textContent = state.apiToken ? "Aucune mémoire enregistrée." : "Connectez-vous pour charger les mémoires.";
    elements.memoryList.append(empty);
    updateControls();
    return;
  }
  const labels = { preference: "Préférence", personal_context: "Contexte personnel", project: "Projet", other: "Autre" };
  for (const memory of state.memories) {
    const article = document.createElement("article");
    article.className = "memory-item";
    article.setAttribute("role", "listitem");
    const content = document.createElement("p");
    content.className = "memory-item-content";
    content.textContent = memory.content;
    const meta = document.createElement("span");
    meta.className = "memory-item-meta";
    meta.textContent = (labels[memory.category] || "Autre") + " · confirmé le " + formatConversationDate(memory.consented_at);
    const actions = document.createElement("div");
    actions.className = "memory-item-actions";
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "button button-quiet";
    edit.textContent = "Modifier";
    edit.disabled = state.active || state.settingBusy;
    edit.addEventListener("click", () => { void editMemory(memory); });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "button button-quiet";
    remove.textContent = "Supprimer";
    remove.disabled = state.active || state.settingBusy;
    remove.addEventListener("click", () => { void deleteMemory(memory); });
    actions.append(edit, remove);
    article.append(content, meta, actions);
    elements.memoryList.append(article);
  }
  updateControls();
}

async function loadMemories() {
  if (!state.apiToken) return;
  try {
    const response = await apiFetch(API_BASE + "/memories", { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(await apiErrorMessage(response));
    const payload = await response.json();
    state.memories = Array.isArray(payload.memories) ? payload.memories : [];
    state.memoryDatabaseAvailable = payload.database_available === true;
    renderMemories();
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible de charger les mémoires.");
  }
}

async function saveMemory(event) {
  event.preventDefault();
  const content = elements.memoryContent.value.trim();
  if (!content || !elements.memoryConsent.checked || state.active || state.settingBusy) return;
  state.settingBusy = true;
  updateControls();
  clearNotice();
  try {
    const response = await apiFetch(API_BASE + "/memories", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ content, category: elements.memoryCategory.value, consent_confirmed: true }),
    });
    if (!response.ok) throw new Error(await apiErrorMessage(response));
    elements.memoryContent.value = "";
    elements.memoryConsent.checked = false;
    await loadMemories();
    setConnectionStatus("Mémoire enregistrée avec votre accord", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible d’enregistrer cette mémoire.");
  } finally {
    state.settingBusy = false;
    updateControls();
  }
}

async function editMemory(memory) {
  const content = window.prompt("Modifier cette mémoire :", memory.content);
  if (content === null) return;
  const normalized = content.trim();
  if (!normalized || normalized.length > 2000) {
    showNotice("La mémoire doit contenir entre 1 et 2000 caractères.");
    return;
  }
  if (!window.confirm("Confirmer cette modification de mémoire ?")) return;
  state.settingBusy = true;
  updateControls();
  try {
    const response = await apiFetch(API_BASE + "/memories/" + encodeURIComponent(memory.id), {
      method: "PUT",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ content: normalized, category: memory.category, consent_confirmed: true }),
    });
    if (!response.ok) throw new Error(await apiErrorMessage(response));
    await loadMemories();
    setConnectionStatus("Mémoire mise à jour", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible de modifier cette mémoire.");
  } finally {
    state.settingBusy = false;
    updateControls();
  }
}

async function deleteMemory(memory) {
  if (!window.confirm("Supprimer cette mémoire définitivement ?")) return;
  state.settingBusy = true;
  updateControls();
  try {
    const response = await apiFetch(API_BASE + "/memories/" + encodeURIComponent(memory.id), { method: "DELETE" });
    if (!response.ok) throw new Error(await apiErrorMessage(response));
    await loadMemories();
    setConnectionStatus("Mémoire supprimée", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible de supprimer cette mémoire.");
  } finally {
    state.settingBusy = false;
    updateControls();
  }
}

async function exportMemories() {
  if (state.active || state.settingBusy || state.memories.length === 0) return;
  state.settingBusy = true;
  updateControls();
  try {
    await downloadExport(API_BASE + "/memories/export", "akepson-memories.json");
    setConnectionStatus("Export des mémoires prêt", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible d’exporter les mémoires.");
  } finally {
    state.settingBusy = false;
    updateControls();
  }
}

async function deleteAllMemories() {
  if (state.active || state.settingBusy || state.memories.length === 0) return;
  if (!window.confirm("Supprimer toutes les mémoires approuvées et leur base SQLite séparée ? Cette action est irréversible.")) return;
  state.settingBusy = true;
  updateControls();
  try {
    const response = await apiFetch(API_BASE + "/memories", { method: "DELETE" });
    if (!response.ok) throw new Error(await apiErrorMessage(response));
    const payload = await response.json();
    state.memories = [];
    state.memoryDatabaseAvailable = false;
    renderMemories();
    setConnectionStatus(payload.database_file_removed ? "Toutes les mémoires supprimées" : "Mémoires supprimées", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible de supprimer les mémoires.");
    await loadMemories();
  } finally {
    state.settingBusy = false;
    updateControls();
  }
}

async function changePersistenceMode(mode) {
  if (state.active || state.settingBusy || !state.persistenceSettings) return;

  const confirmation = mode === "local"
    ? "Activer l’historique local ? Akepson enregistrera les prochaines conversations et sauvegardera aussi les discussions actuellement ouvertes dans SQLite."
    : "Désactiver l’historique local ? Akepson cessera de lire et d’écrire dans SQLite. Les données déjà enregistrées ne seront pas supprimées.";

  if (!window.confirm(confirmation)) return;

  state.settingBusy = true;
  updateControls();
  clearNotice();

  try {
    const response = await apiFetch(API_BASE + "/settings/persistence", {
      method: "PUT",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ persistence_mode: mode }),
    });
    if (!response.ok) throw new Error(await apiErrorMessage(response));

    const payload = await response.json();
    renderPersistenceSettings(payload);
    await loadConversations();
    setConnectionStatus(
      mode === "local" ? "Historique local activé" : "Historique local désactivé",
      "ready",
    );
  } catch (error) {
    showNotice(error instanceof Error
      ? error.message
      : "Impossible de modifier le mode de conservation.");
  } finally {
    state.settingBusy = false;
    updateControls();
  }
}


async function deleteLocalHistory() {
  if (
    state.active ||
    state.settingBusy ||
    state.persistenceSettings?.local_history_available !== true
  ) return;

  const confirmed = window.confirm(
    "Supprimer définitivement toutes les conversations en mémoire et le fichier SQLite local ? " +
    "Akepson désactivera aussi l’historique local. Cette action est irréversible. " +
    "Les exports JSON et les sauvegardes externes ne seront pas supprimés.",
  );
  if (!confirmed) return;

  state.settingBusy = true;
  updateControls();
  clearNotice();

  try {
    const response = await apiFetch(API_BASE + "/settings/persistence/history", {
      method: "DELETE",
      headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error(await apiErrorMessage(response));

    const payload = await response.json();
    state.conversationId = null;
    resetConversationView();
    renderPersistenceSettings({
      persistence_mode: payload.persistence_mode,
      configuration_source: payload.configuration_source,
      change_requires_restart: false,
      local_history_available: false,
    });
    await loadConversations();
    setConnectionStatus(
      payload.database_file_removed
        ? "Données locales supprimées"
        : "Conversations supprimées",
      "ready",
    );
  } catch (error) {
    showNotice(error instanceof Error
      ? error.message
      : "Impossible de supprimer les données locales.");
    await loadPersistenceSettings();
  } finally {
    state.settingBusy = false;
    updateControls();
  }
}

async function loadModels() {
  if (!state.apiToken) {
    setConnectionStatus("Authentification requise", "");
    updateControls();
    return;
  }
  try {
    const health = await fetch("/health", { headers: { Accept: "application/json" } });
    if (!health.ok) throw new Error("L’API locale ne répond pas correctement.");

    const response = await apiFetch(API_BASE + "/models", {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error(await apiErrorMessage(response));

    const payload = await response.json();
    const models = Array.isArray(payload.models) ? payload.models : [];
    elements.modelSelect.replaceChildren();

    for (const model of models) {
      const option = document.createElement("option");
      option.value = model.name;
      option.textContent = model.name;
      elements.modelSelect.append(option);
    }

    elements.authPanel.hidden = true;
    elements.authToggleButton.hidden = false;
    elements.authTokenInput.value = "";

    if (models.length === 0) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "Aucun modèle installé";
      elements.modelSelect.append(option);
      setConnectionStatus("Installez un modèle Ollama", "error");
      showNotice("Aucun modèle local n’est disponible. Installez-en un avec la commande ollama pull.");
    } else {
      setConnectionStatus("API locale authentifiée", "ready");
      clearNotice();
    }
    await loadPersistenceSettings();
    await loadConversations();
    await loadMemories();
  } catch (error) {
    if (!state.apiToken) {
      setConnectionStatus("Authentification requise", "");
    } else {
      elements.modelSelect.replaceChildren();
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "API indisponible";
      elements.modelSelect.append(option);
      setConnectionStatus("API inaccessible", "error");
      showNotice(error instanceof Error ? error.message : "Impossible de joindre l’API locale.");
    }
  }
  updateControls();
}

async function createConversation() {
  const response = await apiFetch(API_BASE + "/conversations", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ model: elements.modelSelect.value }),
  });
  if (!response.ok) throw new Error(await apiErrorMessage(response));
  const conversation = await response.json();
  state.conversationId = conversation.id;
  updateControls();
}

function dispatchSseBlock(block, onEvent) {
  let eventName = "message";
  const dataLines = [];

  for (const rawLine of block.split("\n")) {
    const line = rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine;
    if (line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).replace(/^ /, ""));
    }
  }

  if (dataLines.length === 0) return;
  const data = JSON.parse(dataLines.join("\n"));
  onEvent(eventName, data);
}

async function consumeEventStream(response, onEvent) {
  if (!response.body) throw new Error("Le navigateur ne peut pas lire le flux de réponse.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let boundary = /\r?\n\r?\n/.exec(buffer);

  while (true) {
    const result = await reader.read();
    buffer += decoder.decode(result.value || new Uint8Array(), { stream: !result.done });

    boundary = /\r?\n\r?\n/.exec(buffer);
    while (boundary) {
      const block = buffer.slice(0, boundary.index);
      buffer = buffer.slice(boundary.index + boundary[0].length);
      dispatchSseBlock(block, onEvent);
      boundary = /\r?\n\r?\n/.exec(buffer);
    }

    if (result.done) break;
  }

  if (buffer.trim()) dispatchSseBlock(buffer, onEvent);
}

async function sendMessage(content) {
  clearNotice();
  state.active = true;
  state.abortController = new AbortController();
  updateControls();

  let assistantMessage = null;
  let receivedFailure = false;
  let receivedTerminal = false;
  let receivedDelta = false;

  try {
    if (!state.conversationId) await createConversation();

    elements.welcomeCard.hidden = true;
    createMessage("user", content, false);
    assistantMessage = createMessage("assistant", "Réflexion en cours…", true);

    const response = await apiFetch(
      API_BASE + "/conversations/" + encodeURIComponent(state.conversationId) + "/messages",
      {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ content }),
        signal: state.abortController.signal,
      },
    );

    if (!response.ok) throw new Error(await apiErrorMessage(response));

    assistantMessage.body.textContent = "";
    await consumeEventStream(response, (eventName, data) => {
      if (eventName === "message.retrying") {
        assistantMessage.body.textContent =
          "Connexion temporairement interrompue. Nouvelle tentative "
          + String(data.attempt || "?") + "/" + String(data.max_attempts || "?") + "…";
        assistantMessage.article.classList.add("message-pending");
      } else if (eventName === "message.delta") {
        if (!receivedDelta) assistantMessage.body.textContent = "";
        receivedDelta = true;
        assistantMessage.body.textContent += data.content || "";
        assistantMessage.article.classList.remove("message-pending");
        scrollToLatestMessage();
      } else if (eventName === "message.completed") {
        receivedTerminal = true;
        assistantMessage.body.textContent = data.content || assistantMessage.body.textContent;
        assistantMessage.article.classList.remove("message-pending");
        scrollToLatestMessage();
      } else if (eventName === "message.failed") {
        receivedFailure = true;
        receivedTerminal = true;
        assistantMessage.body.textContent = data.message || "La génération a échoué.";
        assistantMessage.article.classList.remove("message-pending");
        assistantMessage.article.classList.add("message-error");
        if (data.retryable === true) {
          elements.messageInput.value = content;
          resizeComposer();
        }
      }
    });

    if (!receivedTerminal) {
      assistantMessage.body.textContent =
        "Connexion interrompue avant la fin. Votre message a été remis dans le champ de saisie pour réessayer.";
      assistantMessage.article.classList.remove("message-pending");
      assistantMessage.article.classList.add("message-error");
      elements.messageInput.value = content;
      resizeComposer();
      setConnectionStatus("Connexion interrompue — message à renvoyer", "error");
    } else if (receivedFailure) {
      setConnectionStatus("Réponse interrompue par le modèle", "error");
    } else {
      setConnectionStatus("API locale connectée", "ready");
    }
  } catch (error) {
    if (assistantMessage) {
      const wasAborted = error && error.name === "AbortError";
      assistantMessage.body.textContent = wasAborted
        ? "Génération interrompue."
        : (error instanceof Error ? error.message : "Une erreur est survenue.");
      assistantMessage.article.classList.remove("message-pending");
      assistantMessage.article.classList.add("message-error");
      if (!wasAborted) {
        elements.messageInput.value = content;
        resizeComposer();
      }
    } else {
      showNotice(error instanceof Error ? error.message : "Impossible d’envoyer le message.");
    }

    if (error && error.name === "AbortError") {
      setConnectionStatus("Génération arrêtée", "");
    } else {
      setConnectionStatus("Erreur de communication — message conservé", "error");
    }
  } finally {
    state.active = false;
    state.abortController = null;
    updateControls();
    if (state.apiToken) await loadConversations();
    elements.messageInput.focus();
  }
}

elements.memoryForm.addEventListener("submit", (event) => { void saveMemory(event); });
elements.memoryContent.addEventListener("input", updateControls);
elements.memoryConsent.addEventListener("change", updateControls);
elements.memoryExportButton.addEventListener("click", () => { void exportMemories(); });
elements.memoryDeleteAllButton.addEventListener("click", () => { void deleteAllMemories(); });

elements.authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const token = elements.authTokenInput.value.trim();
  if (token.length < 32) {
    elements.authHelp.textContent = "Le jeton doit contenir au moins 32 caractères.";
    return;
  }
  state.apiToken = token;
  elements.authHelp.textContent = "Vérification du jeton…";
  elements.authSubmitButton.disabled = true;
  await loadModels();
  elements.authSubmitButton.disabled = false;
  if (state.apiToken) elements.messageInput.focus();
});

elements.authToggleButton.addEventListener("click", () => {
  if (state.active) return;
  requireAuthentication("Vous êtes déconnecté. Collez le jeton local pour retrouver vos discussions temporaires.");
  resetConversationView();
});

elements.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const content = elements.messageInput.value.trim();
  if (!content || state.active || !elements.modelSelect.value) return;

  elements.messageInput.value = "";
  resizeComposer();
  await sendMessage(content);
});

elements.messageInput.addEventListener("input", resizeComposer);
elements.messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    elements.form.requestSubmit();
  }
});

elements.stopButton.addEventListener("click", () => {
  if (state.abortController) state.abortController.abort();
});

elements.exportHistoryButton.addEventListener("click", () => {
  void exportAllConversations();
});

elements.clearHistoryButton.addEventListener("click", () => {
  void deleteAllConversations();
});

elements.enableHistoryButton.addEventListener("click", () => {
  void changePersistenceMode("local");
});

elements.disableHistoryButton.addEventListener("click", () => {
  void changePersistenceMode("ephemeral");
});

elements.deleteLocalHistoryButton.addEventListener("click", () => {
  void deleteLocalHistory();
});

elements.newChatButton.addEventListener("click", () => {
  if (state.active) return;
  resetConversationView();
  renderConversationList();
  setConnectionStatus("Nouvelle discussion prête", "ready");
  elements.messageInput.focus();
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => {
    elements.messageInput.value = button.dataset.prompt || "";
    resizeComposer();
    elements.messageInput.focus();
  });
});

setConnectionStatus("Authentification requise", "");
resizeComposer();
