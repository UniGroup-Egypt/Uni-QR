"use strict";
// The studio page. Uploaded scripts run in worker.js; whatever comes back from there is untrusted text:
// it only ever reaches the page through textContent, and the server checks it again.
const $ = id => document.getElementById(id);
const LOAD_MS = 90_000, SCRIPT_MS = 60_000, MAX_BYTES = 10 * 1024 * 1024, BORDER = 4;
const SLUG = /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/;
const here = new URL(".", location.href);

let me = { user: null, companyUrl: "", instance: "" };
let designs = [], draft = null, replaceSlug = "", spare = null, runner = null, busy = false, qr = null;
let companyCheck = Promise.resolve(false), companyReady = false;

async function api(path, body, method) {
    const headers = { "X-Studio": "1" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const response = await fetch("_/api/" + path, {
        method: method || (body === undefined ? "GET" : "POST"), headers,
        body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (response.ok) return data;
    if (response.status === 401 && path !== "login") showLogin();
    const error = new Error(data.error || "السيرفر ردّ بخطأ " + response.status);
    error.status = response.status;
    throw error;
}

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function button(text, onClick, className) {
    const node = el("button", className, text);
    node.type = "button";
    node.addEventListener("click", onClick);
    return node;
}

// ---------------------------------------------------------------- session
function showLogin() {
    for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
    $("studio").hidden = $("account").hidden = true;
    $("login").hidden = false;
    $("user").focus();
}

async function showStudio() {
    $("login").hidden = true;
    $("studio").hidden = $("account").hidden = false;
    $("who").textContent = me.user;
    companyCheck = checkCompany();
    spare = spare || spawnPython();
    await loadDesigns();
}

// Does the company address already reach this same installation?
async function checkCompany() {
    companyReady = false;
    if (me.companyUrl && me.companyUrl !== location.origin) {
        try {
            const response = await fetch(me.companyUrl + here.pathname + "_/api/ping",
                { cache: "no-store", signal: AbortSignal.timeout(6000) });
            companyReady = (await response.json()).instance === me.instance;
        } catch { /* not set up yet */ }
    }
    return companyReady;
}

$("login-form").addEventListener("submit", async event => {
    event.preventDefault();
    $("login-error").textContent = "";
    try {
        await api("login", { user: $("user").value, password: $("password").value });
        $("password").value = "";
        me = await api("me");
        if (!me.user) throw new Error("المتصفح رافض الكوكي. افتح الصفحة على https");
        await showStudio();
    } catch (error) { $("login-error").textContent = error.message; }
});

$("btn-logout").addEventListener("click", async () => { await api("logout", {}); location.reload(); });

$("btn-password").addEventListener("click", () => {
    $("password-form").reset();
    $("password-error").textContent = "";
    $("password-dialog").showModal();
});
$("password-cancel").addEventListener("click", () => $("password-dialog").close());
$("password-form").addEventListener("submit", async event => {
    event.preventDefault();
    if ($("next").value !== $("repeat").value) { $("password-error").textContent = "الكلمتين الجداد مش زي بعض"; return; }
    try {
        await api("password", { current: $("current").value, next: $("next").value });
        $("password-dialog").close();
        status("كلمة المرور اتغيرت");
    } catch (error) { $("password-error").textContent = error.message; }
});

// ---------------------------------------------------------------- python
function spawnPython() {
    const worker = new Worker("_/worker.js", { type: "module" });
    const ready = new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error("بايثون ما حمّلش. تأكد من النت وجرّب تاني")), LOAD_MS);
        const fail = () => { clearTimeout(timer); reject(new Error("ما قدرتش أحمّل بايثون من cdn.jsdelivr.net. تأكد من النت")); };
        worker.onmessage = ({ data }) => { if (!data.ready) return fail(); clearTimeout(timer); resolve(); };
        worker.onerror = event => { event.preventDefault(); fail(); };
    });
    ready.catch(() => {});
    return { worker, ready };
}

