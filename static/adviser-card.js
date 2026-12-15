(function () {
  if (window.__aiGovAdviserCard) return;
  window.__aiGovAdviserCard = true;

  function finePointer() {
    return window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  }

  function reducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function setOpen(root, open) {
    var trigger = root.querySelector(".nav-logo");
    var card = root.querySelector(".adviser-card");
    if (!trigger || !card) return;
    root.classList.toggle("is-open", open);
    trigger.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      card.hidden = false;
      return;
    }
    if (reducedMotion()) {
      card.hidden = true;
      return;
    }
    window.setTimeout(function () {
      if (!root.classList.contains("is-open")) card.hidden = true;
    }, 160);
  }

  document.addEventListener("mouseover", function (event) {
    if (!finePointer()) return;
    var root = event.target.closest && event.target.closest(".nav-adviser");
    if (!root) return;
    setOpen(root, true);
  });

  document.addEventListener("mouseout", function (event) {
    if (!finePointer()) return;
    var root = event.target.closest && event.target.closest(".nav-adviser");
    if (!root || root.contains(event.relatedTarget)) return;
    if (root.contains(document.activeElement)) return;
    setOpen(root, false);
  });

  var touchOpened = false;

  document.addEventListener("pointerdown", function (event) {
    var trigger = event.target.closest && event.target.closest(".nav-adviser .nav-logo");
    if (!trigger || finePointer()) {
      touchOpened = false;
      return;
    }
    touchOpened = trigger.getAttribute("aria-expanded") === "true";
  }, true);

  document.addEventListener("focusin", function (event) {
    var root = event.target.closest && event.target.closest(".nav-adviser");
    if (!root) return;
    setOpen(root, true);
  });

  document.addEventListener("focusout", function (event) {
    var root = event.target.closest && event.target.closest(".nav-adviser");
    if (!root) return;
    window.setTimeout(function () {
      if (!root.contains(document.activeElement)) setOpen(root, false);
    }, 0);
  });

  document.addEventListener("click", function (event) {
    var copy = event.target.closest && event.target.closest("[data-copy]");
    if (copy) {
      var value = copy.getAttribute("data-copy") || "";
      var done = copy.getAttribute("data-copied") || "Copiado";
      var label = copy.textContent;
      var mark = function () {
        copy.textContent = done;
        window.setTimeout(function () { copy.textContent = label; }, 1600);
      };
      var fallback = function () {
        var input = copy.parentNode && copy.parentNode.querySelector("input, textarea");
        if (!input) return;
        input.focus();
        input.select();
        try {
          if (document.execCommand("copy")) mark();
        } catch (error) { /* o campo fica seleccionado */ }
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(value).then(mark, fallback);
      } else {
        fallback();
      }
    }

    var trigger = event.target.closest && event.target.closest(".nav-adviser .nav-logo");
    if (trigger && !finePointer() && event.detail > 0) {
      var touchRoot = trigger.closest(".nav-adviser");
      var alreadyOpen = touchOpened === true;
      touchOpened = false;
      if (!alreadyOpen) {
        event.preventDefault();
        setOpen(touchRoot, true);
        return;
      }
    }

    document.querySelectorAll(".nav-adviser.is-open").forEach(function (root) {
      if (!root.contains(event.target)) setOpen(root, false);
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || event.defaultPrevented) return;
    var root = document.querySelector(".nav-adviser.is-open");
    if (!root) return;
    var trigger = root.querySelector(".nav-logo");
    setOpen(root, false);
    if (trigger) trigger.focus();
  });
})();
