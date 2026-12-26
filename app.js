const $ = (id) => document.getElementById(id);
const canvas = $("after");
let cutout = null, background = "", baseName = "picture", busy = false;

// ---- site colour ----
function setTheme(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const root = document.documentElement.style;
  root.setProperty("--main", hex);
  // dark text on light colours, white text on dark ones
  root.setProperty("--on", r * 0.299 + g * 0.587 + b * 0.114 > 150 ? "#0f172a" : "#fff");
  $("themePick").value = hex;
  try { localStorage.setItem("theme", hex); } catch {}
}
document.querySelectorAll(".dot").forEach((d) => (d.onclick = () => setTheme(d.dataset.theme)));
$("themePick").oninput = (e) => setTheme(e.target.value);
try { const t = localStorage.getItem("theme"); if (t) setTheme(t); } catch {}

// ---- picture background colour ----
function draw() {
  if (!cutout) return;
  canvas.width = cutout.width;
  canvas.height = cutout.height;
  const ctx = canvas.getContext("2d");
  if (background) {
    ctx.fillStyle = background;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  }
  ctx.drawImage(cutout, 0, 0);
  canvas.classList.toggle("checker", !background);
}
function choose(colour, button) {
  background = colour;
  document.querySelectorAll(".sw").forEach((s) => s.classList.toggle("on", s === button));
  draw();
}
document.querySelectorAll(".sw").forEach((s) => (s.onclick = () => choose(s.dataset.bg, s)));
$("bgPick").oninput = (e) => choose(e.target.value, null);

// ---- the strong AI runs inside the browser ----
const LIB = "https://cdn.jsdelivr.net/npm/@imgly/background-removal@1.7.0/+esm";

async function shrink(file, max = 1600) {
  const img = await createImageBitmap(file);
  const k = Math.min(1, max / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * k);
  c.height = Math.round(img.height * k);
  c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
  return new Promise((done) => c.toBlob(done, "image/png"));
}

async function removeInBrowser(file, model) {
  const { removeBackground } = await import(LIB);
  return removeBackground(await shrink(file), {
    model,
    output: { format: "image/png" },
    progress: (key, current, total) => {
      $("status").textContent = key.startsWith("fetch") && total
        ? `Downloading the AI (first time only)... ${Math.round((current / total) * 100)}%`
        : "Removing background... please wait.";
    },
  });
}

// ---- backup: the small AI on the server ----
async function removeOnServer(file) {
  const form = new FormData();
  form.append("image", file);
  const res = await fetch("/api/remove", { method: "POST", body: form });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.error || "The server had a problem. Try again in a minute.");
  }
  return res.blob();
}

// ---- upload ----
async function upload(file) {
  if (!file || busy) return;
  const max = Number($("drop").dataset.max);
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type))
    return ($("status").textContent = "Use a JPG, PNG or WEBP picture.");
  if (file.size > max * 1024 * 1024)
    return ($("status").textContent = `The picture is over ${max} MB.`);
  busy = true;
  $("result").hidden = true;
  $("status").textContent = "Removing background... please wait.";
  try {
    let blob, basic = false;
    let reason = "";
    // try the best model first, then a lighter one, then the server
    for (const model of ["isnet_fp16", "isnet_quint8"]) {
      try {
        blob = await removeInBrowser(file, model);
        break;
      } catch (err) {
        console.warn(model, err);
        reason = String((err && err.message) || err).slice(0, 160);
        $("status").textContent = "Trying a lighter AI... please wait.";
      }
    }
    if (!blob) {
      $("status").textContent = "Using the basic version... please wait.";
      blob = await removeOnServer(file);
      basic = true;
    }
    cutout = await createImageBitmap(blob);
    URL.revokeObjectURL($("before").src);
    $("before").src = URL.createObjectURL(file);
    baseName = file.name.replace(/\.[^.]+$/, "");
    draw();
    $("result").hidden = false;
    $("status").textContent = basic ? `Done (basic quality). Strong AI error: ${reason}` : "Done!";
  } catch (err) {
    $("status").textContent = err instanceof TypeError ? "No connection. Check your internet." : err.message;
  } finally {
    busy = false;
    $("file").value = "";
  }
}
$("file").onchange = (e) => upload(e.target.files[0]);
const drop = $("drop");
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); upload(e.dataTransfer.files[0]); };

$("download").onclick = () =>
  canvas.toBlob((blob) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${baseName}-clearcut.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }, "image/png");
