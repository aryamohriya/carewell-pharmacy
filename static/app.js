// Small scripts only for menu and password visibility; all core actions use Flask routes.
const menu = document.getElementById("mobile-toggle");
if (menu) menu.addEventListener("click", () => {
    const open = document.getElementById("nav-links").classList.toggle("open");
    menu.setAttribute("aria-expanded", String(open));
});
document.querySelectorAll("[data-password]").forEach(button => {
    button.addEventListener("click", () => {
        const input = document.getElementById(button.dataset.password);
        input.type = input.type === "password" ? "text" : "password";
        button.textContent = input.type === "password" ? "Show" : "Hide";
    });
});
