# PageCraft

상품 사진, 도안, 리뷰로 쇼핑몰 상세페이지(860px)와 썸네일을 만드는 웹 도구. 사용자마다 로그인해서 자기 상품만 보고, 관리자가 AI 사용 횟수를 정한다.

- **Claude**: 상품 분석(상품 카드), 상세페이지 구성과 문구
- **fal (Nano Banana / FLUX Kontext)**: 배경 사진에 실제 상품을 넣은 홍보 사진. Claude가 원본과 비교해 다른 점을 표시
- **FLUX LoRA (선택)**: 홍보 사진 단계에서 상품 사진 15~30장으로 상품 전용 모델을 학습해 사진 생성에 사용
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
| 1. 자료 올리기 | 상품 사진, 도안·스펙, 리뷰 사진(동의 체크), 배경 사진, 설치 과정 사진, 설명과 리뷰 글 | – |
| 2. 상품 정보 확인 | AI가 정리한 장점·스펙·사이즈 확인, "확인 필요" 항목 수정 | 100~300원 |
| 3. 홍보 사진 | (선택) 상품 학습 1회 약 2,800원. 배경, 사람(없음·손만·포함), 장수를 고르면 여러 장을 만들고 원본과 비교. 쓸 사진을 고르면 그 사진을 보고 상세페이지를 구성 | 1장당 약 55원 + 장면 구성·비교, 상세페이지 구성 200~500원 |
| 4. 상세페이지 편집 | 문구 수정, 섹션 순서 변경, 사진 교체 | 새 AI 사진 1장당 약 55원 |
| 5. 이미지로 저장 | 높이나 섹션 단위로 나눈 상세페이지 JPG, 전체 한 장 + 썸네일 2종 + zip | 0원 |

## 사용자와 횟수 제한

- 가입하면 기본은 **승인 대기**. 관리자 페이지에서 승인, 중지, 임시 비밀번호 발급, 가입 방식 변경
- 상품 분석, 문구 작성, AI 사진, 상품 학습을 사용자별로 한 달 몇 번까지 쓸지 정한다. 매달 1일(한국 시간)에 다시 채워지고, 실패한 작업은 세지 않는다
- 관리자도 다른 사용자의 상품은 볼 수 없다
- 관리자가 비밀번호를 잊으면 서버에서 `python -m app.accounts 이메일`로 임시 비밀번호를 만든다

## 서버에 올리기 (Ubuntu + Docker)

서버에 Docker와 git이 있어야 한다.

1. `git clone https://github.com/juyoungk09/pagecraft.git && cd pagecraft`
2. `docker compose up -d --build`
3. `docker compose logs app`에 나온 설정 코드를 확인한다
4. 앱은 서버 안의 `http://localhost:8760`에서만 열린다. 서버에서 쓰는 터널이나 리버스 프록시(cloudflared, Caddy, Nginx 등)를 이 주소로 연결한다. 로그인은 https 주소에서만 된다
5. 도메인으로 접속해 설정 코드로 바로 관리자 계정을 만들고, 관리자 페이지에 API 키를 넣는다

- 포트를 바꾸려면 `.env`에 `PAGECRAFT_HOST_PORT=번호`를 적는다
- `compose.yaml`의 `PAGECRAFT_CLOUDFLARE: "1"`은 접속자 IP를 Cloudflare가 알려준 값으로 본다는 뜻이다. **Cloudflare를 거치지 않으면 이 줄을 지운다.** 그대로 두면 접속자가 IP를 속여 로그인 시도 제한을 피할 수 있다
- Cloudflare를 거치면 이 주소에 "Cache Everything" 규칙을 걸지 않는다. 로그인한 사람의 사진이 캐시될 수 있다
- 업데이트: `git pull` 뒤에 2번을 다시 한다. 데이터는 그대로 남는다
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
demo/scripts/    원본 사진 합성 실험
```

설정값(모델, fal 엔드포인트, 페이지당 AI 사진 수)은 `.env.example`을 참고해 `.env`에서 바꿀 수 있다.

## AI 티를 줄이는 장치
- 연출 컷 프롬프트에 "스마트폰 자연광, 실제 한국 가정, 글자·과장 조명 금지"를 공통으로 넣음
- 상품 사진을 참조 이미지로 넣고 "모양·망·투명도·색을 그대로" 지시
- 공간 사진을 올리면 그 실제 공간에 상품을 넣음 (AI가 방을 새로 그리지 않음)
- 섹션당 2장씩 뽑아서 사람이 고름, 실물과 다른 사진은 쓰지 않기
- 글자는 이미지 생성으로 넣지 않고 템플릿 레이어로
