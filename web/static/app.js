(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const money = (value) =>
    value
      .toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
      .replace(/,/g, "\u00a0");
  const plural = (n) => `${n} receipt${n === 1 ? "" : "s"}`;

  const form = $("#upload");
  const input = $("#receipt");
  const job = $("#job");
  const photo = $("#job-photo");
  const stages = $$("#job-stages li");
  const seconds = $("#job-seconds");
  const failure = $("#job-error");
  const stageTimes = [0, 900, 3400, 4600];
  let busy = false;
  let ticker = 0;

  const setStage = (elapsed) => {
    let current = 0;
    stageTimes.forEach((time, index) => {
      if (elapsed >= time) current = index;
    });
    stages.forEach((stage, index) => {
      stage.classList.toggle("is-done", index < current);
      stage.classList.toggle("is-active", index === current);
    });
  };

  const stop = (text) => {
    window.clearInterval(ticker);
    busy = false;
    form.classList.remove("is-busy");
    job.classList.add("is-failed");
    failure.textContent = text;
    failure.hidden = false;
    input.value = "";
  };

  const read = async (file) => {
    if (busy || !file) return;
    job.hidden = false;
    job.classList.remove("is-failed");
    failure.hidden = true;
    if (!file.type.startsWith("image/")) {
      photo.removeAttribute("src");
      stages.forEach((stage) => stage.classList.remove("is-done", "is-active"));
      stop("That file is not a photo. Choose a JPG or PNG of the receipt.");
      return;
    }
    busy = true;
    form.classList.add("is-busy");
    photo.src = URL.createObjectURL(file);
    job.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
    const started = performance.now();
    setStage(0);
    seconds.textContent = "0.0";
    ticker = window.setInterval(() => {
      const elapsed = performance.now() - started;
      seconds.textContent = (elapsed / 1000).toFixed(1);
      setStage(elapsed);
    }, 100);
    const body = new FormData();
    body.append("receipt", file, file.name);
    try {
      const response = await fetch(form.action, { method: "POST", body });
      window.clearInterval(ticker);
      stages.forEach((stage) => {
        stage.classList.add("is-done");
        stage.classList.remove("is-active");
      });
      window.location.assign(response.redirected ? response.url : "/");
    } catch (error) {
      stop("The photo did not reach the server. Check the connection and add it again.");
    }
  };

  if (form && input) {
    input.addEventListener("change", () => read(input.files[0]));
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      read(input.files[0]);
    });

    let depth = 0;
    const hasFiles = (event) => Array.from(event.dataTransfer?.types || []).includes("Files");
    window.addEventListener("dragenter", (event) => {
      if (!hasFiles(event)) return;
      depth += 1;
      document.body.classList.add("is-dropping");
    });
    window.addEventListener("dragleave", (event) => {
      if (!hasFiles(event)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) document.body.classList.remove("is-dropping");
    });
    window.addEventListener("dragover", (event) => {
      if (hasFiles(event)) event.preventDefault();
    });
    window.addEventListener("drop", (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth = 0;
      document.body.classList.remove("is-dropping");
      read(event.dataTransfer.files[0]);
    });
  }

  const figure = $(".total");
  if (figure) {
    const fit = () => {
      figure.style.fontSize = "";
      const room = figure.parentElement.clientWidth;
      const need = figure.scrollWidth;
      if (need > room) {
        const size = parseFloat(getComputedStyle(figure).fontSize);
        figure.style.fontSize = (size * room) / need + "px";
      }
    };
    fit();
    window.addEventListener("resize", fit);
    if (document.fonts) document.fonts.ready.then(fit);
  }

  const lines = $$(".line");
  const months = $$(".month");
  const cats = $("#categories");
  const note = $("#filter-note");
  const clear = $("#filter-clear");
  const sumLabel = $("#sum-label");
  const sumFigure = $("#sum-figure");
  const sumCount = $("#sum-count");
  let active = "";

  const filter = (category) => {
    active = category === active ? "" : category;
    let total = 0;
    let shown = 0;
    months.forEach((month) => {
      let subtotal = 0;
      let visible = 0;
      $$(".line", month).forEach((line) => {
        const match = !active || line.dataset.category === active;
        line.hidden = !match;
        if (match) {
          subtotal += Number(line.dataset.total) || 0;
          visible += 1;
        }
      });
      month.hidden = !visible;
      $(".month-sum", month).textContent = money(subtotal);
      total += subtotal;
      shown += visible;
    });
    $$(".cat", cats).forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.category === active));
    });
    cats.classList.toggle("is-filtered", Boolean(active));
    note.textContent = active ? `${active} only` : "Newest first";
    clear.hidden = !active;
    sumLabel.textContent = active ? `${active} total` : "Total";
    sumFigure.textContent = money(total);
    sumCount.textContent = plural(shown);
  };

  if (cats && lines.length) {
    cats.addEventListener("click", (event) => {
      const button = event.target.closest(".cat");
      if (button) filter(button.dataset.category);
    });
    clear.addEventListener("click", () => filter(active));
  }

  const notice = $("#notice");
  if (notice) {
    const added = notice.textContent.match(/^Added (.+): ([\d.]+) \S+ \(.+\)$/);
    if (added) {
      const fresh = lines.find(
        (line) => line.dataset.merchant === added[1] && Number(line.dataset.amount) === Number(added[2])
      );
      if (fresh) {
        fresh.classList.add("is-fresh");
        const tag = document.createElement("span");
        tag.className = "line-new";
        tag.textContent = "Just added";
        $(".line-meta", fresh).append(tag);
        fresh.scrollIntoView({ block: "nearest" });
      }
    }
    window.history.replaceState(null, "", window.location.pathname);
  }

  const viewer = $("#viewer");
  if (viewer && typeof viewer.showModal === "function") {
    const picture = $("#viewer-photo");
    const caption = $("#viewer-caption");
    const link = $("#viewer-link");
    document.addEventListener("click", (event) => {
      const anchor = event.target.closest(".line-photo");
      if (!anchor || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      picture.src = anchor.href;
      picture.alt = `Receipt photo: ${anchor.dataset.caption}`;
      caption.textContent = anchor.dataset.caption;
      link.href = anchor.href;
      viewer.showModal();
    });
    viewer.addEventListener("click", (event) => {
      if (event.target === viewer) viewer.close();
    });
    viewer.addEventListener("close", () => picture.removeAttribute("src"));
  }
})();