// One worker per run, so a script never sees what an earlier one left behind.
async function runPython(script, files) {
    const python = spare || spawnPython();
    spare = null;
    try {
        await python.ready;
        status("بشغّل السكربت…");
        runner = runner || await (await fetch("_/design_runner.py")).text();
        return await new Promise((resolve, reject) => {
            const timer = setTimeout(() => reject(new Error("السكربت أخد أكتر من دقيقة، غالباً فيه loop مابيخلصش")), SCRIPT_MS);
            python.worker.onmessage = ({ data }) => {
                clearTimeout(timer);
                if (typeof data.result === "string") resolve(JSON.parse(data.result));
                else reject(new Error(String(data.fatal)));
            };
            python.worker.onerror = event => { event.preventDefault(); clearTimeout(timer); reject(new Error("بايثون وقف فجأة")); };
            python.worker.postMessage({ runner, script, files });
        });
    } finally {
        python.worker.terminate();
        spare = spawnPython();
    }
}

// ---------------------------------------------------------------- upload and preview
function status(text) { $("status").textContent = text; }

function fail(message, line, source) {
    status("");
    $("failure").hidden = false;
    $("failure-text").textContent = line ? `سطر ${line}: ${message}` : message;
    $("failure-code").hidden = !(line && source);
    if (line && source) {
        const first = Math.max(0, line - 3);
        $("failure-code").textContent = new TextDecoder().decode(source).split("\n").slice(first, line + 2)
            .map((text, i) => `${first + i + 1 === line ? ">" : " "} ${first + i + 1} | ${text}`).join("\n");
    }
}

function toBase64(bytes) {
    let text = "";
    for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(text);
}

async function upload(list) {
    const picked = [...list];
    if (busy || !picked.length) return;
    $("failure").hidden = $("review").hidden = true;
    draft = null;
    const scripts = picked.filter(f => f.name.toLowerCase().endsWith(".py"));
    if (scripts.length !== 1) return fail("اختار ملف .py واحد (ومعاه الصور لو السكربت محتاجها)");
    if (picked.reduce((sum, f) => sum + f.size, 0) > MAX_BYTES) return fail("الملفات أكبر من 10 ميجا");
    busy = true;
    try {
        status("بحمّل بايثون… (أول مرة بتاخد ثواني)");
        const files = await Promise.all(picked.map(async f => ({ name: f.name, bytes: new Uint8Array(await f.arrayBuffer()) })));
        const script = files.find(f => f.name === scripts[0].name);
        const out = await runPython(script.name, files);
        if (out.error) return fail(String(out.error), Number(out.line) || null, script.bytes);
        status("بجهّز المعاينة…");
        const asUpload = f => ({ name: f.name, data: toBase64(f.bytes) });
        const created = await api("drafts", {
            script: asUpload(script),
            inputs: files.filter(f => f !== script).map(asUpload),
            files: Object.entries(out.files).map(([name, data]) => ({ name, data })),
            title: String(out.title || ""),
        });
        showReview(created, out, script.name);
    } catch (error) {
        fail(error.message);
    } finally {
        busy = false;
        $("files").value = "";
    }
}

function showReview(created, out, script) {
    draft = created.id;
    const preview = new URL(created.preview, here).href;
    $("preview").src = preview;
    $("open-preview").href = preview;
    $("review-title").textContent = String(out.title || script);
    const fromName = script.toLowerCase().replace(/\.py$/, "").replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+/, "").slice(0, 40).replace(/-+$/, "");
    $("slug").value = replaceSlug || (SLUG.test(out.slug) ? out.slug : "") || fromName || "design";
    $("log-box").hidden = !out.log;
    $("log").textContent = String(out.log || "");
    $("publish-error").textContent = "";
    $("review").hidden = false;
    status("المعاينة جاهزة. لو كله تمام دوس انشر.");
    slugChanged();
    $("review").scrollIntoView({ behavior: "smooth", block: "start" });
}

const published = slug => designs.some(d => d.slug === slug);

