const nav = document.querySelector(".nav");
const toggle = document.querySelector(".nav-toggle");
const demo = document.querySelector("[data-demo]");
const interruptBtn = document.querySelector("[data-interrupt]");
const interruptLabel = document.querySelector("[data-interrupt-label]");
const chat = document.querySelector("[data-chat]");
const lesson = document.querySelector("[data-lesson]");

const originalLesson = lesson?.textContent ?? "";

window.addEventListener(
  "scroll",
  () => {
    nav?.classList.toggle("is-scrolled", window.scrollY > 12);
  },
  { passive: true }
);

toggle?.addEventListener("click", () => {
  const open = nav.classList.toggle("is-open");
  toggle.setAttribute("aria-expanded", String(open));
  toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
});

document.querySelectorAll(".nav-links a").forEach((link) => {
  link.addEventListener("click", () => nav.classList.remove("is-open"));
});

const homePhone = document.querySelector("[data-home-phone]");
const homeKicker = document.querySelector("[data-home-kicker]");
const homeChips = document.querySelectorAll("[data-home-filter]");
const homeCourses = document.querySelectorAll("[data-home-courses] [data-audience]");

const homeLabels = {
  all: { kicker: "For you", aria: "Qamishlo home screen with courses and bedtime stories" },
  courses: { kicker: "Courses", aria: "Qamishlo home screen with adult courses" },
  bedtime: { kicker: "Bedtime", aria: "Qamishlo bedtime stories home screen" },
};

const setHomeFilter = (filter) => {
  const label = homeLabels[filter] ?? homeLabels.courses;
  if (homeKicker) homeKicker.textContent = label.kicker;
  homePhone?.setAttribute("aria-label", label.aria);

  homeChips.forEach((chip) => {
    const selected = chip.dataset.homeFilter === filter;
    chip.classList.toggle("selected", selected);
    chip.setAttribute("aria-selected", String(selected));
  });

  if (filter === "all") {
    let courses = 0;
    let bedtime = 0;
    homeCourses.forEach((card) => {
      const audience = card.dataset.audience;
      let visible = false;
      if (audience === "courses" && courses < 3) {
        visible = true;
        courses += 1;
      } else if (audience === "bedtime" && bedtime < 2) {
        visible = true;
        bedtime += 1;
      }
      card.hidden = !visible;
    });
    return;
  }

  homeCourses.forEach((card) => {
    card.hidden = card.dataset.audience !== filter;
  });
};

homeChips.forEach((chip) => {
  chip.addEventListener("click", () => setHomeFilter(chip.dataset.homeFilter));
});

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const addBubble = (role, text) => {
  const bubble = document.createElement("p");
  bubble.className = `bubble ${role}`;
  bubble.textContent = text;
  chat.appendChild(bubble);
};

interruptBtn?.addEventListener("click", async () => {
  if (interruptBtn.disabled) return;

  interruptBtn.disabled = true;
  demo.classList.add("is-paused", "is-listening");
  interruptLabel.textContent = "Listening…";
  chat.hidden = false;
  chat.replaceChildren();
  lesson.textContent = "Lesson paused. Ask anything about what you just heard.";

  await sleep(700);
  demo.classList.remove("is-listening");
  addBubble("user", "How did roads keep distant provinces loyal?");
  interruptLabel.textContent = "Answering…";

  await sleep(900);
  addBubble(
    "ai",
    "Great question. Roads weren’t just for armies - they carried tax collectors, traders, and news on a predictable schedule. A province that could reach Rome, and be reached by Rome, felt inside the system instead of forgotten at the edge."
  );

  await sleep(1600);
  interruptLabel.textContent = "Resuming";
  lesson.textContent =
    "Resuming with a fade-in… “So the map held together less by one battle than by routes people could trust - stone, law, and the stories that traveled with them.”";

  await sleep(1400);
  demo.classList.remove("is-paused", "is-listening");
  interruptLabel.textContent = "Hold to ask";
  interruptBtn.disabled = false;
  lesson.textContent = originalLesson;
});
