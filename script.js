// English / Hebrew switch on the story shelf.
const shelf = document.querySelector("[data-stories]");
const buttons = document.querySelectorAll("[data-lang]");

for (const button of buttons) {
  button.addEventListener("click", () => {
    const lang = button.dataset.lang;
    for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
    shelf.lang = lang;
    shelf.dir = lang === "he" ? "rtl" : "ltr";
    for (const text of shelf.querySelectorAll("[data-text]")) text.hidden = text.dataset.text !== lang;
  });
}
