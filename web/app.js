"use strict";

const PAGE_SIZE = 12;
const S = { page: 1, me: null, picking: null, settings: null, products: [], p: null, step: 1, jobs: {}, poll: null, saveTimer: null, dirty: false, saving: null, sec: null, shot: null };
// 홍보 사진 설정. off는 쓰지 않기로 한 배경 사진
const newShot = () => ({ count: 4, people: "none", place: "", engine: S.p?.lora?.status === "ready" ? "flux_lora" : "nano_banana", off: new Set() });
const won = (n) => `약 ${Math.round(n).toLocaleString()}원`;
const fileUrl = (rel) => `/files/products/${S.p.id}/${rel}`;

const ICONS = {
  check: '<path d="M5 12l5 5 9-10"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  warn: '<path d="M12 4l9 16H3zM12 10v4M12 17v.01"/>',
};
const icon = (n) => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n]}</svg>`;

// ---------------- 상품 목록 ----------------

async function loadProducts() { S.products = await api("GET", "/api/products"); }

// 첫 화면: 상품 사진 목록. S.picking이 있으면 여러 개를 골라 삭제하는 중
function renderHome() {
  const k = S.settings.keys, n = S.products.length, picking = S.picking;
  const pages = pageCount(n, PAGE_SIZE);
  S.page = Math.min(S.page, pages);
  const shown = S.products.slice((S.page - 1) * PAGE_SIZE, S.page * PAGE_SIZE);
  $("#main").innerHTML = `<div class="wrap"><div class="home">
    <div class="home-head"><h1>${n ? `상품 <span class="muted">${n}</span>` : "상세페이지 만들기"}</h1>
      ${n && !picking ? `<button type="button" class="btn" id="pick-start">선택</button>` : ""}</div>
    ${!k.anthropic || !k.fal ? `<div class="notice">${S.me.role === "admin" ? `먼저 <a href="/admin">관리자 페이지</a>에서 API 키를 넣어 주세요.` : "AI 연결을 준비하고 있습니다. 사진과 설명은 미리 올릴 수 있습니다."}</div>` : ""}
    ${picking ? "" : `<form class="new-product" id="new-product">
      <input type="text" name="name" placeholder="새 상품 이름" aria-label="새 상품 이름" autocomplete="off" maxlength="100" required>
      <button type="submit" class="btn primary">추가</button>
    </form>`}
    ${n ? `<ul class="plist ${picking ? "picking" : ""}">${shown.map((p) => `<li><button type="button" data-id="${p.id}" ${picking ? `aria-pressed="${picking.has(p.id)}"` : ""}>
      ${p.cover ? `<img src="/files/products/${p.id}/${esc(p.cover)}" alt="" loading="lazy">` : `<span class="none">사진 없음</span>`}
      ${picking ? `<span class="mark">${icon("check")}</span>` : ""}
      <span class="name">${esc(p.name)}</span></button></li>`).join("")}</ul>${pagerHTML(S.page, pages, "상품 목록 페이지")}`
    : `<ol class="order"><li>상품 사진, 도안, 리뷰 사진과 설명 올리기</li><li>AI가 정리한 상품 정보 확인·수정</li>
      <li>상세페이지 문구와 연출 사진 다듬기</li><li>쇼핑몰에 올릴 이미지로 저장</li></ol>`}
  </div>
  ${picking ? `<div class="actionbar">
      <button type="button" class="btn" id="pick-all"></button><span class="muted" id="pick-count" aria-live="polite"></span>
      <span class="spacer"></span>
      <button type="button" class="btn" id="pick-end">취소</button>
      <button type="button" class="btn primary bad" id="pick-delete">삭제</button></div>` : ""}</div>`;
  bindPager((to) => { S.page = to; renderHome(); scroller().scrollTop = 0; });
  if (picking) { bindPicking(shown.map((p) => p.id), pages); return; }
  $("#new-product").onsubmit = (e) => {
    e.preventDefault();
    guard(async () => {
      const p = await api("POST", "/api/products", { name: $("#new-product input").value.trim() });
      S.page = 1; // 새 상품은 맨 앞에 온다
      await openProduct(p.id, 1);
    });
  };
  if (n) $("#pick-start").onclick = () => { S.picking = new Set(); renderHome(); $("#pick-all").focus(); };
  $$(".plist button").forEach((b) => (b.onclick = () => guard(() => openProduct(b.dataset.id))));
}

// 고른 상품은 페이지를 옮겨도 유지된다. ids는 지금 페이지에 보이는 상품
function bindPicking(ids, pages) {
  const picked = S.picking, full = () => ids.every((id) => picked.has(id));
  const paint = () => {
    $$(".plist button").forEach((b) => b.setAttribute("aria-pressed", String(picked.has(b.dataset.id))));
    $("#pick-count").textContent = `${picked.size}개 선택`;
    $("#pick-all").textContent = (pages > 1 ? "이 페이지 " : "") + (full() ? "모두 해제" : "모두 선택");
    $("#pick-delete").disabled = !picked.size;
  };
  const end = () => { S.picking = null; renderHome(); $("#pick-start")?.focus(); };
  $$(".plist button").forEach((b) => (b.onclick = () => {
    if (!picked.delete(b.dataset.id)) picked.add(b.dataset.id);
    paint();
  }));
  $("#pick-all").onclick = () => {
    const off = full();
    ids.forEach((id) => (off ? picked.delete(id) : picked.add(id)));
    paint();
  };
  $("#pick-end").onclick = end;
  $("#pick-delete").onclick = () => guard(async () => {
    if (!confirm(`상품 ${picked.size}개와 사진을 모두 삭제할까요? 되돌릴 수 없습니다.`)) return;
    const r = await api("POST", "/api/products/delete", { ids: [...picked] });
    await loadProducts();
    end();
    toast(r.busy ? `${r.deleted}개를 삭제했습니다. ${r.busy}개는 작업 중이라 남겼습니다.` : `${r.deleted}개를 삭제했습니다.`);
  });
  paint();
}

async function goHome() {
  if (!(await flushSave())) return;
  clearInterval(S.poll);
  await loadProducts();
  S.p = null;
  renderMain();
  scroller().scrollTop = 0;
}

async function openProduct(id, step) {
  if (!(await flushSave())) return;
  S.p = await api("GET", `/api/products/${id}`);
  S.picking = null;
  S.step = step || (S.p.page ? 4 : (S.p.shots || []).length ? 3 : S.p.card ? 2 : 1);
  S.shot = newShot();
  S.jobs = {};
  S.sec = null;
  renderMain();
  scroller().scrollTop = 0;
  startPolling();
}

async function reloadProduct() {
  if (!S.p) return;
  const pid = S.p.id;
  const d = await api("GET", `/api/products/${pid}`);
  if (S.p && S.p.id === pid) S.p = d;
}

// 입력 중인 내용을 먼저 저장한 뒤 서버 값을 다시 읽는다. 읽는 사이에 더 입력했으면 한 번 더.
async function syncProduct() {
  do {
    if (!(await flushSave())) return false;
    await reloadProduct();
  } while (S.dirty);
  return true;
}

const scroller = () => (getComputedStyle($("#main")).overflowY === "auto" ? $("#main") : document.scrollingElement);

// 다시 그려도 보던 위치와 입력 중이던 칸을 유지
function rerender() {
  const sc = scroller(), y = sc.scrollTop, step = $("#stepbody")?.dataset.step;
  const fields = () => $$("#main input, #main textarea, #main select");
  const before = fields(), at = before.indexOf(document.activeElement);
  const sel = at >= 0 && before[at].tagName === "TEXTAREA" ? [before[at].selectionStart, before[at].selectionEnd] : null;
  renderMain();
  if (step !== String(S.step)) { sc.scrollTop = 0; return; }
  sc.scrollTop = y;
  const after = fields();
  if (at >= 0 && after.length === before.length) {
    after[at].focus({ preventScroll: true });
    if (sel) after[at].setSelectionRange(...sel);
  }
}

// ---------------- 메인 ----------------

function renderMain() {
  const m = $("#main");
  $("#btn-products").hidden = !S.p;
  if (!S.p) { $("#steps").innerHTML = ""; renderHome(); return; }
  const p = S.p;
  const steps = [
    [1, "자료 올리기", true, ""],
    [2, "상품 정보 확인", !!p.card, "상품 분석을 마치면 열립니다"],
    [3, "홍보 사진", !!p.card, "상품 분석을 마치면 열립니다"],
    [4, "상세페이지 편집", !!p.page, "상세페이지 구성을 만들면 열립니다"],
    [5, "이미지로 저장", !!p.page, "상세페이지 구성을 만들면 열립니다"],
  ];
  $("#steps").innerHTML = `<nav class="steps-nav" aria-label="작업 단계">${steps.map(([n, l, ok, why]) => `<button type="button" data-step="${n}" ${S.step === n ? `class="on" aria-current="step"` : ""} ${ok ? "" : `disabled title="${why}"`}><span class="n">${n}</span>${l}</button>`).join("")}</nav>`;
  m.innerHTML = `<div class="wrap">
    <div class="phead">
      <input type="text" id="pname" value="${esc(p.name)}" aria-label="상품 이름" autocomplete="off">
      <button type="button" class="btn plain danger" id="pdel">상품 삭제</button>
    </div>
    <div class="jobbar" id="jobbar" aria-live="polite"></div>
    <div id="stepbody" data-step="${S.step}"></div></div>`;
  $("#pname").onchange = (e) => guard(async () => {
    await api("PATCH", `/api/products/${p.id}`, { name: e.target.value });
    p.name = e.target.value;
  });
  $("#pdel").onclick = () => guard(async () => {
    if (!confirm(`'${p.name}' 상품과 사진을 모두 삭제할까요? 되돌릴 수 없습니다.`)) return;
    await api("DELETE", `/api/products/${p.id}`);
    clearTimeout(S.saveTimer); S.dirty = false;
    await goHome();
  });
  $$(".steps-nav button").forEach((b) => (b.onclick = async () => {
    if (!(await flushSave())) return;
    S.step = +b.dataset.step; renderMain(); scroller().scrollTop = 0;
  }));
  renderJobs();
  ({ 1: renderStep1, 2: renderStep2, 3: renderShots, 4: renderEditor, 5: renderSave })[S.step]();
}

// ---------------- 작업 상태 ----------------

function startPolling() {
  clearInterval(S.poll);
  S.poll = setInterval(pollJobs, 2000);
  pollJobs();
}

async function pollJobs() {
  if (!S.p) return;
  const pid = S.p.id;
  let list;
  try { list = await api("GET", `/api/products/${pid}/jobs`); } catch { return; }
  if (!S.p || S.p.id !== pid) return;
  let changed = false;
  for (const j of list) {
    const prev = S.jobs[j.id];
    if (!prev && j.status === "running") changed = true; // 새로고침 뒤 진행 중인 작업 표시
    if (prev && prev.status === "running" && j.status !== "running") {
      changed = true;
      if (j.status === "done") toast(`완료: ${j.label}`);
      else toast(`실패: ${j.label}. ${j.message}`, true);
      onJobDone(j);
    }
    S.jobs[j.id] = j;
  }
  renderJobs();
  if (changed) {
    if (!(await syncProduct()) || !S.p || S.p.id !== pid) return;
    if (S.next) { S.step = S.next; S.next = null; }
    rerender();
  }
}

function onJobDone(j) {
  refreshMe();
  if (j.status !== "done") return;
  // 새 결과가 기준이므로, 그 화면에서 저장을 기다리던 옛 내용은 버린다
  const drop = () => { clearTimeout(S.saveTimer); S.dirty = false; };
  if (j.kind === "analyze") { if (S.step === 2) drop(); S.next = 2; }
  if (j.kind === "lora") S.shot.engine = "flux_lora";
  if (j.kind === "plan") { if (S.step === 4) drop(); S.next = 4; S.sec = null; }
}

function renderJobs() {
  const bar = $("#jobbar");
  if (!bar) return;
  const list = Object.values(S.jobs).sort((a, b) => b.created - a.created);
  const show = list.filter((j) => j.status === "running" || (j.status === "error" && Date.now() / 1000 - j.created < 600));
  bar.innerHTML = show.map((j) => `<div class="job ${j.status}">
      ${j.status === "running" ? `<div class="spin"></div>` : icon("warn")}
      <b>${esc(j.label)}</b><span>${esc(j.message)}</span></div>`).join("");
}

// 관리자에게는 드는 돈, 다른 사용자에게는 쓰는 횟수를 보여준다
function cost(kind, n, money) {
  const u = S.me.usage[kind];
  if (S.me.role === "admin") return money;
  if (u.limit === null) return `${n}${u.unit} 사용`;
  return `${n}${u.unit} 사용, 이번 달 ${Math.max(0, u.limit - u.used)}${u.unit} 남음`;
}

async function refreshMe() {
  try { S.me = await api("GET", "/api/me"); } catch {}
}

function running(kind) {
  return Object.values(S.jobs).some((j) => j.status === "running" && (kind ? j.kind === kind : true));
}

async function startJob(url, body) {
  const j = await api("POST", url, body);
  S.jobs[j.id] = j;
  renderJobs();
  refreshMe();
  return j;
}

// ---------------- 1단계: 자료 ----------------

const KIND_HINTS = {
  product: "여러 각도(정면·옆·디테일)일수록 좋아요. 홍보 사진 속 상품 모양의 기준이 됩니다.",
  drawing: "도안, 치수표, 스펙 문서 사진. 사이즈·스펙 정리와 상품 모양 확인에 쓰입니다.",
  review: "고객 리뷰 사진. '사용 동의'를 체크한 사진만 상세페이지와 홍보 사진에 쓰입니다.",
  room: "우리 집 침실·욕실·창가 사진. 이 공간에 상품을 넣은 홍보 사진을 만듭니다.",
  step: "설치·사용 과정을 순서대로 찍은 사진. 순서대로 올려 주세요.",
};

function thumbsHTML(k, label) {
  return S.p.files.filter((f) => f.kind === k).map((f, i) => `<div class="thumb">
      <img src="${fileUrl(f.path)}" alt="${label} ${i + 1}" loading="lazy">
      <button type="button" class="x" data-del="${f.id}" aria-label="${label} ${i + 1} 삭제">${icon("x")}</button>
      ${k === "review" ? `<label class="check"><input type="checkbox" data-consent="${f.id}" ${f.consent ? "checked" : ""}>사용 동의</label>` : ""}
    </div>`).join("");
}

const dropHTML = (k, label) => `<label class="drop" data-kind="${k}">
    <span><b>사진 추가</b>누르거나 끌어다 놓기</span>
    <input type="file" class="visually-hidden" accept="image/*" multiple aria-label="${label} 올리기"></label>`;

function renderStep1() {
  const p = S.p;
  const kinds = S.settings.file_kinds;
  const count = (k) => { const n = p.files.filter((f) => f.kind === k).length; return n ? `<span class="muted">${n}장</span>` : ""; };
  $("#stepbody").innerHTML = `
    <div class="work">
      <div class="lead-in">
        <section>
          <h2>${kinds.product} ${count("product")}</h2>
          <p class="hint">${KIND_HINTS.product}</p>
          <div class="sheet big">${thumbsHTML("product", kinds.product)}${dropHTML("product", kinds.product)}</div>
        </section>
        <section data-save>
          <h2 id="desc-h">상품 설명</h2>
          <p class="hint" id="desc-hint">특징, 사이즈, 재질 등 아는 대로 적어 주세요.</p>
          <textarea id="desc" rows="8" aria-labelledby="desc-h" aria-describedby="desc-hint" placeholder="예) 원터치로 펼쳐지는 침대용 모기장. 퀸/킹 사이즈. 바닥 원단 포함, 지퍼 양쪽...">${esc(p.description)}</textarea>
        </section>
      </div>
      <section class="extra">
        <h2>있으면 더 좋은 자료</h2>
        <div class="kind" data-save>
          <div><h3 id="rev-h">리뷰 글</h3><p class="hint">쇼핑몰 리뷰를 복사해서 붙여넣으세요. 여러 개도 됩니다.</p></div>
          <textarea id="reviews" rows="3" aria-labelledby="rev-h">${esc(p.review_text)}</textarea>
        </div>
        ${Object.entries(kinds).filter(([k]) => k !== "product").map(([k, label]) => `<div class="kind">
          <div><h3>${label} ${count(k)}</h3><p class="hint">${KIND_HINTS[k]}</p></div>
          <div class="sheet">${thumbsHTML(k, label)}${dropHTML(k, label)}</div>
        </div>`).join("")}
      </section>
    </div>
    <div class="actionbar">
      <span id="save-state"></span><span class="spacer"></span>
      <span class="muted">Claude가 사진과 글을 읽고 정리합니다. ${cost("analyze", 1, "약 100~300원")}</span>
      <button type="button" class="btn primary" id="go-analyze" ${running("analyze") ? "disabled" : ""}>${running("analyze") ? "분석하는 중" : "AI로 상품 분석하기"}</button>
    </div>`;

  bindDrops();
  $$("[data-del]").forEach((b) => (b.onclick = () => guard(async () => {
    if (!confirm("이 사진을 삭제할까요? 되돌릴 수 없습니다.")) return;
    await api("DELETE", `/api/products/${p.id}/files/${b.dataset.del}`);
    if (await syncProduct()) rerender();
  })));
  $$("[data-consent]").forEach((c) => (c.onchange = () => guard(async () => {
    S.p = await api("PATCH", `/api/products/${p.id}/files/${c.dataset.consent}`, { consent: c.checked });
  })));
  $("#go-analyze").onclick = () => guard(async () => {
    if (!(await flushSave())) return;
    if (S.p.card && !confirm("다시 분석하면 2단계에서 고친 상품 정보가 새 분석 결과로 바뀝니다. 계속할까요?")) return;
    await startJob(`/api/products/${p.id}/analyze`);
    rerender();
  });
}

function bindDrops() {
  $$(".drop").forEach((d) => {
    const input = $("input", d);
    input.onchange = () => upload(d.dataset.kind, input.files);
    d.ondragover = (e) => { e.preventDefault(); d.classList.add("over"); };
    d.ondragleave = () => d.classList.remove("over");
    d.ondrop = (e) => { e.preventDefault(); d.classList.remove("over"); upload(d.dataset.kind, e.dataTransfer.files); };
  });
}

async function upload(kind, fileList) {
  if (!fileList || !fileList.length) return;
  await guard(async () => {
    const pid = S.p.id, list = [...fileList];
    try {
      // 한 장씩 보낸다. 한 번에 보내면 Cloudflare의 요청 크기 제한(100MB)에 걸릴 수 있다
      for (const [i, f] of list.entries()) {
        toast(list.length > 1 ? `사진 올리는 중… ${i + 1}/${list.length}` : "사진 올리는 중…");
        const fd = new FormData();
        fd.append("kind", kind);
        fd.append("files", f);
        await api("POST", `/api/products/${pid}/files`, fd, true);
      }
    } finally {
      // 여러 장 중 일부만 올라간 경우에도 화면을 맞춘다
      if (S.p && S.p.id === pid && (await syncProduct())) rerender();
    }
    toast("사진을 올렸습니다.");
  });
}

// ---------------- 2단계: 상품 카드 ----------------

const CARD_GROUPS = [
  ["기본 정보", [
    ["name", "상품명", "text"], ["category", "카테고리", "text"], ["one_line", "한 줄 소개", "text", null, true],
  ]],
  ["크기와 구성", [
    ["size_options", "사이즈 옵션", "pairs", ["name", "size", "note"]],
    ["specs", "스펙", "pairs", ["label", "value"]],
    ["materials", "소재", "lines"], ["package_contents", "구성품", "lines"],
  ]],
  ["장점과 고객", [
    ["key_benefits", "핵심 장점", "pairs", ["title", "detail"]],
    ["problems_solved", "해결하는 불편", "lines"], ["target_customers", "추천 고객", "lines"],
    ["use_scenes", "사용 장면", "lines"],
  ]],
  ["사용 방법과 주의", [
    ["install_steps", "설치·사용 순서", "pairs", ["title", "detail"]],
    ["how_it_works", "작동 원리 (단계)", "pairs", ["title", "detail"]],
    ["cautions", "주의사항", "lines", null, true],
  ]],
  ["리뷰", [["review_highlights", "리뷰 인용", "pairs", ["quote", "point"]]]],
];
const COL_LABEL = { title: "제목", detail: "설명", label: "항목", value: "값", name: "옵션명", size: "사이즈", note: "참고", quote: "리뷰 문장", point: "보여주는 장점" };
const COL_WIDTH = { detail: "2fr", value: "2fr", quote: "2fr" };

// 여러 칸짜리 목록. 한 줄이 객체 하나.
function rowHTML(cols, labels, o = {}) {
  const w = cols.map((c) => `minmax(0, ${COL_WIDTH[c] || "1fr"})`).join(" ");
  return `<div class="rowitem" style="--cols:${w}">${cols.map((c, i) => `<textarea rows="1" data-c="${c}" aria-label="${labels[i]}" placeholder="${labels[i]}">${esc(o[c])}</textarea>`).join("")}
    <button type="button" class="btn plain icon-only" data-del-row aria-label="이 줄 삭제">${icon("x")}</button></div>`;
}
function rowsHTML(attr, name, cols, labels, arr) {
  return `<div class="rows" ${attr} role="group" aria-label="${name}" data-cols="${cols.join(",")}" data-labels="${labels.join(",")}">
    <div class="rows-list">${(arr && arr.length ? arr : [{}]).map((o) => rowHTML(cols, labels, o)).join("")}</div>
    <button type="button" class="btn" data-add-row>줄 추가</button></div>`;
}
const readRows = (el) => $$(".rowitem", el)
  .map((r) => Object.fromEntries($$("[data-c]", r).map((t) => [t.dataset.c, t.value.trim()])))
  .filter((o) => Object.values(o).some(Boolean));
const readLines = (el) => el.value.split("\n").map((x) => x.trim()).filter(Boolean);

document.addEventListener("click", (e) => {
  const add = e.target.closest("[data-add-row]");
  const del = e.target.closest("[data-del-row]");
  if (add) {
    const box = add.closest(".rows");
    $(".rows-list", box).insertAdjacentHTML("beforeend", rowHTML(box.dataset.cols.split(","), box.dataset.labels.split(",")));
    $(".rowitem:last-child textarea", box).focus();
  } else if (del) {
    const box = del.closest(".rows");
    del.closest(".rowitem").remove();
    $("[data-add-row]", box).focus();
    markDirty();
  }
});
document.addEventListener("input", (e) => { if (e.target.closest("[data-save]")) markDirty(); });

function collectCard() {
  const card = { ...S.p.card };
  $$("[data-k]").forEach((el) => {
    const k = el.dataset.k;
    card[k] = el.classList.contains("rows") ? readRows(el) : el.tagName === "INPUT" ? el.value.trim() : readLines(el);
  });
  return card;
}

function renderStep2() {
  const c = S.p.card || {};
  const busy = running("analyze");
  const field = ([key, label, kind, cols, wide]) => {
    if (kind === "text") return `<div class="field ${wide ? "wide" : ""}"><label>${label}<input type="text" data-k="${key}" value="${esc(c[key])}" autocomplete="off"></label></div>`;
    if (kind === "pairs") return `<div class="field pairs"><div class="label">${label}</div>${rowsHTML(`data-k="${key}"`, label, cols, cols.map((x) => COL_LABEL[x]), c[key])}</div>`;
    return `<div class="field ${wide ? "wide" : ""}"><label>${label}<textarea data-k="${key}" rows="3">${esc((c[key] || []).join("\n"))}</textarea></label><p class="hint">한 줄에 하나씩</p></div>`;
  };
  const q = c.needs_confirmation || [];
  $("#stepbody").innerHTML = `
    <div class="work">
      ${busy ? `<div class="notice">상품을 다시 분석하는 중이라 지금은 고칠 수 없습니다.</div>` : ""}
      <fieldset data-save ${busy ? "disabled" : ""}>
        <aside class="asks ${q.length ? "notice" : ""}">
          <h2>AI가 확인을 요청한 내용</h2>
          ${q.length ? `<ul>${q.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><p>해당하는 칸을 직접 고치거나, 1단계 설명에 보충한 뒤 다시 분석하세요.</p>` : `<p class="muted">확인할 내용이 없습니다.</p>`}
          <details><summary>질문 목록 고치기</summary>
            <textarea data-k="needs_confirmation" rows="3" aria-label="확인 필요 (AI의 질문), 한 줄에 하나씩">${esc(q.join("\n"))}</textarea></details>
        </aside>
        <div>${CARD_GROUPS.map(([t, fs]) => `<section class="group"><h2>${t}</h2><div class="fields">${fs.map(field).join("")}</div></section>`).join("")}</div>
      </fieldset>
    </div>
    <div class="actionbar">
      <button type="button" class="btn" id="card-save" ${busy ? "disabled" : ""}>저장</button>
      <span id="save-state">자동 저장됨</span><span class="spacer"></span>
      <button type="button" class="btn primary" id="go-shots" ${busy ? "disabled" : ""}>홍보 사진 만들러 가기</button>
    </div>`;
  $("#card-save").onclick = () => saveNow(false);
  $("#go-shots").onclick = () => guard(async () => {
    if (!(await saveNow(false))) return;
    S.step = 3; renderMain(); scroller().scrollTop = 0;
  });
}

// ---------------- 3단계: 홍보 사진 ----------------

const PEOPLE = { none: "사람 없음", hand: "손만", person: "사람 포함" };
const SHOT_ENGINES = { nano_banana: "Nano Banana", nano_banana_2: "Nano Banana 2", flux_lora: "학습한 상품 모델" };
const MATCH = { same: "다른 점을 찾지 못함", minor: "확인 필요", different: "원본과 다름", unknown: "비교하지 못함" };

function shotHTML(s) {
  const c = s.check;
  return `<li>
    <button type="button" class="face" data-keep="${s.id}" aria-pressed="${s.keep}"><img src="${fileUrl(s.path)}" alt="" loading="lazy"><span class="mark">${icon("check")}</span><span class="name">${esc(s.label)}</span></button>
    <p class="verdict ${c?.match === "different" ? "bad" : ""}">${c ? MATCH[c.match] : "비교 전"}${c?.issues.length ? `<span>${c.issues.map(esc).join("<br>")}</span>` : ""}</p>
    <div class="row"><a href="${fileUrl(s.path)}" target="_blank" rel="noopener">크게 보기</a><button type="button" class="btn plain danger" data-shot-del="${s.id}" aria-label="${esc(s.label)} 삭제">삭제</button></div>
  </li>`;
}

function renderShots() {
  const o = S.shot, p = S.p;
  const of = (k) => p.files.filter((f) => f.kind === k);
  const rooms = of("room"), shots = [...(p.shots || [])].reverse();
  const kept = shots.filter((s) => s.keep).length;
  const refs = of("product").length || of("drawing").length || p.files.some((f) => f.kind === "review" && f.consent);
  const busy = running("shots"), planning = running("plan");
  const lora = p.lora?.status, training = running("lora") || lora === "training", minPhotos = S.settings.lora_min_photos;
  const nPhotos = of("product").length;
  if (o.engine === "flux_lora" && lora !== "ready") o.engine = "nano_banana";
  const roomHint = () => !rooms.length ? "배경 사진이 없으면 AI가 상품에 어울리는 곳을 정합니다."
    : o.engine === "flux_lora" ? "학습한 모델은 배경 사진을 그대로 쓰지 못하고 비슷한 곳을 새로 그립니다. 실제 배경에 넣으려면 Nano Banana를 고르세요."
      : "고른 배경에 상품을 넣습니다. 여러 장이면 번갈아 씁니다.";
  const price = () => cost("image", o.count, `사진값 ${won(o.count * S.settings.price_krw[o.engine])}, 장면 구성과 비교 비용은 별도`);
  const radios = (name, list, label) => `<fieldset class="choice"><legend>${label}</legend>${list.map(([v, t]) => `<label class="check"><input type="radio" name="${name}" value="${v}" ${String(o[name]) === String(v) ? "checked" : ""}>${t}</label>`).join("")}</fieldset>`;
  $("#stepbody").innerHTML = `
    <div class="work">
      <form id="shot-form" class="shot-form">
        <section>
          <h2>배경</h2>
          <p class="hint" id="room-hint">${roomHint()}</p>
          <div class="sheet">${rooms.map((r, i) => `<button type="button" class="face" data-room="${r.id}" aria-pressed="${!o.off.has(r.id)}" aria-label="배경 사진 ${i + 1}"><img src="${fileUrl(r.path)}" alt="" loading="lazy"><span class="mark">${icon("check")}</span></button>`).join("")}${dropHTML("room", "배경 사진")}</div>
          <div class="train">
            <h2>상품 학습 <span class="muted">${training ? "학습 중" : lora === "ready" ? "학습 완료" : "선택"}</span></h2>
            <p class="hint">${lora === "ready" ? "학습한 모델로 홍보 사진을 만들 수 있습니다. 상품 사진을 더 올렸다면 다시 학습하세요."
              : `이 상품만 익힌 모델을 만듭니다. 학습 없이도 사진을 만들 수 있으니, 상품 모양이 자꾸 달라질 때 해 보세요. 상품 사진은 15~30장이 좋습니다.`}</p>
            <div class="row"><button type="button" class="btn" id="lora" ${training || nPhotos < minPhotos ? "disabled" : ""}>${training ? "학습하는 중" : lora === "ready" ? "다시 학습" : "학습 시작"}</button>
              <span class="muted">${nPhotos < minPhotos ? `상품 사진 ${minPhotos}장부터 할 수 있습니다. 지금 ${nPhotos}장` : `20~60분, ${cost("lora", 1, won(S.settings.price_krw.lora_train))}`}</span></div>
          </div>
        </section>
        <section class="stack">
          <h2>사진 설정</h2>
          ${radios("people", Object.entries(PEOPLE), "사람")}
          ${radios("count", [4, 8, 12].filter((n) => n <= S.settings.shots_per_run).map((n) => [n, `${n}장`]), "장수")}
          <label>상품을 놓을 곳<input type="text" name="place" maxlength="200" autocomplete="off" placeholder="예) 침대 위, 창가. 비워 두면 AI가 정합니다" value="${esc(o.place)}"></label>
          <label>AI 모델<select name="engine">${Object.entries(SHOT_ENGINES).filter(([k]) => k !== "flux_lora" || lora === "ready").map(([k, v]) => `<option value="${k}" ${o.engine === k ? "selected" : ""}>${v}, 한 장 ${won(S.settings.price_krw[k])}</option>`).join("")}</select></label>
          <div class="row"><button type="submit" class="btn ${kept ? "" : "primary"}" ${busy || !refs ? "disabled" : ""}>${busy ? "만드는 중" : "홍보 사진 만들기"}</button><span class="muted" id="shot-cost">${price()}</span></div>
          ${refs ? "" : `<p class="formerror">1단계에서 상품 사진을 먼저 올려 주세요.</p>`}
        </section>
      </form>
      <section class="shots">
        <h2>만든 사진 ${shots.length ? `<span class="muted">${shots.length}장 중 ${kept}장 고름</span>` : ""}</h2>
        ${shots.length ? `<p class="hint">상세페이지에 쓸 사진을 누르세요. AI 비교는 틀릴 수 있으니 원본과 직접 견주어 보세요.</p>
          ${of("product").length ? `<div class="originals"><span>원본</span>${of("product").slice(0, 6).map((f) => `<a href="${fileUrl(f.path)}" target="_blank" rel="noopener"><img src="${fileUrl(f.path)}" alt="원본 상품 사진" loading="lazy"></a>`).join("")}</div>` : ""}
          <ul class="shotlist">${shots.map(shotHTML).join("")}</ul>` : `<p class="muted">아직 만든 사진이 없습니다.</p>`}
      </section>
    </div>
    <div class="actionbar">
      <span class="spacer"></span>
      <span class="muted">Claude가 ${kept ? "고른 사진을 보고 " : ""}구성과 문구를 씁니다. ${cost("plan", 1, "약 200~500원")}</span>
      <button type="button" class="btn ${kept ? "primary" : ""}" id="go-plan" ${planning || busy ? "disabled" : ""}>${planning ? "구성하는 중" : kept ? `사진 ${kept}장으로 상세페이지 만들기` : "사진 없이 상세페이지 만들기"}</button>
    </div>`;

  bindDrops();
  const form = $("#shot-form");
  form.oninput = (e) => {
    const { name, value } = e.target;
    if (!(name in o)) return;
    o[name] = name === "count" ? +value : value;
    $("#shot-cost").textContent = price();
    $("#room-hint").textContent = roomHint();
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    guard(async () => {
      await startJob(`/api/products/${p.id}/shots`, {
        count: o.count, people: o.people, place: o.place, engine: o.engine,
        rooms: rooms.map((r) => r.id).filter((id) => !o.off.has(id)),
      });
      rerender();
    });
  };
  $("#lora").onclick = () => guard(async () => {
    if (!confirm(`상품 사진 ${nPhotos}장으로 학습합니다. 20~60분 걸립니다. ${cost("lora", 1, won(S.settings.price_krw.lora_train))}. 진행할까요?`)) return;
    await startJob(`/api/products/${p.id}/lora`);
    rerender();
  });
  $$("[data-room]").forEach((b) => (b.onclick = () => {
    const id = b.dataset.room;
    if (!o.off.delete(id)) o.off.add(id);
    b.setAttribute("aria-pressed", String(!o.off.has(id)));
  }));
  const refocus = (id) => $(`[data-keep="${id}"]`)?.focus({ preventScroll: true });
  $$("[data-keep]").forEach((b) => (b.onclick = () => guard(async () => {
    const id = b.dataset.keep;
    S.p = await api("PATCH", `/api/products/${p.id}/shots/${id}`, { keep: b.getAttribute("aria-pressed") !== "true" });
    rerender();
    refocus(id);
  })));
  $$("[data-shot-del]").forEach((b) => (b.onclick = () => guard(async () => {
    if (!confirm("이 사진을 삭제할까요? 상세페이지에 쓴 사진이면 거기서도 빠집니다.")) return;
    S.p = await api("DELETE", `/api/products/${p.id}/shots/${b.dataset.shotDel}`);
    rerender();
  })));
  $("#go-plan").onclick = () => guard(async () => {
    if (S.p.page && !confirm("상세페이지를 새로 만들면 지금 문구와 섹션 순서가 새 내용으로 바뀝니다. 계속할까요?")) return;
    await startJob(`/api/products/${p.id}/plan`);
    rerender();
  });
}

// ---------------- 4단계: 편집 ----------------

const IMAGE_TYPES = ["hero", "problem", "benefits", "scene", "how_it_works"];
const NO_ITEMS = ["specs", "sizes", "reviews"];
const ITEM_COLS = {
  problem: ["불편", "짧은 설명"], benefits: ["장점", "설명"], how_it_works: ["단계", "설명"], install_steps: ["단계", "설명"],
  faq: ["질문", "답변"], notice: ["추가 주의사항", "설명"],
};
const ENGINES = { nano_banana: "Nano Banana (추천)", flux_kontext: "FLUX Kontext", flux_lora: "학습한 상품 모델" };

function galleryHTML(s) {
  const img = s.image || {};
  const cands = img.candidates || [];
  const uploads = S.p.files.filter((f) => ["product", "room", "step"].includes(f.kind) || (f.kind === "review" && f.consent));
  const list = [
    ...(S.p.shots || []).filter((x) => x.keep || x.path === img.selected).map((x) => [x.path, x.label]),
    ...cands.map((c, i) => [c, `AI 사진 ${i + 1}`]).reverse(),
    ...uploads.map((f) => [f.path, S.settings.file_kinds[f.kind]]),
  ];
  return list.map(([path, lb]) => `<button type="button" data-pick="${s.id}" data-path="${esc(path)}" ${img.selected === path ? `class="sel" aria-pressed="true"` : `aria-pressed="false"`}><img src="${fileUrl(path)}" alt="" loading="lazy"><span class="lb">${esc(lb)}</span></button>`).join("");
}

function sectionHTML(s, i, n) {
  const labels = S.settings.type_labels;
  const img = s.image || {};
  const price = S.settings.price_krw;
  const cand = S.settings.candidates;
  const loraReady = S.p.lora && S.p.lora.status === "ready";
  const rooms = S.p.files.filter((f) => f.kind === "room");
  const genBusy = running(`gen:${s.id}`) || running("generate_all");
  const cols = ITEM_COLS[s.type];
  const items = cols ? `<div class="field"><div class="label">항목</div>${rowsHTML(`data-f="items"`, "항목", ["title", "detail"], cols, s.items)}
      ${s.type === "notice" ? `<p class="hint">상품 정보의 주의사항은 자동으로 들어갑니다.</p>` : ""}</div>`
    : NO_ITEMS.includes(s.type) ? `<p class="hint">표와 목록은 2단계 상품 정보에서 자동으로 가져옵니다.</p>` : "";
  const gallery = galleryHTML(s);
  const imagePanel = !IMAGE_TYPES.includes(s.type) ? "" : `
    <div class="imgpanel ${img.selected ? "has-pick" : ""}">
      <label class="check"><input type="checkbox" data-i="needed" ${img.needed ? "checked" : ""}>이 섹션에 사진 넣기</label>
      <div class="imgbody stack">
        ${gallery ? `<div class="gallery">${gallery}</div>` : ""}
        <p class="hint">AI 사진은 상품 모양·망·색이 실물과 같은지 꼭 확인하고 고르세요. 실물과 다르면 반품 사유가 됩니다.</p>
        <button type="button" class="btn" data-unsel="${s.id}" ${img.selected ? "" : "hidden"}>사진 빼기</button>
        <label>장면 설명 <span class="hint">영어 권장, 한국어도 가능</span><textarea data-i="prompt" rows="3">${esc(img.prompt)}</textarea></label>
        ${rooms.length ? `<div><label class="check"><input type="checkbox" data-i="use_room_photo" ${img.use_room_photo ? "checked" : ""}>올린 배경 사진에 상품 넣기</label>
          ${rooms.length > 1 ? `<select data-i="room_file_id" aria-label="사용할 배경 사진">${rooms.map((r, k) => `<option value="${r.id}" ${img.room_file_id === r.id ? "selected" : ""}>배경 사진 ${k + 1}</option>`).join("")}</select>` : ""}</div>` : ""}
        <details><summary>AI 엔진과 비율</summary><div class="stack">
          <label>AI 엔진<select data-i="engine">${Object.entries(ENGINES).filter(([k]) => k !== "flux_lora" || loraReady || img.engine === "flux_lora").map(([k, v]) => `<option value="${k}" ${img.engine === k ? "selected" : ""}>${v}</option>`).join("")}</select></label>
          <label>비율<select data-i="aspect_ratio">${["4:3", "1:1", "3:4", "16:9"].map((a) => `<option ${img.aspect_ratio === a ? "selected" : ""}>${a}</option>`).join("")}</select></label>
        </div></details>
        <div class="row">
          <button type="button" class="btn" data-gen="${s.id}" ${genBusy ? "disabled" : ""}>${genBusy ? "만드는 중…" : "AI 사진 만들기"}</button>
          <span class="muted" data-cost>${cost("image", cand, `${cand}장, ${won(cand * (price[img.engine] || price.nano_banana))}`)}</span>
        </div>
      </div>
    </div>`;
  return `<section class="sec" data-sid="${s.id}" data-panel="${s.id}" ${S.sec === s.id ? "" : "hidden"}>
    <div class="shead">
      <h2>${i + 1}. ${esc(labels[s.type] || s.type)}</h2>
      <button type="button" class="btn plain" data-move="-1" ${i === 0 ? "disabled" : ""}>위로</button>
      <button type="button" class="btn plain" data-move="1" ${i === n - 1 ? "disabled" : ""}>아래로</button>
      <button type="button" class="btn plain danger" data-remove>섹션 삭제</button>
    </div>
    <div class="stack">
      <label>제목<textarea data-f="title" rows="2">${esc(s.title)}</textarea></label>
      <label>부제목<textarea data-f="subtitle" rows="2">${esc(s.subtitle)}</textarea></label>
      <label>본문<textarea data-f="body" rows="2">${esc(s.body)}</textarea></label>
      ${items}
    </div>
    ${imagePanel}
  </section>`;
}

function renderEditor() {
  const page = S.p.page;
  const secs = page.sections;
  const price = S.settings.price_krw;
  const cand = S.settings.candidates;
  const todo = secs.filter((s) => s.image && s.image.needed && !s.image.selected && !(s.image.candidates || []).length);
  const labels = S.settings.type_labels;
  const busy = running("plan");
  if (S.sec !== "page" && !secs.some((s) => s.id === S.sec)) S.sec = secs.length ? secs[0].id : "page";
  $("#stepbody").innerHTML = `
    <div class="work">
      ${busy ? `<div class="notice">상세페이지를 새로 구성하는 중이라 지금은 고칠 수 없습니다.</div>` : ""}
      <fieldset class="editor" ${busy ? "disabled" : ""}>
        <nav class="outline" aria-label="상세페이지 섹션">
          <ol>${secs.map((s, i) => `<li><button type="button" class="pick" data-open="${s.id}"><span class="n">${i + 1}</span>${esc(labels[s.type] || s.type)}</button></li>`).join("")}</ol>
          <button type="button" class="pick" data-open="page">썸네일 배지</button>
          <div class="add-sec">
            <select id="add-type" aria-label="추가할 섹션 종류">${Object.entries(labels).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>
            <button type="button" class="btn" id="add-sec">섹션 추가</button>
          </div>
        </nav>
        <div class="panel" data-save>
          <div id="sections">${secs.map((s, i) => sectionHTML(s, i, secs.length)).join("")}</div>
          <section class="stack" data-panel="page" ${S.sec === "page" ? "" : "hidden"}>
            <h2>썸네일 배지</h2>
            <div class="field"><input type="text" id="badges" aria-label="썸네일 배지" autocomplete="off" value="${esc((page.thumbnail_badges || []).join(", "))}"><p class="hint">쉼표로 구분, 최대 3개</p></div>
          </section>
        </div>
        <div class="preview">
          <div class="phd"><span class="muted">고칠 부분을 누르세요</span><a href="/api/products/${S.p.id}/preview" target="_blank" rel="noopener">새 창으로 보기</a></div>
          <div class="frame"><iframe id="pv" title="상세페이지 미리보기"></iframe></div>
        </div>
      </fieldset>
    </div>
    <div class="actionbar">
      <span id="save-state">자동 저장됨</span><span class="spacer"></span>
      <span class="muted">${todo.length ? `${todo.length}개 섹션, ${cost("image", todo.length * cand, won(todo.length * cand * price.nano_banana))}` : "새로 만들 AI 사진이 없습니다"}</span>
      <button type="button" class="btn primary" id="gen-all" ${busy || !todo.length || running("generate_all") ? "disabled" : ""}>${running("generate_all") ? "만드는 중…" : "필요한 AI 사진 모두 만들기"}</button>
    </div>`;

  const root = $("#sections");
  const frame = $(".frame");
  new ResizeObserver(() => frame.style.setProperty("--s", frame.clientWidth / 860)).observe(frame);
  openSection(S.sec);
  refreshPreview();

  $$("[data-open]").forEach((b) => (b.onclick = () => openSection(b.dataset.open, true)));
  $$("[data-i=engine]").forEach((x) => (x.onchange = () => {
    $("[data-cost]", x.closest(".sec")).textContent = cost("image", cand, `${cand}장, ${won(cand * (price[x.value] || price.nano_banana))}`);
  }));
  $$("[data-move]").forEach((b) => (b.onclick = () => {
    const card = b.closest(".sec");
    const dir = +b.dataset.move;
    const sib = dir < 0 ? card.previousElementSibling : card.nextElementSibling;
    if (!sib) return;
    dir < 0 ? root.insertBefore(card, sib) : root.insertBefore(sib, card);
    saveNow(true);
  }));
  $$("[data-remove]").forEach((b) => (b.onclick = () => {
    if (!confirm("이 섹션을 삭제할까요?")) return;
    const card = b.closest(".sec");
    S.sec = (card.nextElementSibling || card.previousElementSibling)?.dataset.sid || "page";
    card.remove();
    saveNow(true);
  }));
  $("#add-sec").onclick = () => guard(async () => {
    if (!(await flushSave())) return;
    const t = $("#add-type").value;
    const page = collectPage();
    const at = page.sections.length - (page.sections.at(-1)?.type === "notice" ? 1 : 0);
    page.sections.splice(at, 0, {
      type: t, title: labels[t], subtitle: "", body: "", items: [],
      image: { needed: ["hero", "scene"].includes(t), engine: "nano_banana", prompt: "", use_room_photo: false, aspect_ratio: "4:3" },
    });
    S.p = await api("PATCH", `/api/products/${S.p.id}`, { page });
    S.sec = S.p.page.sections[at].id;
    rerender();
  });
  $$("[data-gen]").forEach((b) => (b.onclick = () => guard(async () => {
    if (!(await flushSave())) return;
    await startJob(`/api/products/${S.p.id}/sections/${b.dataset.gen}/generate`);
    b.disabled = true; b.textContent = "만드는 중…";
  })));
  $("#gen-all").onclick = () => guard(async () => {
    if (!(await flushSave())) return;
    await startJob(`/api/products/${S.p.id}/generate_all`);
    rerender();
  });
  $$("[data-pick]").forEach((b) => (b.onclick = () => guard(async () => {
    if (!(await flushSave())) return;
    S.p = await api("POST", `/api/products/${S.p.id}/sections/${b.dataset.pick}/select`, { path: b.dataset.path });
    $$(`[data-pick="${b.dataset.pick}"]`).forEach((x) => { x.classList.toggle("sel", x === b); x.setAttribute("aria-pressed", String(x === b)); });
    b.closest(".imgpanel").classList.add("has-pick");
    $(`[data-unsel="${b.dataset.pick}"]`).hidden = false;
    refreshPreview();
  })));
  $$("[data-unsel]").forEach((b) => (b.onclick = () => guard(async () => {
    if (!(await flushSave())) return;
    S.p = await api("POST", `/api/products/${S.p.id}/sections/${b.dataset.unsel}/select`, { path: null });
    rerender();
  })));
}

// 섹션 하나만 펼치고, 미리보기도 그 섹션으로 옮긴다
function openSection(id, jump) {
  S.sec = id;
  $$("[data-panel]").forEach((x) => (x.hidden = x.dataset.panel !== id));
  $$("[data-open]").forEach((x) => x.setAttribute("aria-current", String(x.dataset.open === id)));
  markPreview();
  if (jump) previewTo(id);
}

// 미리보기에서 섹션을 누르면 그 섹션 편집칸이 열린다
function markPreview() {
  const ids = $$("#sections .sec").map((x) => x.dataset.sid);
  try {
    $("#pv").contentWindow.document.querySelectorAll("body > section").forEach((el, i) => {
      const on = ids[i] === S.sec;
      el.style.cssText = `cursor:pointer;${on ? "outline:3px solid var(--primary);outline-offset:-3px;box-shadow:inset 0 0 0 5px #fff" : ""}`;
      el.onclick = () => openSection(ids[i]);
    });
  } catch {}
}

function previewTo(id) {
  const i = $$("#sections .sec").findIndex((x) => x.dataset.sid === id);
  try {
    const w = $("#pv").contentWindow;
    const t = w.document.querySelectorAll("body > section")[i];
    if (t) w.scrollTo(0, t.offsetTop);
  } catch {}
}

function collectPage() {
  const old = Object.fromEntries(S.p.page.sections.map((s) => [s.id, s]));
  const sections = $$("#sections .sec").map((card) => {
    const o = old[card.dataset.sid];
    const s = { ...o, image: { ...o.image } };
    $$("[data-f]", card).forEach((el) => {
      s[el.dataset.f] = el.dataset.f === "items" ? readRows(el) : el.value;
    });
    $$("[data-i]", card).forEach((el) => {
      s.image[el.dataset.i] = el.type === "checkbox" ? el.checked : el.value;
    });
    return s;
  });
  const badges = ($("#badges")?.value || "").split(",").map((x) => x.trim()).filter(Boolean).slice(0, 3);
  return { ...S.p.page, thumbnail_badges: badges, sections };
}

// ---------------- 자동 저장 (1, 2, 4단계 공통) ----------------

function setSaveState(text, bad = false) {
  const st = $("#save-state");
  if (st) { st.textContent = text; st.className = bad ? "bad" : ""; }
}

function markDirty() {
  S.dirty = true;
  setSaveState("저장 중…");
  clearTimeout(S.saveTimer);
  S.saveTimer = setTimeout(() => saveNow(false), 1200);
}

// 지금 화면에 있는 입력 내용
function collectBody() {
  if (!S.p) return null;
  if ($("#desc")) return { description: $("#desc").value, review_text: $("#reviews").value };
  if ($("[data-k]")) return { card: collectCard() };
  if ($("#sections")) return { page: collectPage() };
  return null;
}

// 저장에 성공하면 true. 실패하면 내용은 화면에 남기고 false.
async function saveNow(redraw) {
  clearTimeout(S.saveTimer);
  while (S.saving) await S.saving;
  const body = collectBody();
  S.dirty = false;
  if (!body) return true;
  const pid = S.p.id;
  setSaveState("저장 중…");
  S.saving = (async () => {
    try {
      const d = await api("PATCH", `/api/products/${pid}`, body);
      if (S.p && S.p.id === pid) S.p = d;
      return true;
    } catch (e) {
      S.dirty = true;
      setSaveState("저장하지 못했습니다", true);
      toast(e instanceof TypeError ? "저장하지 못했습니다. PageCraft 창이 켜져 있는지 확인해 주세요." : e.message, true);
      return false;
    } finally { S.saving = null; }
  })();
  const ok = await S.saving;
  if (ok && !S.dirty) setSaveState("자동 저장됨");
  if (ok && S.p && S.p.id === pid) { if (redraw) rerender(); else refreshPreview(); }
  return ok;
}

async function flushSave() {
  while (S.saving) await S.saving;
  return S.dirty ? saveNow(false) : true;
}

function refreshPreview() {
  const f = $("#pv");
  if (!f) return;
  const first = !f.getAttribute("src");
  const y = !first && f.contentWindow ? f.contentWindow.scrollY : 0;
  f.onload = () => { markPreview(); if (first) previewTo(S.sec); else try { f.contentWindow.scrollTo(0, y); } catch {} };
  f.src = `/api/products/${S.p.id}/preview?t=${Date.now()}`;
}

// ---------------- 5단계: 저장 ----------------

const SPLITS = { 2400: "높이 2,400px 정도로 나누기 (추천)", 1200: "높이 1,200px 정도로 짧게", 4000: "높이 4,000px 정도로 길게", section: "섹션마다 한 장씩", none: "나누지 않고 긴 이미지 한 장" };

function renderSave() {
  const outs = S.p.outputs || [];
  const imgs = outs.filter((f) => f.endsWith(".jpg"));
  const zip = outs.find((f) => f.endsWith(".zip"));
  const missing = S.p.page.sections.filter((s) => s.image && s.image.needed && !s.image.selected).length;
  $("#stepbody").innerHTML = `
    <div class="work">
      ${missing ? `<div class="notice">사진을 넣기로 한 섹션 중 <b>${missing}개</b>에 아직 사진이 없습니다. 그대로 저장하면 그 섹션은 사진 없이 저장됩니다.</div>` : ""}
      <div class="finish">
        <section>
          <h2>쇼핑몰용 이미지</h2>
          <p class="hint">폭 860px 상세페이지 전체 한 장과 나눈 이미지, 1000×1000 썸네일을 함께 만듭니다. 섹션 중간은 자르지 않습니다.</p>
          <label class="split">상세페이지 나누기<select id="split">${Object.entries(SPLITS).map(([k, v]) => `<option value="${k}" ${(S.p.split || "2400") === k ? "selected" : ""}>${v}</option>`).join("")}</select></label>
          ${imgs.length ? `<div class="outputs">${imgs.map((f) => `<a href="${fileUrl("output/" + f)}?t=${Date.now()}" target="_blank" rel="noopener"><img src="${fileUrl("output/" + f)}?t=${Date.now()}" alt="" loading="lazy"${f.startsWith("썸네일") ? ` class="square"` : ""}>${esc(f)}</a>`).join("")}</div>` : `<p class="empty muted">아직 저장한 이미지가 없습니다.</p>`}
        </section>
        <section>
          <h2>올리기 전에 확인하세요</h2>
          <ul>
            <li>AI 사진 속 상품이 실물과 같은지 (모양, 망, 색, 크기)</li>
            <li>사이즈·스펙 숫자가 정확한지</li>
            <li>리뷰 사진은 고객 동의를 받은 것만 썼는지</li>
            <li>“100% 차단” 같은 과장 표현이 없는지</li>
          </ul>
        </section>
      </div>
    </div>
    <div class="actionbar">
      <span class="spacer"></span>
      <span class="muted">추가 비용 없음</span>
      ${zip ? `<a class="btn" href="${fileUrl("output/" + zip)}?t=${Date.now()}" download>전체 파일 받기 (zip)</a>` : ""}
      <button type="button" class="btn primary" id="export" ${running("export") ? "disabled" : ""}>${running("export") ? "저장하는 중" : "이미지로 저장하기"}</button>
    </div>`;
  $("#export").onclick = () => guard(async () => {
    S.p.split = $("#split").value;
    await startJob(`/api/products/${S.p.id}/export`, { split: S.p.split });
    rerender();
  });
}

// ---------------- 계정 ----------------

function bindAccount() {
  const dlg = $("#account");
  $("#link-admin").hidden = S.me.role !== "admin";
  $("#btn-products").onclick = () => guard(goHome);
  $("#account-close").onclick = () => dlg.close();
  $("#btn-account").onclick = () => guard(async () => {
    S.me = await api("GET", "/api/me");
    $("#account-email").textContent = S.me.email;
    $("#usage").innerHTML = Object.values(S.me.usage).map((u) => `<div><dt>${u.label}</dt>
      <dd>${u.limit === null ? `${u.used}${u.unit} 사용, 제한 없음` : `${u.limit}${u.unit} 중 ${u.used}${u.unit} 사용`}</dd></div>`).join("");
    dlg.showModal();
  });
  $("#pw-form").onsubmit = (e) => {
    e.preventDefault();
    const f = e.target;
    guard(async () => {
      await api("POST", "/api/auth/password", { old: f.elements.old.value, new: f.elements.new.value });
      f.reset();
      dlg.close();
      toast("비밀번호를 바꿨습니다. 다른 기기에서는 로그아웃됩니다.");
    });
  };
  $("#logout").onclick = () => guard(async () => {
    if (!(await flushSave())) return;
    await api("POST", "/api/auth/logout");
    location.href = "/login";
  });
}

window.addEventListener("beforeunload", () => {
  const body = S.dirty && collectBody();
  if (body) api("PATCH", `/api/products/${S.p.id}`, body, false, true).catch(() => {});
});

(async function init() {
  await guard(async () => {
    [S.me, S.settings] = await Promise.all([api("GET", "/api/me"), api("GET", "/api/settings")]);
    bindAccount();
    await loadProducts();
    renderMain();
  });
})();
