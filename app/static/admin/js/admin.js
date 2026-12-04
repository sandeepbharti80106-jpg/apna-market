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

  window.AdminApp = {
    adminFetch: adminFetch,
    adminLogout: adminLogout
  };
})();