function slugChanged() {
    const slug = $("slug").value.trim();
    const valid = SLUG.test(slug);
    $("slug-url").textContent = valid ? new URL(slug + "/", here).href : "";
    $("slug-note").textContent = !valid ? "حروف إنجليزي صغيرة وأرقام وشرطة (-) بس"
        : published(slug) ? "الاسم ده منشور: النشر هيستبدله، والكود المطبوع هيفتح التصميم الجديد" : "";
    $("btn-publish").disabled = !valid;
    $("btn-publish").textContent = published(slug) ? "استبدل التصميم المنشور" : "انشر";
}
$("slug").addEventListener("input", slugChanged);

$("btn-publish").addEventListener("click", async () => {
    const slug = $("slug").value.trim();
    const replace = published(slug);
    if (replace && !confirm(`تستبدل التصميم المنشور على ${slug}؟ النسخة القديمة بتفضل محفوظة على السيرفر.`)) return;
    $("btn-publish").disabled = true;
    $("publish-error").textContent = "";
    try {
        await api("publish", { draft, slug, replace });
        draft = null;
        replaceSlug = "";
        $("review").hidden = true;
        $("preview").removeAttribute("src");
        status("");
        await loadDesigns();
        await showQr(slug, replace ? "اتحدّث التصميم" : "اتنشر التصميم");
    } catch (error) {
        if (error.message === "exists") await loadDesigns();   // published meanwhile: the button now says replace
        else $("publish-error").textContent = error.message;
        slugChanged();
    }
});

$("files").addEventListener("change", event => upload(event.target.files));
for (const type of ["dragenter", "dragover", "dragleave", "drop"]) {
    $("drop").addEventListener(type, event => {
        event.preventDefault();
        $("drop").classList.toggle("over", type === "dragenter" || type === "dragover");
        if (type === "drop") upload(event.dataTransfer.files);
    });
}

// ---------------------------------------------------------------- published designs
async function loadDesigns() {
    designs = await api("designs");
    $("empty").hidden = designs.length > 0;
    $("designs").replaceChildren(...designs.map(design => {
        const item = el("li"), info = el("div", "info"), actions = el("div", "actions");
        const updated = new Date(design.updated).toLocaleString("ar-EG", { dateStyle: "medium", timeStyle: "short" });
        info.append(el("b", "", design.title), el("span", "", here.pathname + design.slug + "/"), el("small", "", "آخر تحديث " + updated));
        const open = el("a", "btn", "فتح");
        Object.assign(open, { href: design.slug + "/", target: "_blank", rel: "noopener" });
        const script = el("a", "btn", "السكربت");
        Object.assign(script, { href: `_/api/designs/${design.slug}/script`, download: design.slug + ".py" });
        actions.append(open, button("كود QR", () => showQr(design.slug, design.title)), script,
            button("استبدال", () => {
                replaceSlug = design.slug;
                status(`ارفع السكربت الجديد وهيتنشر على نفس اللينك: ${design.slug}`);
                $("upload").scrollIntoView({ behavior: "smooth" });
            }),
            button("حذف", async () => {
                if (!confirm(`تحذف ${design.slug}؟ اللينك والكود المطبوع هيبطّلوا يشتغلوا.`)) return;
                await api("designs/" + design.slug, undefined, "DELETE");
                await loadDesigns();
            }, "danger"));
        item.append(info, actions);
        return item;
    }));
}

// ---------------------------------------------------------------- QR code
const loadImage = src => new Promise(resolve => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => resolve(null);
    image.src = src;
});

