(function () {
  "use strict";

  function bindLogout() {
    document.querySelectorAll(".syncit-nav-logout-btn").forEach(function (btn) {
      if (btn.dataset.syncitNavBound === "1") return;
      btn.dataset.syncitNavBound = "1";
      btn.addEventListener("click", function () {
        var logoutUrl = window.SYNCIT_LOGOUT_URL || "/api/session/logout";
        var indexUrl = window.SYNCIT_INDEX_URL || "/";
        fetch(logoutUrl, { method: "POST", credentials: "same-origin" }).finally(function () {
          window.location.assign(indexUrl);
        });
      });
    });
  }

  function applyHashNavActive() {
    var hash = (window.location.hash || "").replace(/^#/, "");
    if (!hash) return;
    var nav = document.querySelector(".syncit-app-nav");
    if (!nav) return;
    nav.querySelectorAll(".syncit-app-nav-link.is-active").forEach(function (el) {
      el.classList.remove("is-active");
      el.removeAttribute("aria-current");
    });
    var target = nav.querySelector('[data-nav-id="' + hash + '"]');
    if (!target) {
      if (hash === "student-modules") target = nav.querySelector('[data-nav-id="modules"]');
      if (hash === "registered-users") target = nav.querySelector('[data-nav-id="registered_users"]');
      if (hash === "student-analytics") target = nav.querySelector('[data-nav-id="student_analytics"]');
      if (hash === "learning-modules") target = nav.querySelector('[data-nav-id="learning_modules"]');
    }
    if (target) {
      target.classList.add("is-active");
      target.setAttribute("aria-current", "page");
    }
  }

  function scrollToHashSection() {
    var hash = (window.location.hash || "").replace(/^#/, "");
    if (!hash) return;
    var el = document.getElementById(hash);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      bindLogout();
      applyHashNavActive();
      scrollToHashSection();
    });
  } else {
    bindLogout();
    applyHashNavActive();
    scrollToHashSection();
  }

  window.addEventListener("hashchange", function () {
    applyHashNavActive();
    scrollToHashSection();
  });
})();
