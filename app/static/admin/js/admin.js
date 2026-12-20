/* Apna Market - Admin Dashboard JavaScript */
(function () {
  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  async function adminFetch(url, options) {
    const opts = Object.assign({ headers: {}, credentials: "same-origin" }, options || {});
    const method = (opts.method || "GET").toUpperCase();
    const csrf = getCookie("am_csrf_token");
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && csrf) {
      opts.headers["X-CSRF-Token"] = csrf;
    }
    if (opts.body && !(opts.body instanceof FormData) && !opts.headers["Content-Type"]) {
      opts.headers["Content-Type"] = "application/json";
    }
    const res = await fetch(url, opts);
    if (
      res.status === 401 &&
      !opts._retriedRefresh &&
      String(url || "").startsWith("/api/shopkeeper/") &&
      !String(url || "").startsWith("/api/shopkeeper/auth/")
    ) {
      try {
        const refreshRes = await fetch("/api/shopkeeper/auth/refresh", {
          method: "POST",
          credentials: "same-origin",
          headers: csrf ? { "X-CSRF-Token": csrf } : {},
        });
        if (refreshRes.ok) {
          return adminFetch(url, Object.assign({}, options || {}, { _retriedRefresh: true }));
        }
      } catch (_) {}
    }
    if (
      res.status === 401 &&
      !opts._retriedRefresh &&
      String(url || "").startsWith("/api/admin/") &&
      !String(url || "").startsWith("/api/admin/auth/")
    ) {
      try {
        const refreshRes = await fetch("/api/admin/auth/refresh", {
          method: "POST",
          credentials: "same-origin",
          headers: csrf ? { "X-CSRF-Token": csrf } : {},
        });
        if (refreshRes.ok) {
          return adminFetch(url, Object.assign({}, options || {}, { _retriedRefresh: true }));
        }
      } catch (_) {}
    }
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
    try {
      await adminFetch("/api/admin/auth/logout", { method: "POST" });
    } catch (_) {}
    window.location.replace("/admin/login");
  }

  async function shopkeeperLogout() {
    try {
      await adminFetch("/api/shopkeeper/auth/logout", { method: "POST" });
    } catch (_) {}
    window.location.replace("/login");
  }

  function initPortalBackGuard() {
    const body = document.body;
    if (!body) return;
    const sessionUrl = body.getAttribute("data-portal-session");
    const loginUrl = body.getAttribute("data-portal-login");
    const homeUrl = body.getAttribute("data-portal-home");
    const role = body.getAttribute("data-auth-role");
    if (!sessionUrl || !role) return;

    window.addEventListener("pageshow", async function (event) {
      const navEntries =
        window.performance && typeof window.performance.getEntriesByType === "function"
          ? window.performance.getEntriesByType("navigation")
          : [];
      const isBackForward =
        Boolean(event && event.persisted) ||
        (navEntries.length > 0 && navEntries[0].type === "back_forward");
      if (!isBackForward) return;

      document.documentElement.style.visibility = "hidden";
      try {
        const res = await fetch(sessionUrl, { cache: "no-store", credentials: "same-origin" });
        if (res.ok) {
          const data = await res.json();
          const authed = Boolean(data && data.authenticated);
          if (role === "guest" && authed && homeUrl) {
            window.location.replace(homeUrl);
            return;
          }
          if (role === "protected" && !authed && loginUrl) {
            window.location.replace(loginUrl);
            return;
          }
        }
      } catch (_) {}
      document.documentElement.style.visibility = "";
    });
  }

  initPortalBackGuard();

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

  let activeWebcamStream = null;
  let activeWebcamTarget = null;

  function stopWebcamStream() {
    if (activeWebcamStream) {
      activeWebcamStream.getTracks().forEach(function (track) {
        try { track.stop(); } catch (_) {}
      });
      activeWebcamStream = null;
    }
    const video = document.getElementById("admin-webcam-video");
    if (video) {
      try { video.srcObject = null; } catch (_) {}
    }
  }

  function closeWebcamModal() {
    stopWebcamStream();
    activeWebcamTarget = null;
    const modal = document.getElementById("admin-webcam-modal");
    if (modal) {
      modal.style.display = "none";
    }
  }

  function ensureWebcamModal() {
    let modal = document.getElementById("admin-webcam-modal");
    if (modal) return modal;

    modal = document.createElement("div");
    modal.id = "admin-webcam-modal";
    modal.className = "admin-modal-backdrop";
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.setAttribute("aria-labelledby", "admin-webcam-title");
    modal.innerHTML =
      '<div class="panel admin-modal-panel" style="max-width:520px;">' +
      '  <div class="panel-header">' +
      '    <h2 class="panel-title" id="admin-webcam-title">Capture Product Photo</h2>' +
      '    <button type="button" id="admin-webcam-close" class="btn btn-outline btn-sm" aria-label="Close camera modal">&times;</button>' +
      "  </div>" +
      '  <div id="admin-webcam-status" class="alert alert-warning" style="display:none;"></div>' +
      '  <div class="webcam-video-wrap">' +
      '    <video id="admin-webcam-video" class="webcam-modal-video" autoplay playsinline muted></video>' +
      "  </div>" +
      '  <div class="admin-form-actions" style="margin-top:12px;justify-content:flex-end;">' +
      '    <button type="button" id="admin-webcam-fallback" class="btn btn-outline btn-sm">Choose File Instead</button>' +
      '    <button type="button" id="admin-webcam-snap" class="btn btn-accent">Capture Snapshot</button>' +
      "  </div>" +
      "</div>";
    document.body.appendChild(modal);

    document.getElementById("admin-webcam-close").addEventListener("click", closeWebcamModal);
    modal.addEventListener("click", function (ev) {
      if (ev.target === modal) closeWebcamModal();
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && modal.style.display === "flex") {
        closeWebcamModal();
      }
    });

    document.getElementById("admin-webcam-fallback").addEventListener("click", function () {
      const target = activeWebcamTarget;
      closeWebcamModal();
      if (target && typeof target.triggerNativeCameraOrFile === "function") {
        target.triggerNativeCameraOrFile();
      }
    });

    document.getElementById("admin-webcam-snap").addEventListener("click", function () {
      const video = document.getElementById("admin-webcam-video");
      const target = activeWebcamTarget;
      if (!video || !target || !video.videoWidth || !video.videoHeight) {
        const statusEl = document.getElementById("admin-webcam-status");
        if (statusEl) {
          statusEl.textContent = "Camera stream is still starting. Please wait a moment or use Choose File Instead.";
          statusEl.style.display = "block";
        }
        return;
      }
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(
        function (blob) {
          if (!blob) return;
          const file = new File([blob], "camera-capture-" + Date.now() + ".jpg", {
            type: "image/jpeg"
          });
          closeWebcamModal();
          target.setCapturedFile(file, "Camera Capture");
        },
        "image/jpeg",
        0.9
      );
    });

    return modal;
  }

  function isLikelyMobileDevice() {
    const ua = navigator.userAgent || "";
    if (/Android|iPhone|iPad|iPod|Mobile/i.test(ua)) return true;
    return Boolean(
      window.matchMedia &&
      window.matchMedia("(pointer: coarse)").matches &&
      (navigator.maxTouchPoints || 0) > 0
    );
  }

  function formatFileSize(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(2) + " MB";
  }

  function initImageUploader(cfg) {
    const galleryInput = document.getElementById(cfg.galleryInputId);
    const cameraInput = document.getElementById(cfg.cameraInputId);
    const galleryBtn = document.getElementById(cfg.galleryBtnId);
    const captureBtn = document.getElementById(cfg.captureBtnId);
    const previewCard = document.getElementById(cfg.previewCardId);
    const previewImg = document.getElementById(cfg.previewImgId);
    const previewMeta = document.getElementById(cfg.previewMetaId);
    const removeBtn = document.getElementById(cfg.removeBtnId);
    const errorEl = document.getElementById(cfg.errorId);
    const maxMb = Number(cfg.maxSizeMb || 5);
    const maxBytes = maxMb * 1024 * 1024;
    const allowedMimes = new Set(["image/jpeg", "image/jpg", "image/png", "image/webp"]);

    let currentFile = null;
    let currentObjectUrl = null;

    function showValidationError(msg) {
      if (!errorEl) return;
      errorEl.textContent = msg;
      errorEl.style.display = "block";
    }

    function clearValidationError() {
      if (!errorEl) return;
      errorEl.textContent = "";
      errorEl.style.display = "none";
    }

    function revokePreviewUrl() {
      if (currentObjectUrl) {
        try { URL.revokeObjectURL(currentObjectUrl); } catch (_) {}
        currentObjectUrl = null;
      }
    }

    function clearFile() {
      currentFile = null;
      revokePreviewUrl();
      if (galleryInput) galleryInput.value = "";
      if (cameraInput) cameraInput.value = "";
      if (previewImg) previewImg.removeAttribute("src");
      if (previewMeta) previewMeta.textContent = "";
      if (previewCard) previewCard.style.display = "none";
    }

    function validateFile(file) {
      if (!file) return "No image file selected.";
      if (file.size <= 0) return "Selected image file is empty.";
      const mime = String(file.type || "").trim().toLowerCase();
      const nameLower = String(file.name || "").trim().toLowerCase();
      const extOk = /\.(jpe?g|png|webp)$/i.test(nameLower);
      if (mime ? !allowedMimes.has(mime) : !extOk) {
        return "Unsupported file type. Please select or capture a JPEG, PNG, or WebP image.";
      }
      if (file.size > maxBytes) {
        return "Image exceeds maximum allowed size of " + maxMb + " MB.";
      }
      return null;
    }

    function applyFile(file, sourceLabel) {
      clearValidationError();
      const err = validateFile(file);
      if (err) {
        clearFile();
        showValidationError(err);
        return false;
      }
      currentFile = file;
      revokePreviewUrl();
      if (previewImg) {
        if (typeof URL.createObjectURL === "function") {
          currentObjectUrl = URL.createObjectURL(file);
          previewImg.src = currentObjectUrl;
        } else {
          const reader = new FileReader();
          reader.onload = function (ev) { previewImg.src = ev.target.result; };
          reader.readAsDataURL(file);
        }
      }
      if (previewMeta) {
        previewMeta.textContent =
          (file.name || "product-image.jpg") +
          " (" + formatFileSize(file.size) + ") • " + sourceLabel;
      }
      if (previewCard) {
        previewCard.style.display = "flex";
      }
      return true;
    }

    if (galleryInput) {
      galleryInput.addEventListener("change", function () {
        const f = this.files && this.files[0];
        if (f) {
          if (cameraInput) cameraInput.value = "";
          applyFile(f, "Gallery Upload");
        }
      });
    }

    if (cameraInput) {
      cameraInput.addEventListener("change", function () {
        const f = this.files && this.files[0];
        if (f) {
          if (galleryInput) galleryInput.value = "";
          applyFile(f, "Camera Capture");
        }
      });
    }

    if (galleryBtn && galleryInput) {
      galleryBtn.addEventListener("click", function () {
        clearValidationError();
        galleryInput.click();
      });
    }

    if (removeBtn) {
      removeBtn.addEventListener("click", function () {
        clearFile();
        clearValidationError();
      });
    }

    const controller = {
      getFile: function () { return currentFile; },
      hasFile: function () { return Boolean(currentFile); },
      clearFile: clearFile,
      showError: showValidationError,
      setCapturedFile: function (file, label) { return applyFile(file, label || "Camera Capture"); },
      triggerNativeCameraOrFile: function () {
        if (cameraInput) {
          cameraInput.click();
        } else if (galleryInput) {
          galleryInput.click();
        }
      }
    };

    if (captureBtn) {
      captureBtn.addEventListener("click", async function () {
        clearValidationError();
        if (
          isLikelyMobileDevice() ||
          !navigator.mediaDevices ||
          typeof navigator.mediaDevices.getUserMedia !== "function"
        ) {
          controller.triggerNativeCameraOrFile();
          return;
        }

        const modal = ensureWebcamModal();
        const statusEl = document.getElementById("admin-webcam-status");
        const snapBtn = document.getElementById("admin-webcam-snap");
        const video = document.getElementById("admin-webcam-video");
        activeWebcamTarget = controller;
        statusEl.style.display = "none";
        statusEl.textContent = "";
        snapBtn.disabled = false;
        modal.style.display = "flex";

        try {
          stopWebcamStream();
          activeWebcamStream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: { ideal: "environment" } },
            audio: false
          });
          video.srcObject = activeWebcamStream;
          await video.play().catch(function () {});
        } catch (err) {
          stopWebcamStream();
          snapBtn.disabled = true;
          statusEl.textContent =
            "Webcam access is unavailable or permission was denied (" +
            (err && err.name ? err.name : "Unavailable") +
            "). Click 'Choose File Instead' to pick or capture an image from your device.";
          statusEl.style.display = "block";
        }
      });
    }

    return controller;
  }

  let drawerApi = {};
  document.addEventListener("DOMContentLoaded", function () {
    drawerApi = initAdminDrawer();
  });

  window.AdminApp = {
    adminFetch: adminFetch,
    adminLogout: adminLogout,
    shopkeeperLogout: shopkeeperLogout,
    initImageUploader: initImageUploader,
    openSidebar: function () {
      if (drawerApi.openSidebar) drawerApi.openSidebar();
    },
    closeSidebar: function () {
      if (drawerApi.closeSidebar) drawerApi.closeSidebar();
    }
  };
})();
