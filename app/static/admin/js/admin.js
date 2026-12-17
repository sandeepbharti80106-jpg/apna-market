/* Apna Market - Admin Dashboard JavaScript */
(function () {
  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  async function adminFetch(url, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    const method = (opts.method || "GET").toUpperCase();
    const csrf = getCookie("am_csrf_token");
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && csrf) {
      opts.headers["X-CSRF-Token"] = csrf;
    }
    if (opts.body && !(opts.body instanceof FormData) && !opts.headers["Content-Type"]) {
      opts.headers["Content-Type"] = "application/json";
    }
    const res = await fetch(url, opts);
    let data = {};
    try { data = await res.json(); } catch (_) { data = {}; }
    if (!res.ok) {
      const err = new Error(data.detail || data.message || "Admin action failed");
      err.status = res.status;
      throw err;
    }
    return data;
  }

  async function adminLogout() {
    await adminFetch("/api/admin/auth/logout", { method: "POST" });
    window.location.href = "/admin/login";
  }

  function initAdminDrawer() {
    const sidebar = document.getElementById("admin-sidebar");
    const overlay = document.getElementById("admin-sidebar-overlay");
    const openBtn = document.getElementById("admin-menu-toggle");
    const closeBtn = document.getElementById("admin-sidebar-close");
    if (!sidebar || !overlay || !openBtn || !closeBtn) {
      return {};
    }

    const mobileQuery = window.matchMedia("(max-width: 900px)");

    function syncAriaHidden(isOpen) {
      if (mobileQuery.matches) {
        sidebar.setAttribute("aria-hidden", isOpen ? "false" : "true");
        overlay.setAttribute("aria-hidden", isOpen ? "false" : "true");
      } else {
        sidebar.removeAttribute("aria-hidden");
        overlay.setAttribute("aria-hidden", "true");
      }
      openBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
    }

    function setDrawerOpen(nextOpen, restoreFocus) {
      const open = Boolean(nextOpen) && mobileQuery.matches;
      sidebar.classList.toggle("is-open", open);
      overlay.classList.toggle("is-open", open);
      document.body.classList.toggle("admin-drawer-open", open);
      syncAriaHidden(open);

      if (open) {
        closeBtn.focus({ preventScroll: true });
      } else if (restoreFocus && mobileQuery.matches) {
        openBtn.focus({ preventScroll: true });
      }
    }

    openBtn.addEventListener("click", function () {
      setDrawerOpen(!sidebar.classList.contains("is-open"), false);
    });

    closeBtn.addEventListener("click", function () {
      setDrawerOpen(false, true);
    });

    overlay.addEventListener("click", function () {
      setDrawerOpen(false, true);
    });

    sidebar.addEventListener("click", function (event) {
      if (event.target.closest(".admin-nav a, .admin-sidebar-footer a, .admin-sidebar-footer button")) {
        setDrawerOpen(false, false);
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && sidebar.classList.contains("is-open")) {
        setDrawerOpen(false, true);
      }
    });

    function handleViewportChange() {
      if (!mobileQuery.matches) {
        setDrawerOpen(false, false);
      } else {
        syncAriaHidden(sidebar.classList.contains("is-open"));
      }
    }

    if (typeof mobileQuery.addEventListener === "function") {
      mobileQuery.addEventListener("change", handleViewportChange);
    } else if (typeof mobileQuery.addListener === "function") {
      mobileQuery.addListener(handleViewportChange);
    }

    window.addEventListener("pageshow", function () {
      setDrawerOpen(false, false);
    });

    syncAriaHidden(false);

    return {
      openSidebar: function () { setDrawerOpen(true, false); },
      closeSidebar: function () { setDrawerOpen(false, false); }
    };
  }

  let drawerApi = {};
  document.addEventListener("DOMContentLoaded", function () {
    drawerApi = initAdminDrawer();
  });

  window.AdminApp = {
    adminFetch: adminFetch,
    adminLogout: adminLogout,
    openSidebar: function () {
      if (drawerApi.openSidebar) drawerApi.openSidebar();
    },
    closeSidebar: function () {
      if (drawerApi.closeSidebar) drawerApi.closeSidebar();
    }
  };
})();
