// static/js/base.js
console.log("¡JavaScript cargado!");

document.getElementById("anio").textContent = new Date().getFullYear();

const currentPath = window.location.pathname;
document.querySelectorAll(".nav-link").forEach((link) => {
  const href = link.getAttribute("href");
  if (!href || href === "#") {
    return;
  }

  const linkPath = new URL(link.href, window.location.origin).pathname;
  link.classList.toggle("active", linkPath === currentPath);
});