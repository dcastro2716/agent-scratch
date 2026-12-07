/* Portal de demostración. Chat real mediante Chainlit; saldos y movimientos ilustrativos. */
const $ = (selector) => document.querySelector(selector);
const icons = (name) => `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
const movements = [
  { name: "Supermercado Plaza", detail: "Compra con tarjeta", date: "Hoy, 10:42", amount: "− S/ 156.90", icon: "shop" },
  { name: "Transferencia recibida", detail: "Abono en tu cuenta", date: "Hoy, 09:15", amount: "+ S/ 850.00", icon: "down-left", kind: "income" },
  { name: "Comisión por transferencia", detail: "Comisión FEE-4002", date: "04 dic, 2026", amount: "− S/ 12.00", icon: "file", kind: "fee", review: true },
  { name: "Pago de servicio", detail: "Servicio de internet", date: "03 dic, 2026", amount: "− S/ 89.90", icon: "up-right" },
  { name: "Mantenimiento de cuenta", detail: "Comisión FEE-4001", date: "01 dic, 2026", amount: "− S/ 6.50", icon: "file", kind: "fee" },
];
let toastTimer;


function showToast(message) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").classList.add("visible");
  toastTimer = setTimeout(() => $("#toast").classList.remove("visible"), 4200);
}

function renderMovements(all = false) {
  $("#transactions-body").innerHTML = movements.slice(0, all ? movements.length : 4).map((m) => `<tr>
    <td><div class="transaction-description"><span class="transaction-icon ${m.kind || ""}">${icons(m.icon)}</span><div><div class="transaction-name">${m.name}</div><div class="transaction-caption">${m.detail}</div><span class="mobile-transaction-date">${m.date}</span>${m.review ? '<button class="review-fee" data-prompt="¿Por qué me cobraron S/ 12 de comisión por transferencia?">Revisar este cobro</button>' : ""}</div></div></td>
    <td class="transaction-date">${m.date}</td><td class="amount-cell transaction-amount ${m.kind === "income" ? "positive" : ""}">${m.amount}</td>
  </tr>`).join("");
}

function renderRequests() {
  $("#request-count").hidden = true;
  $("#requests-content").innerHTML = `<div class="empty-state"><span class="product-icon">${icons("file")}</span><h3>Consulta tus solicitudes en el chat</h3><p>El agente muestra el resultado y las acciones pendientes. Esta pantalla no registra solicitudes por su cuenta.</p><button class="primary-button" data-action="focus-chat">Abrir el asistente</button></div>`;
}

function navigate(view) {
  const titles = {
    inicio: ["Hola, Jhon <span class=\"greeting-dot\">.</span>", "Todo lo que necesitas, en un solo lugar."],
    movimientos: ["Tus movimientos", "Revisa los ingresos, pagos y comisiones de tu cuenta."],
    productos: ["Mis productos", "La información de tu cuenta, siempre a mano."],
    solicitudes: ["Mis solicitudes", "Consulta el estado de tus solicitudes de devolución."],
  };
  if (!titles[view]) view = "inicio";
  $("#page-title").innerHTML = titles[view][0];
  $("#page-description").textContent = titles[view][1];
  $("#overview-view").hidden = view !== "inicio";
  $("#transactions-section").hidden = !["inicio", "movimientos"].includes(view);
  $("#requests-view").hidden = view !== "solicitudes";
  $("#products-view").hidden = view !== "productos";
  $("#all-movements").hidden = view === "movimientos";
  $("#transactions-title").textContent = view === "movimientos" ? "Movimientos de diciembre" : "Últimos movimientos";
  document.querySelectorAll("[data-view]").forEach((link) => {
    const active = link.dataset.view === view;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
  });
  renderMovements(view === "movimientos");
  renderRequests();
  closeMenu();
}

function openModal(title, html) {
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = html;
  if (!$("#modal").open) $("#modal").showModal();
}

function closeMenu() {
  $("#sidebar").classList.remove("open");
  $("#menu-button").setAttribute("aria-expanded", "false");
}

let chatReady = false;
function revealChat() {
  if (!chatReady) { showToast("El chat aún no está disponible. Inicia Chainlit y recarga la página."); return; }
  const root = document.getElementById("chainlit-copilot")?.shadowRoot;
  const button = root?.getElementById("chainlit-copilot-button");
  if (button?.getAttribute("aria-expanded") === "false") button.click();
  else if (!button && !root?.querySelector("#chat-input")) window.toggleChainlitCopilot();
}
async function sendMessage(text) {
  if (!chatReady) { revealChat(); return; }
  revealChat();
  showToast("Conectando con el asistente…");
  for (let attempt = 0; attempt < 100; attempt++) {
    const root = document.getElementById("chainlit-copilot")?.shadowRoot;
    if (root?.textContent.includes("Hola, Jhon.")) {
      window.sendChainlitMessage({type: "user_message", output: text});
      showToast("Consulta enviada al asistente.");
      return;
    }
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  showToast("El chat está tardando en conectar. Escribe tu consulta directamente en el asistente.");
}

document.addEventListener("click", (event) => {
  const target = event.target.closest("[data-action], [data-prompt]");
  if (!target) return;
  if (target.dataset.prompt) {
    sendMessage(target.dataset.prompt);
    return;
  }
  switch (target.dataset.action) {
    case "movements": location.hash = "movimientos"; break;
    case "requests": location.hash = "solicitudes"; break;
    case "focus-chat": revealChat(); closeMenu(); break;
    case "refund": sendMessage("Quiero solicitar la devolución de una comisión."); break;
    case "policy": sendMessage("¿En qué casos puedo pedir una devolución?"); break;
    case "close-modal": $("#modal").close(); break;
    case "help":
      closeMenu();
      openModal("Estamos para ayudarte", `<div class="modal-copy"><p>Desde el asistente puedes consultar tus comisiones y preparar una solicitud de devolución.</p><p>Si la solicitud necesita revisión, un asesor mantiene la decisión final.</p></div><div class="modal-actions"><button class="primary-button" data-action="help-chat">Abrir el asistente</button></div>`);
      break;
    case "help-chat": $("#modal").close(); revealChat(); break;
    case "notifications":
      openModal("Notificaciones", `<div class="modal-copy"><p><strong>Bienvenido a tu espacio.</strong><br>Revisa tu cuenta y consulta las comisiones desde el chat.</p><p><strong>Tu información, protegida.</strong><br>Nunca te pediremos claves por el chat.</p></div><p class="modal-demo">Notificaciones ficticias del prototipo.</p>`);
      break;
    case "profile":
      openModal("Tu perfil", `<div class="product-line"><span class="avatar">J</span><div><h3>Jhon</h3><p>Cliente de demostración · CUS-1001</p></div></div><p class="modal-copy" style="margin-top:25px">Esta pantalla representa a un cliente con su sesión iniciada. No hay autenticación real en esta maqueta.</p>`);
      break;
    case "account":
      openModal("Tu cuenta de ahorros", `<div class="modal-copy"><p><strong>Ahorro en soles</strong><br>Cuenta terminada en 4821<br>Saldo de ejemplo: S/ 12,840.50</p><p>Todos los movimientos y saldos son ficticios.</p></div>`);
      break;
  }
});

$("#balance-toggle").addEventListener("click", () => {
  const button = $("#balance-toggle");
  const hidden = button.getAttribute("aria-pressed") !== "true";
  button.setAttribute("aria-pressed", String(hidden));
  button.setAttribute("aria-label", hidden ? "Mostrar saldo" : "Ocultar saldo");
  button.innerHTML = icons(hidden ? "eye-off" : "eye");
  $("#balance-amount").innerHTML = hidden ? "S/ ••••••" : "S/ 12,840<span>.50</span>";
});
$("#menu-button").addEventListener("click", () => {
  const open = $("#sidebar").classList.toggle("open");
  $("#menu-button").setAttribute("aria-expanded", String(open));
});
$("#modal-close").addEventListener("click", () => $("#modal").close());
$("#modal").addEventListener("click", (event) => {
  if (event.target !== $("#modal")) return;
  const bounds = $("#modal").getBoundingClientRect();
  if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) $("#modal").close();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeMenu();

  }
});
document.addEventListener("click", (event) => {
  if (!event.target.closest("#sidebar, #menu-button")) closeMenu();
});
window.addEventListener("hashchange", () => navigate(location.hash.slice(1)));
navigate(location.hash.slice(1) || "inicio");

if (typeof window.mountChainlitWidget === "function") {
  window.mountChainlitWidget({
    chainlitServer: "http://127.0.0.1:8080",
    displayMode: window.innerWidth > 1050 ? "sidebar" : "floating",
    opened: window.innerWidth > 1050,
    theme: "light", language: "es"
  });
  chatReady = true;
} else {
  showToast("No se pudo cargar el chat. Comprueba que Chainlit esté iniciado y recarga.");
}
