/* toasts.js — Faststrap ModernToast + Bootstrap toast lifecycle (SSR, HTMX OOB, and close button) */

function initToasts() {
  if (window.__neoToastsInitialized) {
    if (window.__neoScanToasts) window.__neoScanToasts();
    return;
  }
  window.__neoToastsInitialized = true;

  function dismissModernToast(el) {
    if (!el || el.dataset.fsDismissing === "true") return;
    el.dataset.fsDismissing = "true";
    if (el.__fsTimer) {
      clearTimeout(el.__fsTimer);
      el.__fsTimer = null;
    }
    el.style.transition = "opacity 0.25s ease, transform 0.25s ease";
    el.style.opacity = "0";
    el.style.transform = "translateX(100%)";
    setTimeout(function () {
      el.remove();
    }, 260);
  }

  function scheduleModernToast(el, remaining) {
    if (remaining <= 0 || el.dataset.fsDismissing === "true") return;
    el.__fsStartTime = Date.now();
    el.__fsRemaining = remaining;
    if (el.__fsTimer) clearTimeout(el.__fsTimer);
    el.__fsTimer = setTimeout(function () {
      dismissModernToast(el);
    }, remaining);
  }

  function initModernToasts() {
    document
      .querySelectorAll("[data-fs-modern-toast]:not([data-fs-toast-ready])")
      .forEach(function (el) {
        el.setAttribute("data-fs-toast-ready", "true");
        const rawDuration = el.dataset.fsDuration || el.dataset.duration || "5000";
        const duration = parseInt(rawDuration, 10);
        if (!Number.isNaN(duration) && duration > 0) {
          scheduleModernToast(el, duration);
          if (el.dataset.fsPauseOnHover === "true") {
            el.addEventListener("mouseenter", function () {
              if (el.__fsTimer) {
                clearTimeout(el.__fsTimer);
                el.__fsTimer = null;
                const elapsed = Date.now() - (el.__fsStartTime || Date.now());
                el.__fsRemaining = Math.max(300, (el.__fsRemaining || duration) - elapsed);
              }
            });
            el.addEventListener("mouseleave", function () {
              if (el.dataset.fsDismissing !== "true") {
                scheduleModernToast(el, el.__fsRemaining || 1500);
              }
            });
          }
        }
      });
  }

  function initBootstrapToasts() {
    if (!window.bootstrap) return;
    document
      .querySelectorAll(".toast:not([data-fs-toast-ready])")
      .forEach(function (el) {
        el.setAttribute("data-fs-toast-ready", "true");
        try {
          const toast = bootstrap.Toast.getOrCreateInstance(el);
          toast.show();
        } catch (_) {
          /* silently skip */
        }
      });
  }

  function scanToasts() {
    initModernToasts();
    initBootstrapToasts();
  }
  window.__neoScanToasts = scanToasts;

  // Delegated close button handler for Faststrap ModernToast ([data-fs-dismiss])
  document.addEventListener("click", function (event) {
    const closeBtn = event.target.closest("[data-fs-modern-toast] [data-fs-dismiss]");
    if (!closeBtn) return;
    event.preventDefault();
    const toastEl = closeBtn.closest("[data-fs-modern-toast]");
    dismissModernToast(toastEl);
  });

  // Watch #toast-container directly so HTMX OOB swaps & dynamic inserts always init immediately
  function observeToastContainer() {
    const container = document.getElementById("toast-container");
    if (!container || container.dataset.fsObserved === "true") return;
    container.dataset.fsObserved = "true";
    const observer = new MutationObserver(function () {
      scanToasts();
    });
    observer.observe(container, { childList: true, subtree: true });
  }

  scanToasts();
  observeToastContainer();

  ["htmx:afterSwap", "htmx:oobAfterSwap", "htmx:afterSettle"].forEach(function (evtName) {
    document.addEventListener(evtName, function () {
      scanToasts();
      observeToastContainer();
    });
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initToasts);
} else {
  initToasts();
}

/* ── Modal Auto-Save Graceful Reload Interceptor ────────── */

function initModalSaveFeedback() {
  let _pendingModalReload = null;

  document.addEventListener("htmx:beforeProcessResponse", function (evt) {
    const xhr = evt.detail.xhr;
    if (!xhr) return;

    const openModal = document.querySelector(".modal.show");
    if (openModal && xhr.getResponseHeader("HX-Refresh") === "true") {
      const orig = xhr.getResponseHeader.bind(xhr);
      xhr.getResponseHeader = function (name) {
        if (name && name.toLowerCase() === "hx-refresh") return null;
        return orig(name);
      };
      _pendingModalReload = openModal;
    }
  });

  document.addEventListener("htmx:afterRequest", function (evt) {
    if (!_pendingModalReload || !evt.detail.successful) {
      _pendingModalReload = null;
      return;
    }
    const modal = _pendingModalReload;
    _pendingModalReload = null;

    if (window.bootstrap) {
      const bsModal = bootstrap.Modal.getInstance(modal);
      if (bsModal) bsModal.hide();
    }
    setTimeout(() => window.location.reload(), 350);
  });
}
