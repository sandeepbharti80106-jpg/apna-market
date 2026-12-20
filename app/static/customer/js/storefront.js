/* Apna Market - Customer Storefront Client JS */
(function () {
  function tr(key, fallback, params) {
    if (window.ApnaI18n && typeof window.ApnaI18n.t === "function") {
      return window.ApnaI18n.t(key, params || null);
    }
    if (window.APNA_I18N && Object.prototype.hasOwnProperty.call(window.APNA_I18N, key)) {
      return window.APNA_I18N[key];
    }
    return fallback !== undefined ? fallback : key;
  }

  function getActiveLang() {
    if (window.APNA_CURRENT_LANG) {
      return window.APNA_CURRENT_LANG;
    }
    if (window.ApnaI18n && typeof window.ApnaI18n.getStoredLanguage === "function") {
      return window.ApnaI18n.getStoredLanguage();
    }
    return document.documentElement.lang || "en";
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  function showToast(message, type) {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = "toast " + (type || "");
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
  }

  function extractErrorMessage(data) {
    if (data) {
      if (typeof data.detail === "string" && data.detail.trim()) {
        return data.detail;
      }
      if (Array.isArray(data.detail) && data.detail.length > 0) {
        const msgs = data.detail.map((item) => (item && item.msg ? String(item.msg) : "")).filter(Boolean);
        if (msgs.length > 0) return msgs.join(" ");
      }
      if (typeof data.message === "string" && data.message.trim()) {
        return data.message;
      }
    }
    return tr("js.request_failed", "Request failed");
  }

  function sanitizeRedirectPath(nextUrl) {
    if (typeof nextUrl !== "string") return "/";
    const trimmed = nextUrl.trim();
    if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.startsWith("/\\")) {
      return "/";
    }
    const pathOnly = trimmed.split("?")[0].split("#")[0].toLowerCase();
    if (
      pathOnly === "/login" ||
      pathOnly === "/register" ||
      pathOnly === "/forgot-password" ||
      pathOnly === "/logout" ||
      pathOnly.startsWith("/api/") ||
      pathOnly.startsWith("/admin")
    ) {
      return "/";
    }
    return trimmed;
  }

  function replaceHistoryAndNavigate(targetUrl) {
    const safeTarget = sanitizeRedirectPath(targetUrl);
    try {
      if (window.history && typeof window.history.replaceState === "function" && !safeTarget.includes("#")) {
        window.history.replaceState({ apnaAuthRedirect: true }, "", safeTarget);
      }
    } catch (_) {
      // Ignore history restrictions in embedded webviews
    }
    window.location.replace(safeTarget);
  }

  function redirectToLoginWithNext(path) {
    const current = path || (window.location.pathname + window.location.search);
    const safeCurrent = sanitizeRedirectPath(current);
    const target = "/login?next=" + encodeURIComponent(safeCurrent);
    window.location.replace(target);
  }

  async function apiFetch(url, options) {
    const opts = Object.assign({ headers: {}, credentials: "same-origin" }, options || {});
    const method = (opts.method || "GET").toUpperCase();
    const csrf = getCookie("am_csrf_token");
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && csrf) {
      opts.headers["X-CSRF-Token"] = csrf;
    }
    opts.headers["X-Language"] = getActiveLang();
    if (opts.body && !(opts.body instanceof FormData) && !opts.headers["Content-Type"]) {
      opts.headers["Content-Type"] = "application/json";
    }
    const res = await fetch(url, opts);
    if (
      res.status === 401 &&
      !opts._retriedRefresh &&
      !String(url || "").startsWith("/api/auth/")
    ) {
      try {
        const refreshRes = await fetch("/api/auth/refresh", {
          method: "POST",
          credentials: "same-origin",
          headers: csrf ? { "X-CSRF-Token": csrf } : {},
        });
        if (refreshRes.ok) {
          return apiFetch(url, Object.assign({}, options || {}, { _retriedRefresh: true }));
        }
      } catch (_) {}
    }
    let data = {};
    try {
      data = await res.json();
    } catch (_) {
      data = {};
    }
    if (!res.ok) {
      const err = new Error(extractErrorMessage(data));
      err.status = res.status;
      err.data = data;
      if (
        res.status === 401 &&
        (window.APNA_AUTH_PAGE_ROLE || "public") === "protected" &&
        !String(url || "").startsWith("/api/auth/")
      ) {
        showToast(err.message, "error");
        setTimeout(() => redirectToLoginWithNext(), 450);
      }
      throw err;
    }
    return data;
  }

  function updateBadges(cartCount, wishlistCount) {
    const cartEl = document.getElementById("nav-cart-count");
    if (cartEl && typeof cartCount === "number") {
      cartEl.textContent = String(cartCount);
    }
    const wishEl = document.getElementById("nav-wishlist-count");
    if (wishEl && typeof wishlistCount === "number") {
      wishEl.textContent = String(wishlistCount);
    }
  }

  async function addToCart(productId, quantity) {
    try {
      const res = await apiFetch("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ product_id: Number(productId), quantity: Number(quantity || 1) }),
      });
      updateBadges(res.total_items);
      showToast(tr("js.added_to_cart", "Added to cart!"), "success");
      return res;
    } catch (err) {
      if (err.status === 401) {
        showToast(tr("js.login_to_add_cart", "Please log in to add items to your cart."), "error");
        setTimeout(() => {
          window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname + window.location.search);
        }, 700);
        return null;
      }
      showToast(err.message, "error");
      return null;
    }
  }

  async function toggleWishlist(productId, btn) {
    try {
      const isWishlisted = btn && btn.classList.contains("active");
      if (isWishlisted) {
        const res = await apiFetch("/api/wishlist/items/" + Number(productId), { method: "DELETE" });
        btn.classList.remove("active");
        updateBadges(undefined, res.total_items);
        showToast(tr("js.removed_from_wishlist", "Removed from wishlist."));
      } else {
        const res = await apiFetch("/api/wishlist/items", {
          method: "POST",
          body: JSON.stringify({ product_id: Number(productId) }),
        });
        if (btn) btn.classList.add("active");
        updateBadges(undefined, res.total_items);
        showToast(tr("js.saved_to_wishlist", "Saved to wishlist!"), "success");
      }
    } catch (err) {
      if (err.status === 401) {
        showToast(tr("js.login_to_save_wishlist", "Please log in to save items to your wishlist."), "error");
        setTimeout(() => {
          window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname);
        }, 700);
        return;
      }
      showToast(err.message, "error");
    }
  }

  function syncLanguageServer(lang) {
    try {
      fetch("/api/language", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: lang }),
        keepalive: true,
      }).catch(() => {});
    } catch (_) {
      // Ignore offline errors
    }
  }

  function initLanguageSelector() {
    const select = document.getElementById("lang-select");
    const i18n = window.ApnaI18n;
    if (!i18n) return;

    const preferred = i18n.getStoredLanguage();
    if (preferred && preferred !== (window.APNA_CURRENT_LANG || document.documentElement.lang)) {
      i18n.saveLanguage(preferred);
      i18n.applyTranslations(preferred);
      syncLanguageServer(preferred);
    } else if (select) {
      select.value = window.APNA_CURRENT_LANG || preferred || "en";
    }

    if (!select) return;
    select.addEventListener("change", function () {
      const nextLang = i18n.saveLanguage(select.value);
      i18n.applyTranslations(nextLang);
      syncLanguageServer(nextLang);
    });
  }

  async function logout() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch (_) {
      // Clear navigation history away from protected routes even if already expired
    }
    window.APNA_IS_AUTHENTICATED = false;
    try {
      if (window.history && typeof window.history.replaceState === "function") {
        window.history.replaceState({ apnaAuthRedirect: true }, "", "/login");
      }
    } catch (_) {}
    window.location.replace("/login");
  }

  function initAuthNavigationGuard() {
    window.addEventListener("pageshow", async function (event) {
      const role = window.APNA_AUTH_PAGE_ROLE || "public";
      const navEntries =
        window.performance && typeof window.performance.getEntriesByType === "function"
          ? window.performance.getEntriesByType("navigation")
          : [];
      const isBackForward =
        Boolean(event && event.persisted) ||
        (navEntries.length > 0 && navEntries[0].type === "back_forward");

      if (!isBackForward) {
        return;
      }

      if (role === "guest" || role === "protected" || Boolean(window.APNA_IS_AUTHENTICATED)) {
        document.documentElement.style.visibility = "hidden";
      }

      try {
        const res = await fetch("/api/auth/session", {
          method: "GET",
          cache: "no-store",
          credentials: "same-origin",
          headers: { Accept: "application/json" },
        });
        if (!res.ok) {
          document.documentElement.style.visibility = "";
          return;
        }
        const data = await res.json();
        const isAuthed = Boolean(data && data.authenticated);
        const isVerified = Boolean(data && data.email_verified);

        if (role === "guest" && isAuthed) {
          if (window.location.pathname === "/") {
            window.location.reload();
          } else {
            replaceHistoryAndNavigate("/");
          }
          return;
        }
        if (role === "verify_email" && isAuthed && isVerified) {
          replaceHistoryAndNavigate("/");
          return;
        }
        if (role === "protected" && !isAuthed) {
          redirectToLoginWithNext();
          return;
        }
        if (role === "public" && isAuthed !== Boolean(window.APNA_IS_AUTHENTICATED)) {
          window.location.reload();
          return;
        }
      } catch (_) {
        // Ignore transient offline failures
      }
      document.documentElement.style.visibility = "";
    });
  }

  initAuthNavigationGuard();

  function initProfileMenu() {
    const menu = document.getElementById("profile-menu");
    const trigger = document.getElementById("profile-trigger");
    if (!menu || !trigger) return;
    trigger.addEventListener("click", function (e) {
      e.stopPropagation();
      const isOpen = menu.classList.toggle("open");
      trigger.setAttribute("aria-expanded", isOpen ? "true" : "false");
    });
    document.addEventListener("click", function () {
      menu.classList.remove("open");
      trigger.setAttribute("aria-expanded", "false");
    });
    const logoutBtn = document.getElementById("nav-logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", logout);
    }
  }

  function initBannerCarousel() {
    const carousel = document.getElementById("banner-carousel");
    if (!carousel) return;
    const track = carousel.querySelector(".banner-slides");
    const slides = carousel.querySelectorAll(".banner-slide");
    const dots = carousel.querySelectorAll(".banner-dot");
    if (!track || slides.length <= 1) return;

    let idx = 0;
    function go(nextIdx) {
      idx = (nextIdx + slides.length) % slides.length;
      track.style.transform = "translateX(-" + idx * 100 + "%)";
      dots.forEach((d, i) => d.classList.toggle("active", i === idx));
    }

    const prev = carousel.querySelector(".banner-prev");
    const next = carousel.querySelector(".banner-next");
    if (prev) prev.addEventListener("click", () => go(idx - 1));
    if (next) next.addEventListener("click", () => go(idx + 1));
    dots.forEach((d, i) => d.addEventListener("click", () => go(i)));
    setInterval(() => go(idx + 1), 5000);
  }

  function initGlobalButtons() {
    document.addEventListener("click", function (e) {
      const addBtn = e.target.closest("[data-add-cart]");
      if (addBtn) {
        e.preventDefault();
        const pid = addBtn.getAttribute("data-add-cart");
        const qtyInput = document.getElementById("detail-qty-input");
        const qty = addBtn.hasAttribute("data-use-detail-qty") && qtyInput ? qtyInput.value : 1;
        addToCart(pid, qty);
        return;
      }
      const orderBtn = e.target.closest("[data-place-order]");
      if (orderBtn) {
        e.preventDefault();
        const pid = orderBtn.getAttribute("data-place-order");
        const qtyInput = document.getElementById("detail-qty-input");
        const qty = orderBtn.hasAttribute("data-use-detail-qty") && qtyInput ? Math.max(1, Number(qtyInput.value || 1)) : 1;
        window.location.href = "/checkout?buy_now=" + encodeURIComponent(pid) + "&qty=" + encodeURIComponent(qty);
        return;
      }
      const wishBtn = e.target.closest("[data-toggle-wishlist]");
      if (wishBtn) {
        e.preventDefault();
        toggleWishlist(wishBtn.getAttribute("data-toggle-wishlist"), wishBtn);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initLanguageSelector();
    initProfileMenu();
    initBannerCarousel();
    initGlobalButtons();
  });

  window.ApnaMarket = {
    t: tr,
    apiFetch: apiFetch,
    showToast: showToast,
    addToCart: addToCart,
    toggleWishlist: toggleWishlist,
    updateBadges: updateBadges,
    sanitizeRedirectPath: sanitizeRedirectPath,
    redirectAfterAuth: replaceHistoryAndNavigate,
    logout: logout,
  };
})();
