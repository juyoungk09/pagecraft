# PageCraft

상품 사진, 도안, 리뷰로 쇼핑몰 상세페이지(860px)와 썸네일을 만드는 웹 도구. 사용자마다 로그인해서 자기 상품만 보고, 관리자가 AI 사용 횟수를 정한다.

- **Claude**: 상품 분석(상품 카드), 상세페이지 구성과 문구
- **fal (Nano Banana / FLUX Kontext)**: 실제 상품 사진을 참조한 연출 컷
- **FLUX LoRA (선택)**: 상품 사진 15~30장으로 상품 전용 학습
- 원리 그림, 설치 단계, 사이즈표, 스펙표는 AI 이미지 없이 템플릿으로 그려서 **0원**

## 처음 설정 (한 번만)

1. Python 3.11 이상 설치 (python.org)
2. `run.bat` 더블클릭 → 브라우저가 열림
3. 실행 창에 나온 **설정 코드**로 관리자 계정 만들기 (전에 만든 상품은 이 계정으로 옮겨짐)
4. 오른쪽 위 **관리자** 페이지에 API 키 입력
   - Claude: console.anthropic.com → API Keys
   - fal: fal.ai → Dashboard → Keys (크레딧 충전 필요)

이미지 저장에는 PC에 있는 Edge 또는 Chrome을 씁니다.

## 사용 순서

| 단계 | 할 일 | 비용(대략) |
|---|---|---|
| 1. 자료 올리기 | 상품 사진, 도안·스펙, 리뷰 사진(동의 체크), 공간 사진, 설치 과정 사진, 설명과 리뷰 글 | – |
| 2. 상품 정보 확인 | AI가 정리한 장점·스펙·사이즈 확인, "확인 필요" 항목 수정 | 100~300원 |
| 3. 상세페이지 편집 | 문구 수정, 섹션 순서 변경, AI 연출 컷 생성·선택 (올린 사진도 선택 가능) | 연출 컷 1장당 약 55원 |
| 4. 이미지로 저장 | 섹션 경계에서 나눈 상세페이지 JPG + 썸네일 2종 + zip | 0원 |

## 사용자와 횟수 제한

- 가입하면 기본은 **승인 대기**. 관리자 페이지에서 승인, 중지, 임시 비밀번호 발급, 가입 방식 변경
- 상품 분석, 문구 작성, AI 사진, 상품 학습을 사용자별로 한 달 몇 번까지 쓸지 정한다. 매달 1일(한국 시간)에 다시 채워지고, 실패한 작업은 세지 않는다
- 관리자도 다른 사용자의 상품은 볼 수 없다
- 관리자가 비밀번호를 잊으면 서버에서 `python -m app.accounts 이메일`로 임시 비밀번호를 만든다

## 서버에 올리기 (Ubuntu + Cloudflare 터널)

서버에 Docker와 git이 있어야 한다. 포트는 열지 않아도 된다.

1. 서버에서 `git clone 저장소주소 pagecraft && cd pagecraft` (비공개 저장소면 GitHub의 Deploy key를 서버에 등록한다)
2. Cloudflare Zero Trust에서 터널을 만들고 토큰을 복사한다
3. 서버의 이 폴더에 `.env`를 만들고 `TUNNEL_TOKEN=토큰`을 적는다 (`.env`는 GitHub에 올라가지 않는다)
4. `docker compose --profile tunnel up -d --build`
5. 터널의 공개 주소(Public Hostname)를 내 도메인으로 하고, 서비스는 `http://app:8760`으로 한다
6. `docker compose logs app`에 나온 설정 코드로 바로 관리자 계정을 만든다

cloudflared가 서버에 이미 돌고 있으면 2, 3은 건너뛰고 `docker compose up -d --build`만 한다. 서비스 주소는 `http://localhost:8760`이다.

- Cloudflare에서 이 주소에 "Cache Everything" 규칙을 걸지 않는다. 로그인한 사람의 사진이 캐시될 수 있다
- 업데이트: `git pull` 뒤에 4번을 다시 한다. 데이터는 그대로 남는다
- 백업: 계정, 상품, 사진, API 키가 모두 `pagecraft_data` 볼륨에 있다
  `docker compose stop app && docker run --rm -v pagecraft_data:/d -v "$PWD":/b ubuntu tar czf /b/backup.tgz -C /d . ; docker compose start app`
- 작업 상태를 메모리에 두므로 앱은 한 개만 띄운다. 다시 시작하면 하던 작업은 멈추고 횟수는 돌려준다
- 사진과 글은 Anthropic과 fal로 보내진다. 다른 사람에게 열기 전에 개인정보 처리방침에 적어야 한다

## 구조

```
app/
  main.py        FastAPI 라우트 (화면 API, 작업 실행)
  claude_ai.py   Claude 호출: analyze(상품 카드), plan(구성·문구) — 구조화된 JSON 출력
  imagegen.py    fal 호출: 참조 편집(Nano Banana/Kontext), LoRA 학습·생성
  render.py      Jinja2 템플릿 → 미리보기 HTML, Playwright(Edge)로 860px 캡처·분할
  storage.py     data/products/<id>/product.json + inputs/ images/ output/
  jobs.py        백그라운드 작업 + 상태 조회
  accounts.py    로그인, 사용 횟수, 상품 주인 (data/app.db, SQLite)
  templates/     page.html.j2(상세페이지), thumb.html.j2(썸네일)
web/             화면 (빌드 없는 HTML/JS/CSS): index(작업), login, admin
docs/            처음 기획할 때 쓴 조사 자료 (지금 구현과 다른 부분이 있다)
demo/scripts/    원본 사진 합성 실험
```

설정값(모델, fal 엔드포인트, 페이지당 AI 사진 수)은 `.env.example`을 참고해 `.env`에서 바꿀 수 있다.

## AI 티를 줄이는 장치
- 연출 컷 프롬프트에 "스마트폰 자연광, 실제 한국 가정, 글자·과장 조명 금지"를 공통으로 넣음
- 상품 사진을 참조 이미지로 넣고 "모양·망·투명도·색을 그대로" 지시
- 공간 사진을 올리면 그 실제 공간에 상품을 넣음 (AI가 방을 새로 그리지 않음)
- 섹션당 2장씩 뽑아서 사람이 고름, 실물과 다른 사진은 쓰지 않기
- 글자는 이미지 생성으로 넣지 않고 템플릿 레이어로
