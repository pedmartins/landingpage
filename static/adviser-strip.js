(function () {
  if (window.__aiGovAdviserStrip) return;
  window.__aiGovAdviserStrip = true;

  var strip = document.getElementById("adviser-strip");
  if (!strip) return;
  var inner = strip.querySelector(".adviser-strip-inner");
  var viewport = strip.querySelector(".adv-viewport");
  var track = strip.querySelector(".adv-track");
  var prev = strip.querySelector(".adv-prev");
  var next = strip.querySelector(".adv-next");
  var dots = strip.querySelector(".adv-dots");
  if (!inner || !viewport || !track || !prev || !next || !dots) return;

  var lang = strip.getAttribute("data-lang") === "en" ? "en" : "pt";
  var CLOSE_DELAY = 280;
  var open = false;
  var index = 0;
  var closeTimer = null;
  var lastTrigger = null;
  var touchWasOpen = false;
  var lockFocus = false;
  var suppressClose = false;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function finePointer() {
    return window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  }

  function triggers() {
    return Array.prototype.slice.call(document.querySelectorAll("[data-adviser-strip]"));
  }

  function matchTrigger(node) {
    if (!node || !node.closest) return null;
    return node.closest("[data-adviser-strip]");
  }

  function isToggle(trigger) {
    return !!(trigger && trigger.getAttribute("data-adviser-strip") === "toggle");
  }

  function isHomePage() {
    var path = window.location.pathname || "/";
    if (path.length > 1 && path.charAt(path.length - 1) === "/") {
      path = path.slice(0, -1);
    }
    return path === "" || path === "/" || path === "/en" || path === "/pt";
  }

  function cards() {
    return Array.prototype.slice.call(track.querySelectorAll(".adv-card"));
  }

  function cancelClose() {
    if (closeTimer) {
      window.clearTimeout(closeTimer);
      closeTimer = null;
    }
  }

  function scheduleClose() {
    if (!finePointer()) return;
    cancelClose();
    closeTimer = window.setTimeout(function () {
      setOpen(false);
    }, CLOSE_DELAY);
  }

  function syncNavHeight() {
    var nav = document.querySelector("nav");
    if (!nav) return;
    var height = Math.ceil(nav.getBoundingClientRect().height);
    if (height > 0) {
      document.documentElement.style.setProperty("--site-nav-h", height + "px");
    }
  }

  function metrics() {
    var list = cards();
    var viewW = viewport.clientWidth;
    var card = list[0];
    if (!card || !viewW) {
      return { step: viewW || 1, maxOffset: 0, stops: 1 };
    }
    var gap = parseFloat(window.getComputedStyle(track).columnGap) || 0;
    var cardW = card.getBoundingClientRect().width;
    if (cardW < 8) return { step: viewW, maxOffset: 0, stops: 1 };
    var visible = Math.max(1, Math.floor((viewW + gap) / (cardW + gap)));
    var step = Math.max(cardW, visible * (cardW + gap));
    var maxOffset = Math.max(0, track.scrollWidth - viewW);
    var stops = 1;
    if (maxOffset > 8) {
      var covered = 0;
      while (covered < maxOffset - 8 && stops < list.length) {
        var nextOffset = Math.min(covered + step, maxOffset);
        if (nextOffset <= covered + 8) break;
        covered = nextOffset;
        stops += 1;
      }
    }
    return { step: step, maxOffset: maxOffset, stops: stops };
  }

  function renderDots(stops) {
    if (dots.childElementCount !== stops) {
      dots.textContent = "";
      for (var n = 0; n < stops; n += 1) {
        var button = document.createElement("button");
        button.type = "button";
        button.className = "adv-dot";
        button.setAttribute(
          "aria-label",
          (lang === "en" ? "Go to group " : "Ir para o grupo ") + (n + 1)
        );
        button.addEventListener("click", function (event) {
          var dot = event.currentTarget;
          go(Array.prototype.indexOf.call(dots.children, dot));
        });
        dots.appendChild(button);
      }
    }
    Array.prototype.forEach.call(dots.children, function (dot, n) {
      var active = n === index;
      dot.classList.toggle("is-active", active);
      if (active) dot.setAttribute("aria-current", "true");
      else dot.removeAttribute("aria-current");
    });
  }

  function apply(animate) {
    var measure = metrics();
    if (index > measure.stops - 1) index = measure.stops - 1;
    if (index < 0) index = 0;
    var offset = Math.min(index * measure.step, measure.maxOffset);
    if (!animate || reduceMotion) track.style.transition = "none";
    track.style.transform = "translateX(" + (-offset) + "px)";
    if (!animate || reduceMotion) {
      track.offsetHeight;
      track.style.transition = "";
    }
    prev.setAttribute("aria-disabled", index <= 0 ? "true" : "false");
    next.setAttribute("aria-disabled", index >= measure.stops - 1 ? "true" : "false");
    renderDots(measure.stops);
  }

  function layout(animate) {
    prev.hidden = true;
    next.hidden = true;
    dots.hidden = true;
    var idle = metrics();
    var overflows = idle.maxOffset > 8 && cards().length > 1;
    if (!overflows) {
      index = 0;
      track.style.transform = "translateX(0px)";
      return;
    }
    prev.hidden = false;
    next.hidden = false;
    var fitted = metrics();
    dots.hidden = fitted.stops < 2;
    apply(animate);
  }

  function contentHeight() {
    var previous = strip.style.height;
    var transition = strip.style.transition;
    strip.style.transition = "none";
    strip.style.height = "auto";
    var height = inner.offsetHeight;
    strip.style.height = previous;
    strip.style.transition = transition;
    return height;
  }

  function measureOpenHeight() {
    if (!open) return;
    var height = contentHeight();
    if (height > 0) strip.style.height = height + "px";
  }

  function setExpanded(value) {
    triggers().forEach(function (trigger) {
      trigger.setAttribute("aria-expanded", value ? "true" : "false");
    });
  }

  function finishClose() {
    if (open) return;
    strip.classList.remove("is-open");
    strip.inert = true;
  }

  function releaseFocusToTrigger() {
    if (!lastTrigger || !strip.contains(document.activeElement)) return;
    lockFocus = true;
    lastTrigger.focus();
    lockFocus = false;
  }

  function setOpen(next, trigger) {
    if (trigger) lastTrigger = trigger;
    if (next && !cards().length) return;
    if (next) cancelClose();
    if (next === open) {
      if (next) measureOpenHeight();
      return;
    }
    open = next;
    setExpanded(next);
    if (next) {
      strip.inert = false;
      strip.setAttribute("aria-hidden", "false");
      strip.classList.add("is-open");
      layout(false);
      var height = contentHeight();
      if (!height) {
        strip.style.height = "auto";
        height = contentHeight();
      }
      strip.style.height = "0px";
      strip.offsetHeight;
      strip.style.height = height + "px";
      return;
    }
    releaseFocusToTrigger();
    strip.setAttribute("aria-hidden", "true");
    strip.style.height = "0px";
    if (reduceMotion) finishClose();
    else window.setTimeout(finishClose, 380);
  }

  function go(nextIndex) {
    var measure = metrics();
    if (nextIndex < 0 || nextIndex > measure.stops - 1) return;
    index = nextIndex;
    apply(true);
    measureOpenHeight();
  }

  function focusables() {
    return Array.prototype.filter.call(
      strip.querySelectorAll("a[href], button"),
      function (el) {
        if (el.disabled || el.hidden || (el.closest && el.closest("[hidden]"))) return false;
        return true;
      }
    );
  }

  function closeMobileNav() {
    document.querySelectorAll("nav.nav-open").forEach(function (nav) {
      nav.classList.remove("nav-open");
      var button = nav.querySelector(".nav-toggle");
      if (!button) return;
      button.setAttribute("aria-expanded", "false");
      button.setAttribute("aria-label", button.getAttribute("data-label-open") || "Abrir menu");
      var icon = button.querySelector(".nav-toggle-icon");
      if (icon) icon.textContent = "\u2630";
    });
    var backdrop = document.querySelector(".nav-backdrop");
    if (backdrop) backdrop.classList.remove("is-visible");
  }

  function pointerStillInside(node) {
    return !!(node && (matchTrigger(node) || strip.contains(node)));
  }

  triggers().forEach(function (trigger) {
    trigger.addEventListener("mouseenter", function () {
      if (!finePointer() || isToggle(trigger)) return;
      cancelClose();
      setOpen(true, trigger);
    });
    trigger.addEventListener("mouseleave", function (event) {
      if (!finePointer() || isToggle(trigger)) return;
      if (pointerStillInside(event.relatedTarget)) return;
      scheduleClose();
    });
  });

  strip.addEventListener("mouseenter", function () {
    if (!finePointer()) return;
    cancelClose();
    if (!open) setOpen(true, lastTrigger);
  });

  strip.addEventListener("mouseleave", function (event) {
    if (!finePointer()) return;
    if (pointerStillInside(event.relatedTarget)) return;
    scheduleClose();
  });

  document.addEventListener("focusin", function (event) {
    if (lockFocus) return;
    var trigger = matchTrigger(event.target);
    if (trigger && isToggle(trigger)) return;
    if (trigger || strip.contains(event.target)) {
      cancelClose();
      setOpen(true, trigger || lastTrigger);
    }
  });

  document.addEventListener("focusout", function () {
    window.setTimeout(function () {
      if (suppressClose || lockFocus) return;
      var active = document.activeElement;
      if (matchTrigger(active) || (active && strip.contains(active))) return;
      if (open) setOpen(false);
    }, 0);
  });

  document.addEventListener("pointerdown", function (event) {
    var trigger = matchTrigger(event.target);
    if (!trigger || finePointer()) return;
    touchWasOpen = open;
  }, true);

  document.addEventListener("click", function (event) {
    var trigger = matchTrigger(event.target);
    if (trigger && isToggle(trigger)) {
      if (!isHomePage()) return;
      event.preventDefault();
      event.stopPropagation();
      suppressClose = true;
      closeMobileNav();
      setOpen(!open, trigger);
      window.setTimeout(function () { suppressClose = false; }, 400);
      return;
    }
    if (trigger && !finePointer()) {
      if (!touchWasOpen) {
        event.preventDefault();
        event.stopPropagation();
        suppressClose = true;
        closeMobileNav();
        setOpen(true, trigger);
        window.setTimeout(function () { suppressClose = false; }, 400);
        return;
      }
      closeMobileNav();
      return;
    }
    if (!finePointer() && open && !strip.contains(event.target) && !trigger) {
      setOpen(false);
    }
  }, true);

  prev.addEventListener("click", function () {
    if (prev.getAttribute("aria-disabled") === "true") return;
    go(index - 1);
  });
  next.addEventListener("click", function () {
    if (next.getAttribute("aria-disabled") === "true") return;
    go(index + 1);
  });

  dots.addEventListener("click", function (event) {
    event.stopPropagation();
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      if (!open) return;
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
      return;
    }
    if (!open) return;
    var onTrigger = matchTrigger(event.target);
    var inside = strip.contains(event.target);
    if (!onTrigger && !inside) return;
    if ((event.key === "ArrowDown" || event.key === "ArrowUp") && onTrigger) {
      var target = focusables();
      if (!target.length) return;
      event.preventDefault();
      (event.key === "ArrowUp" ? target[target.length - 1] : target[0]).focus();
      return;
    }
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      event.stopPropagation();
      go(index + (event.key === "ArrowRight" ? 1 : -1));
      return;
    }
    if (event.key !== "Tab") return;
    var items = focusables();
    if (!items.length) return;
    if (!event.shiftKey && onTrigger) {
      event.preventDefault();
      items[0].focus();
      return;
    }
    if (event.shiftKey && event.target === items[0] && lastTrigger) {
      event.preventDefault();
      lastTrigger.focus();
    }
  }, true);

  var startX = null;
  track.addEventListener("touchstart", function (event) {
    startX = event.touches[0].clientX;
  }, { passive: true });
  track.addEventListener("touchend", function (event) {
    if (startX === null) return;
    var delta = event.changedTouches[0].clientX - startX;
    if (Math.abs(delta) > 40) go(index + (delta < 0 ? 1 : -1));
    startX = null;
  });

  window.addEventListener("resize", function () {
    syncNavHeight();
    if (!open) return;
    layout(false);
    measureOpenHeight();
  });

  if (window.ResizeObserver) {
    var observer = new ResizeObserver(function () {
      if (open) measureOpenHeight();
    });
    observer.observe(inner);
  }

  function requestedOpen() {
    try {
      var params = new URLSearchParams(window.location.search);
      if (params.get("consultores") === "1") return true;
    } catch (e) {}
    var hash = (window.location.hash || "").replace(/^#/, "");
    return hash === "consultores" || hash === "advisers";
  }

  function openFromRequest() {
    if (!requestedOpen()) return;
    setOpen(true, triggers()[0] || null);
    layout(false);
    measureOpenHeight();
  }

  syncNavHeight();
  window.addEventListener("load", function () {
    syncNavHeight();
    openFromRequest();
  });
  openFromRequest();
})();
