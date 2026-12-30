"use strict";

// 모든 화면이 같이 쓰는 함수
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(method, url, body, isForm, keepalive = false) {
  const opt = { method, headers: {}, keepalive };
  if (body !== undefined) {
    if (isForm) opt.body = body;
    else { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  }
  const res = await fetch(url, opt);
  if (!res.ok) {
    const e = await res.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : res.status === 413 ? "파일이 너무 큽니다." : "오류가 발생했습니다.");
  }
  return res.json();
}

function toast(msg, bad = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "show" + (bad ? " bad" : "");
  clearTimeout(t._h);
  t._h = setTimeout(() => (t.className = ""), bad ? 5000 : 2500);
}

async function guard(fn) {
  try { return await fn(); } catch (e) { toast(e.message, true); }
}

// 목록 나누기. 한 페이지면 아무것도 그리지 않는다
const pageCount = (total, size) => Math.max(1, Math.ceil(total / size));

function pagerHTML(page, pages, label) {
  if (pages < 2) return "";
  // 처음, 끝, 지금 페이지 주변만 보여준다
  const near = [...Array(pages).keys()].map((i) => i + 1).filter((n) => n === 1 || n === pages || Math.abs(n - page) <= 1);
  const nums = near.map((n, i) => `${i && n - near[i - 1] > 1 ? `<span class="muted" aria-hidden="true">…</span>` : ""}
    <button type="button" data-page="${n}" aria-label="${n}페이지" ${n === page ? `aria-current="page"` : ""}>${n}</button>`).join("");
  return `<nav class="pager" aria-label="${label}">
    <button type="button" data-page="${page - 1}" ${page === 1 ? "disabled" : ""}>이전</button>${nums}
    <button type="button" data-page="${page + 1}" ${page === pages ? "disabled" : ""}>다음</button></nav>`;
}

function bindPager(go) {
  $$(".pager [data-page]").forEach((b) => (b.onclick = () => {
    go(+b.dataset.page);
    $(".pager [aria-current]")?.focus({ preventScroll: true });
  }));
}