async function showQr(slug, heading) {
    await companyCheck;
    const logo = await loadImage(`${slug}/qr-logo.png?v=${Date.now()}`);
    qr = { slug, logo };
    const addresses = [location.origin];
    if (me.companyUrl && me.companyUrl !== location.origin) addresses.push(me.companyUrl);
    $("qr-address").replaceChildren(...addresses.map(address => new Option(address.replace(/^https?:\/\//, ""), address)));
    $("qr-address-row").hidden = addresses.length < 2;
    $("qr-address").value = companyReady ? me.companyUrl : location.origin;
    $("qr-heading").textContent = heading;
    $("qr-copy").textContent = "انسخ اللينك";
    drawQr();
    $("qr-dialog").showModal();
}

function drawQr() {
    const address = $("qr-address").value;
    const page = address + here.pathname + qr.slug + "/";
    $("qr-link").href = $("qr-link").textContent = page;
    $("qr-note").textContent = companyReady || !me.companyUrl || me.companyUrl === location.origin ? ""
        : address === me.companyUrl ? "العنوان ده لسه مش شغال: ما تطبعش الكود ده قبل ما اللينك يفتح"
        : `عنوان الشركة ${me.companyUrl.replace("https://", "")} لسه مش شغال`;
    // "?s=qr" lets the server log tell scans apart from shared links.
    qr.modules = QRCode.create(page + "?s=qr", { errorCorrectionLevel: "H" }).modules;
    paint($("qr-canvas"), qr.modules, qr.logo);
}
$("qr-address").addEventListener("change", drawQr);

// The square in the middle that holds the design's qr-logo.png, in modules.
function plate(size) {
    let width = Math.round(size * 0.22);
    if ((size - width) % 2) width += 1;
    return { at: BORDER + (size - width) / 2, width };
}

function paint(canvas, modules, logo) {
    const side = modules.size + 2 * BORDER, scale = Math.ceil(1400 / side);
    canvas.width = canvas.height = side * scale;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#111";
    for (let y = 0; y < modules.size; y++)
        for (let x = 0; x < modules.size; x++)
            if (modules.get(y, x)) ctx.fillRect((x + BORDER) * scale, (y + BORDER) * scale, scale, scale);
    if (!logo) return;
    const { at, width } = plate(modules.size);
    ctx.fillStyle = "#fff";
    ctx.fillRect(at * scale, at * scale, width * scale, width * scale);
    ctx.drawImage(logo, (at + 0.5) * scale, (at + 0.5) * scale, (width - 1) * scale, (width - 1) * scale);
}

function svg(modules, logo) {
    const side = modules.size + 2 * BORDER;
    let path = "";
    for (let y = 0; y < modules.size; y++)
        for (let x = 0; x < modules.size; x++)
            if (modules.get(y, x)) path += `M${x + BORDER} ${y + BORDER}h1v1h-1z`;
    let mark = "";
    if (logo) {
        const { at, width } = plate(modules.size);
        const copy = el("canvas");
        copy.width = copy.height = 512;
        copy.getContext("2d").drawImage(logo, 0, 0, 512, 512);
        mark = `<rect x="${at}" y="${at}" width="${width}" height="${width}" fill="#fff"/>`
            + `<image x="${at + 0.5}" y="${at + 0.5}" width="${width - 1}" height="${width - 1}" href="${copy.toDataURL("image/png")}"/>`;
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${side} ${side}" width="${side * 40}" height="${side * 40}">`
        + `<rect width="${side}" height="${side}" fill="#fff"/><path fill="#111" shape-rendering="crispEdges" d="${path}"/>${mark}</svg>\n`;
}

function save(blob, name) {
    const link = el("a");
    link.href = URL.createObjectURL(blob);
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

$("qr-png").addEventListener("click", () => $("qr-canvas").toBlob(blob => save(blob, `qr-${qr.slug}.png`), "image/png"));
$("qr-svg").addEventListener("click", () => save(new Blob([svg(qr.modules, qr.logo)], { type: "image/svg+xml" }), `qr-${qr.slug}.svg`));
$("qr-copy").addEventListener("click", async () => {
    try {
        await navigator.clipboard.writeText($("qr-link").href);
        $("qr-copy").textContent = "اتنسخ";
    } catch { prompt("انسخ اللينك", $("qr-link").href); }
});

(async () => {
    try {
        me = await api("me");
        if (me.user) await showStudio();
        else showLogin();
    } catch (error) {
        showLogin();
        $("login-error").textContent = error.message;
    }
})();
