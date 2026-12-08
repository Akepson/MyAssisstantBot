"use strict";

const API_BASE = "/api/v1";
const state = {
  apiToken: null,
  conversationId: null,
  active: false,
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
  elements.modelSelect.replaceChildren();
  const option = document.createElement("option");
  option.value = "";
  option.textContent = "Authentification requise";
  elements.modelSelect.append(option);
  elements.authPanel.hidden = false;
  elements.authHelp.textContent = message;
  elements.authTokenInput.value = "";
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
  const hasModels = Boolean(state.apiToken) && elements.modelSelect.options.length > 0
    && elements.modelSelect.value !== "";
  elements.messageInput.disabled = state.active || !hasModels;
  elements.sendButton.disabled = state.active || !hasModels
    || elements.messageInput.value.trim() === "";
  elements.modelSelect.disabled = state.active || Boolean(state.conversationId) || !hasModels;
  elements.newChatButton.disabled = state.active || !state.apiToken;
  elements.authToggleButton.disabled = state.active;
  elements.stopButton.hidden = !state.active;
}

function scrollToLatestMessage() {
  elements.messageList.scrollTop = elements.messageList.scrollHeight;
}

function resetConversationView() {
  elements.messageList.replaceChildren(elements.welcomeCard);
  elements.welcomeCard.hidden = false;
  clearNotice();
  elements.messageInput.value = "";
  resizeComposer();
  updateControls();
}

function createMessage(role, content, pending) {
  const article = document.createElement("article");
  article.className = "message message-" + role;
  if (pending) article.classList.add("message-pending");

  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = role === "user" ? "Vous" : "MyAssisstantBot";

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

async function deleteCurrentConversation() {
  if (!state.conversationId) return;
  const response = await apiFetch(
    API_BASE + "/conversations/" + encodeURIComponent(state.conversationId),
    { method: "DELETE" },
  );
  if (!response.ok && response.status !== 404) {
    throw new Error(await apiErrorMessage(response));
  }
  state.conversationId = null;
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
      if (eventName === "message.delta") {
        assistantMessage.body.textContent += data.content || "";
        assistantMessage.article.classList.remove("message-pending");
        scrollToLatestMessage();
      } else if (eventName === "message.completed") {
        assistantMessage.body.textContent = data.content || assistantMessage.body.textContent;
        assistantMessage.article.classList.remove("message-pending");
        scrollToLatestMessage();
      } else if (eventName === "message.failed") {
        receivedFailure = true;
        assistantMessage.body.textContent = data.message || "La génération a échoué.";
        assistantMessage.article.classList.remove("message-pending");
        assistantMessage.article.classList.add("message-error");
      }
    });

    if (receivedFailure) {
      setConnectionStatus("Réponse interrompue par le modèle", "error");
    } else {
      setConnectionStatus("API locale connectée", "ready");
    }
  } catch (error) {
    if (assistantMessage) {
      assistantMessage.body.textContent = error && error.name === "AbortError"
        ? "Génération interrompue."
        : (error instanceof Error ? error.message : "Une erreur est survenue.");
      assistantMessage.article.classList.remove("message-pending");
      assistantMessage.article.classList.add("message-error");
    } else {
      showNotice(error instanceof Error ? error.message : "Impossible d’envoyer le message.");
    }

    if (error && error.name === "AbortError") {
      setConnectionStatus("Génération arrêtée", "");
    } else {
      setConnectionStatus("Erreur de communication", "error");
    }
  } finally {
    state.active = false;
    state.abortController = null;
    updateControls();
    elements.messageInput.focus();
  }
}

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

elements.authToggleButton.addEventListener("click", async () => {
  if (state.active) return;
  try {
    await deleteCurrentConversation();
  } catch {
    state.conversationId = null;
  }
  requireAuthentication("Vous êtes déconnecté. Collez le jeton du terminal pour vous reconnecter.");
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

elements.newChatButton.addEventListener("click", async () => {
  if (state.active) return;
  try {
    await deleteCurrentConversation();
    resetConversationView();
    setConnectionStatus("Nouvelle discussion prête", "ready");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Impossible de fermer la discussion.");
  }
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
