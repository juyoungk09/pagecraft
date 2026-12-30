"use strict";

const MODES = {
  login: { title: "로그인", submit: "로그인", other: "signup", link: "계정이 없으면 가입하기" },
  signup: { title: "가입", submit: "가입", other: "login", link: "이미 계정이 있으면 로그인" },
  setup: { title: "관리자 계정 만들기", submit: "만들기", lead: "처음 한 번만 합니다. 설정 코드는 PageCraft를 실행한 창에 나와 있습니다. 지금까지 만든 상품은 이 계정으로 옮겨집니다." },
};
let state = null, mode = "login";

function show(next) {
  mode = next;
  const m = MODES[mode], f = $("#form").elements;
  document.title = `PageCraft ${m.title}`;
  $("#title").textContent = m.title;
  $("#submit").textContent = m.submit;
  const lead = m.lead || (mode === "signup" && state.signup === "approve" ? "가입한 뒤 관리자가 승인하면 쓸 수 있습니다." : "");
  $("#lead").textContent = lead;
  $("#lead").hidden = !lead;
  $("#pw-hint").hidden = mode === "login";
  f.password.autocomplete = mode === "login" ? "current-password" : "new-password";
  f.password.minLength = mode === "login" ? 0 : 8;
  $("#code-row").hidden = mode !== "setup";
  f.code.required = mode === "setup";
  $("#switch").hidden = mode === "setup" || state.signup === "closed";
  $("#switch").textContent = m.link || "";
  $("#error").hidden = true;
}

$("#switch").onclick = () => show(MODES[mode].other);
$("#form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target.elements, err = $("#error"), btn = $("#submit");
  err.hidden = true;
  btn.disabled = true;
  try {
    const body = { email: f.email.value, password: f.password.value };
    if (mode === "setup") body.code = f.code.value;
    const r = await api("POST", `/api/auth/${mode}`, body);
    if (r.status === "active") { location.href = "/"; return; }
    show("login");
    f.password.value = "";
    $("#lead").textContent = "가입 신청을 받았습니다. 관리자가 승인하면 로그인할 수 있습니다.";
    $("#lead").hidden = false;
  } catch (e) {
    err.textContent = e instanceof TypeError ? "서버에 연결하지 못했습니다." : e.message;
    err.hidden = false;
  }
  btn.disabled = false;
};

guard(async () => {
  state = await api("GET", "/api/auth/state");
  show(state.setup ? "setup" : "login");
  $("#form").elements.email.focus();
});
