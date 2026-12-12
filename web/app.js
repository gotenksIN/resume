(() => {
  const root = document.documentElement;
  const btn = document.querySelector("[data-theme-toggle]");
  const label = document.querySelector("[data-theme-label]");
  const icon = document.querySelector("[data-theme-icon]");
  const darkMedia = window.matchMedia("(prefers-color-scheme: dark)");

  const metaTag = document.querySelector('meta[name="theme-color"]');
  const themeHex = { light: "#fcfcfd", dark: "#0e1013" };
  const labels = { system: "Auto", light: "Light", dark: "Dark" };
  const icons = { system: "#i-auto", light: "#i-sun", dark: "#i-moon" };

  const currentMode = () => {
    const t = root.dataset.theme;
    return t === "light" || t === "dark" ? t : "system";
  };

  const resolvedScheme = (mode) =>
    mode === "system" ? (darkMedia.matches ? "dark" : "light") : mode;

  const applyMode = (mode) => {
    if (mode === "system") {
      delete root.dataset.theme;
      try {
        localStorage.removeItem("theme");
      } catch {}
    } else {
      root.dataset.theme = mode;
      try {
        localStorage.setItem("theme", mode);
      } catch {}
    }

    if (metaTag) {
      metaTag.setAttribute("content", themeHex[resolvedScheme(mode)]);
    }

    if (btn && label && icon) {
      label.textContent = labels[mode];
      icon.setAttribute("href", icons[mode]);
      btn.setAttribute("aria-label", `Theme: ${labels[mode]}. Activate to switch.`);
    }
  };

  applyMode(currentMode());

  if (btn) {
    btn.addEventListener("click", () => {
      const order = darkMedia.matches
        ? ["system", "light", "dark"]
        : ["system", "dark", "light"];
      const next = order[(order.indexOf(currentMode()) + 1) % order.length];
      applyMode(next);
    });
  }

  darkMedia.addEventListener("change", () => {
    if (currentMode() === "system" && metaTag) {
      metaTag.setAttribute("content", themeHex[resolvedScheme("system")]);
    }
  });

  const activeProjectTab = document.querySelector('.header-projects a[aria-current="page"]');
  const headerProjectsNav = activeProjectTab?.closest(".header-projects");
  if (activeProjectTab && headerProjectsNav && headerProjectsNav.scrollWidth > headerProjectsNav.clientWidth) {
    const navRect = headerProjectsNav.getBoundingClientRect();
    const tabRect = activeProjectTab.getBoundingClientRect();
    headerProjectsNav.scrollLeft +=
      tabRect.left - navRect.left - (navRect.width - tabRect.width) / 2;
  }

  const tocLinks = Array.from(document.querySelectorAll(".rail-toc a[href^='#']"));
  if (tocLinks.length) {
    const targets = tocLinks
      .map((link) => {
        const id = link.getAttribute("href").slice(1);
        const el = document.getElementById(id);
        return el ? { link, el } : null;
      })
      .filter(Boolean);

    if (targets.length) {
      const setActive = (activeLink) => {
        for (const { link } of targets) {
          if (link === activeLink) {
            link.setAttribute("aria-current", "true");
          } else {
            link.removeAttribute("aria-current");
          }
        }
      };

      const updateActive = () => {
        const atBottom =
          window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
        if (atBottom) {
          setActive(targets[targets.length - 1].link);
          return;
        }
        const cutoff = Math.min(200, Math.round(window.innerHeight * 0.28));
        let active = targets[0];
        for (const t of targets) {
          if (t.el.getBoundingClientRect().top <= cutoff) {
            active = t;
          }
        }
        setActive(active.link);
      };

      updateActive();
      window.addEventListener("scroll", updateActive, { passive: true });
      window.addEventListener("resize", updateActive, { passive: true });
    }
  }
})();
