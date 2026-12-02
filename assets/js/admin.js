/* admin.js — Neo Admin orchestrator
   Loads modular feature scripts from /assets/js/modules/.
   Each module is a self-contained IIFE-style file with global init functions.
   ─────────────────────────────────────────────────────────────────────────── */

/* ── PWA install prompt ─────────────────────────────────── */

let installPrompt = null;

function adminCsrfToken() {
  return document.querySelector('meta[name="csrf-token"]')?.content || "";
}

document.addEventListener("htmx:configRequest", (event) => {
  const token = adminCsrfToken();
  if (token) event.detail.headers["X-CSRF-Token"] = token;
});

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement)) return;
  const token = adminCsrfToken();
  if (!token || form.querySelector('input[name="_csrf"]')) return;
  const input = document.createElement("input");
  input.type = "hidden";
  input.name = "_csrf";
  input.value = token;
  form.append(input);
}, true);

function initBlogDraftPreview() {
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-blog-preview-trigger]");
    if (!trigger) return;
    const form = trigger.closest("[data-blog-editor-form]");
    const frame = document.getElementById("blog-draft-preview-frame");
    if (!form || !frame) return;
    const value = (name) => form.querySelector(`[name="${name}"]`)?.value || "";
    const escapeHtml = (text) => {
      const node = document.createElement("span");
      node.textContent = text;
      return node.innerHTML;
    };
    const title = escapeHtml(value("title") || "Untitled article");
    const summary = escapeHtml(value("summary"));
    const image = value("image_url");
    const safeImage = image && /^https:\/\//i.test(image) ? `<img src="${escapeHtml(image)}" alt="" style="width:100%;max-height:360px;object-fit:cover;border-radius:12px">` : "";
    const body = form.querySelector("[data-blog-content-editor]")?.innerHTML || "<p>Your article body will appear here.</p>";
    frame.srcdoc = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{font:16px/1.75 Inter,system-ui,sans-serif;color:#172033;max-width:760px;margin:0 auto;padding:32px 24px}h1{font:700 2.25rem/1.15 'Space Grotesk',system-ui,sans-serif;margin:20px 0 12px}p.lead{font-size:1.15rem;color:#5b6678;margin:0 0 28px}img{display:block;margin:0 auto 24px}a{color:#087f9a}blockquote{border-left:3px solid #20bfdc;padding-left:18px;color:#596477}pre{white-space:pre-wrap;background:#f4f6f8;padding:16px;border-radius:10px}</style></head><body>${safeImage}<h1>${title}</h1><p class="lead">${summary}</p><article>${body}</article></body></html>`;
  });
}

function initBlogContentEditor() {
  document.addEventListener("input", (event) => {
    const editor = event.target.closest("[data-blog-content-editor]");
    if (!editor) return;
    const form = editor.closest("form");
    const output = form?.querySelector("#blog-content-html");
    if (output) output.value = editor.innerHTML;
  });
  document.addEventListener("mousedown", (event) => {
    if (event.target.closest("[data-blog-format]")) event.preventDefault();
  });
  document.addEventListener("click", (event) => {
    const control = event.target.closest("[data-blog-format]");
    if (!control) return;
    const editor = control.closest("form")?.querySelector("[data-blog-content-editor]");
    if (!editor) return;
    editor.focus();
    const command = control.dataset.blogFormat;
    if (command === "createLink") {
      const url = window.prompt("Enter a link URL (https:// or mailto:)");
      if (!url || !/^(https:\/\/|mailto:)/i.test(url)) return;
      document.execCommand(command, false, url);
    } else if (command === "formatBlock") {
      document.execCommand(command, false, control.dataset.blogFormatValue || "h2");
    } else {
      document.execCommand(command, false, null);
    }
    editor.dispatchEvent(new Event("input", { bubbles: true }));
  });
  document.addEventListener("submit", (event) => {
    const form = event.target;
    const editor = form.querySelector?.("[data-blog-content-editor]");
    const output = form.querySelector?.("#blog-content-html");
    if (editor && output) output.value = editor.innerHTML;
  }, true);
}

const installTriggers = [
  () => document.querySelector("[data-install-trigger='sidebar']"),
  () => document.querySelector("[data-install-trigger='mobile']"),
  () => document.querySelector("[data-install-trigger='drawer']"),
];

function setInstallVisibility(visible) {
  installTriggers.forEach((getter) => {
    const node = getter();
    if (!node) return;
    node.dataset.installPromptAvailable = visible ? "true" : "false";
  });
}

function openInstallDrawer() {
  const drawer =
    document.querySelector("[data-install-drawer]") ||
    document.getElementById("adminInstallDrawer");
  if (!drawer || !window.bootstrap?.Offcanvas) return;
  window.bootstrap.Offcanvas.getOrCreateInstance(drawer).show();
}

async function handleInstallClick(event) {
  event.preventDefault();
  if (!installPrompt) {
    openInstallDrawer();
    return;
  }
  installPrompt.prompt();
  await installPrompt.userChoice.catch(() => null);
  installPrompt = null;
  setInstallVisibility(false);
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  setInstallVisibility(true);
});

window.addEventListener("appinstalled", () => {
  installPrompt = null;
  setInstallVisibility(false);
});

/* ── DOMContentLoaded — init all modules ───────────────── */

window.addEventListener("DOMContentLoaded", () => {
  initBlogDraftPreview();
  initBlogContentEditor();
  // PWA install triggers
  installTriggers.forEach((getter) => {
    const node = getter();
    if (!node) return;
    node.addEventListener("click", handleInstallClick);
  });
  setInstallVisibility(false);

  // Utilities (clipboard, panel toggle, keyboard, image preview, guards, form loading, loading bar, htmx cleanup)
  initClipboardCopy();
  initPanelToggle();
  initKeyboardShortcuts();
  initImagePreview();
  initFormLoading();
  initLoadingBar();
  initHtmxCleanup();


  // Feature modules
  initApplyDraft();
  initLineItemsEditor();
  initDealSections();

  // Toasts + modal feedback
  initToasts();
  initModalSaveFeedback();

  // Safety
  initUnsavedGuard();
  initSessionWarning();
});
