const sidebar = document.querySelector(".sidebar");
const menuBtn = document.querySelector(".menu-btn");
if (menuBtn && sidebar) {
  menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
}

const themeBtn = document.getElementById("theme-toggle");
if (themeBtn) {
  const label = () => (document.documentElement.dataset.theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
  themeBtn.setAttribute("aria-label", label());
  themeBtn.title = label();
  themeBtn.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("kenmd-theme", next);
    themeBtn.setAttribute("aria-label", label());
    themeBtn.title = label();
  });
}

document.querySelectorAll("[data-toggle]").forEach((button) => {
  button.addEventListener("click", () => {
    const panel = document.getElementById(button.dataset.toggle);
    const open = panel.classList.toggle("open");
    button.classList.toggle("open", open);
    button.setAttribute("aria-expanded", open ? "true" : "false");
  });
});
