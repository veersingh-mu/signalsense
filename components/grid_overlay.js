// Development only: press G to show or hide the page grid. It reads the same variables as the page.
(() => {
  if (window.gridOverlay) return;
  const box = window.gridOverlay = document.createElement("div");
  box.id = "grid-overlay";
  box.hidden = true;
  box.setAttribute("aria-hidden", "true");
  document.body.append(box);
  const draw = () => {
    const count = +getComputedStyle(document.documentElement).getPropertyValue("--grid-columns");
    box.style.width = document.querySelector('[data-testid="stMain"]').clientWidth + "px";
    box.replaceChildren(...Array.from({ length: count }, () => document.createElement("i")));
  };
  addEventListener("resize", draw);
  addEventListener("keydown", (e) => {
    if (e.key.toLowerCase() !== "g" || e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.("input, textarea, [contenteditable]")) return;
    draw();
    box.hidden = !box.hidden;
  });
})();
