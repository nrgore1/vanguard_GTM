"use strict";
(() => {
  const entries = [
    ["Portfolio / Founder", "/founder", "portfolio"],
    ["Vireoka / LiqMint", "/liqmint/", "vireoka"],
    ["Atmakosh / WeddingOS", "/marketing/", "atmakosh"],
  ];
  const path = location.pathname;
  const active = path.startsWith("/liqmint") ? "vireoka" : path.startsWith("/marketing") ? "atmakosh" : "portfolio";
  const header = document.createElement("header");
  header.className = "vg-workspaces";
  const brand = document.createElement("a");
  brand.className = "vg-workspaces-brand";
  brand.href = active === "portfolio" ? "/founder" : entries.find((entry) => entry[2] === active)[1];
  brand.textContent = "Vanguard";
  const nav = document.createElement("nav");
  nav.setAttribute("aria-label", "Vanguard workspaces");
  for (const [label, href, scope] of entries) {
    const link = document.createElement("a");
    link.href = href;
    link.textContent = label;
    if (scope === active) link.setAttribute("aria-current", "true");
    nav.append(link);
  }
  const help = document.createElement("p");
  help.textContent = "Choose a workspace. Each account keeps its own sign-in and permissions.";
  header.append(brand, nav, help);
  document.body.prepend(header);
  if (active === "portfolio") document.body.classList.add("vg-portfolio-shell");
})();
