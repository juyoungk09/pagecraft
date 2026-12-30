"use strict";

const STATUS = { pending: "승인 대기", active: "사용 중", blocked: "중지됨" };
const PAGE_SIZE = 10;
let A = null, page = 1;

const limitInputs = (limits, used) => Object.entries(A.kinds).map(([k, { label, unit }]) => `<label>${label}
  <input type="number" min="0" max="1000000" step="1" name="${k}" value="${limits[k] ?? ""}" placeholder="제한 없음">
  ${used ? `<span class="hint">${used[k]}${unit} 사용</span>` : ""}</label>`).join("");

const readLimits = (form) => Object.fromEntries(Object.keys(A.kinds).map((k) => {
  const v = form.elements[k].value;
  return [k, v === "" ? null : Number(v)];
}));

function userHTML(u) {
  const act = u.role === "admin" ? "" : u.status === "active"
    ? `<button type="button" class="btn plain danger" data-status="blocked">사용 중지</button>`
    : `<button type="button" class="btn ${u.status === "pending" ? "primary" : ""}" data-status="active">${u.status === "pending" ? "승인" : "다시 허용"}</button>
       ${u.status === "pending" ? `<button type="button" class="btn plain danger" data-status="blocked">거절</button>` : ""}`;
  return `<form class="user" data-uid="${u.id}">
    <div class="who"><b>${esc(u.email)}</b>
      <span class="muted">${u.role === "admin" ? "관리자" : STATUS[u.status]}, 상품 ${u.products}개, ${new Date(u.created * 1000).toLocaleDateString("ko-KR")} 가입</span></div>
    <div class="limits">${limitInputs(u.limits, u.used)}<button type="submit" class="btn">횟수 저장</button></div>
    <div class="row">${act}<button type="button" class="btn plain" data-reset>임시 비밀번호 만들기</button></div>
  </form>`;
}

async function load() {
  A = await api("GET", "/api/admin");
  const waiting = A.users.filter((u) => u.status === "pending").length;
  $("#count").textContent = `${A.users.length}명${waiting ? `, 승인 대기 ${waiting}명` : ""}`;
  renderUsers();
  $("#defaults").innerHTML = `<label class="mode">가입 방식<select name="signup">
      <option value="approve">가입하면 관리자가 승인</option><option value="open">누구나 바로 사용</option><option value="closed">가입 받지 않음</option></select></label>
    <p class="hint">새로 가입하는 사람이 한 달에 쓸 수 있는 횟수입니다. 이미 가입한 사람은 바뀌지 않습니다.</p>
    <div class="limits">${limitInputs(A.settings.limits)}<button type="submit" class="btn">저장</button></div>`;
  $("#defaults").elements.signup.value = A.settings.signup;
  for (const k of ["anthropic", "fal"]) {
    const el = $(`#k-${k}`);
    el.textContent = A.keys[k] ? "저장됨" : "없음";
    el.className = "pill " + (A.keys[k] ? "ok" : "no");
  }
}

function renderUsers() {
  const pages = pageCount(A.users.length, PAGE_SIZE);
  page = Math.min(page, pages);
  $("#users").innerHTML = A.users.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map(userHTML).join("") + pagerHTML(page, pages, "사용자 목록 페이지");
  $$(".user").forEach(bindUser);
  bindPager((to) => { page = to; renderUsers(); $("#users").scrollIntoView({ block: "start" }); });
}

function bindUser(form) {
  const u = A.users.find((x) => x.id === +form.dataset.uid);
  form.onsubmit = (e) => {
    e.preventDefault();
    guard(async () => {
      const limits = readLimits(form);
      await api("PATCH", `/api/admin/users/${u.id}`, { limits });
      u.limits = limits; // 페이지를 옮겼다 와도 저장한 값이 보이게
      toast("횟수를 저장했습니다.");
    });
  };
  $$("[data-status]", form).forEach((b) => (b.onclick = () => guard(async () => {
    const status = b.dataset.status;
    if (status === "blocked" && !confirm(`${u.email} 계정을 쓰지 못하게 할까요? 상품은 지워지지 않습니다.`)) return;
    // 승인할 때는 옆에 적어 둔 횟수도 같이 저장한다
    if (status === "active" && !form.reportValidity()) return;
    await api("PATCH", `/api/admin/users/${u.id}`, status === "active" ? { status, limits: readLimits(form) } : { status });
    await load();
    toast(status === "active" ? "이제 쓸 수 있는 계정입니다." : "계정을 중지했습니다.");
  })));
  $("[data-reset]", form).onclick = () => guard(async () => {
    if (!confirm(`${u.email}의 비밀번호를 새로 만들까요? 지금 비밀번호는 바로 못 쓰게 됩니다.`)) return;
    const { password } = await api("POST", `/api/admin/users/${u.id}/password`);
    prompt("임시 비밀번호입니다. 지금 복사해서 전달하세요. 다시 볼 수 없습니다.", password);
  });
}

$("#defaults").onsubmit = (e) => {
  e.preventDefault();
  guard(async () => {
    await api("POST", "/api/admin/settings", { signup: e.target.elements.signup.value, limits: readLimits(e.target) });
    toast("저장했습니다.");
  });
};
$("#keys").onsubmit = (e) => {
  e.preventDefault();
  const f = e.target;
  guard(async () => {
    await api("POST", "/api/admin/keys", { anthropic_key: f.elements.anthropic_key.value || null, fal_key: f.elements.fal_key.value || null });
    f.reset();
    await load();
    toast("저장했습니다.");
  });
};
guard(load);
