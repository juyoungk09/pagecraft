# 03. AI 스택

## 기본 원칙: Claude가 머리, 이미지 API가 손

Claude는 이미지를 읽고 이해하지만 **이미지를 생성하지 못하고, 사용자가 파인튜닝할 수도 없다.** 그래서 역할을 이렇게 나눈다.

| 단계 | 담당 | Claude를 쓰는 방식 |
|---|---|---|
| 상품 이해 | **Claude** | 사진 분석, 구조화된 출력으로 상품 카드 JSON, web search 도구로 조사 |
| 기획·문구 | **Claude** | 기획 규칙과 참고 자료를 넣고 생성. 반복해서 넣는 내용은 프롬프트 캐싱 |
| 광고 규정 검사 | **Claude** | 금지 표현 검사와 수정안 |
| 합성 파라미터 | **Claude** | 배치, 크기, 그림자 방향을 JSON으로 출력하면 코드가 실행 |
| 이미지 생성 | fal (FLUX, LoRA), Gemini, GPT Image | Claude는 이미지 프롬프트를 작성 |
| 품질 검사 | **Claude** + DINOv2/OCR | 원본과 생성본을 대조해 판정 |

### Claude 모델 (2026-12 기준 가격, 100만 토큰당 입력/출력)
- **Claude Opus 5.5** (`claude-opus-5-5`, $4 / $20): 기획과 문구에 기본으로 쓴다.
- **Claude Haiku 5.5** (`claude-haiku-5-5`, $0.10 / $0.50): 품질 검사·분류 같은 반복 작업을 싸게 돌리는 선택지다. 품질이 유지되는지 비교한 뒤 정한다.
- 대량 일괄 처리는 Batch API로 50% 할인받는다.

## 이미지 모델 선택

**하나만 고르지 않고 용도별로 섞어 쓴다. LoRA는 처음부터 필수가 아니지만, 나중에 붙일 수 있게 FLUX(fal)를 기본으로 넣어 둔다.**

| 용도 | 추천 | 이유 |
|---|---|---|
| 누끼(배경 제거) | BiRefNet (fal/Replicate) | 저렴하고 정확함 |
| 배경 생성 | **FLUX Fill / Kontext (fal)** | 마스크를 따라 주변만 생성하는 데 강함, LoRA로 확장 가능 |
| 사용 장면·연출 컷 | **Nano Banana (Gemini)** | 라벨·로고 유지가 가장 나음 |
| 대안 | FLUX Kontext / GPT Image | 장애·품질 문제에 대응 |
| 상품·브랜드 학습 | **FLUX + LoRA (fal)** | 비공개 모델(Gemini, GPT)은 LoRA 불가 |
| 글자 | 생성 모델 사용 안 함 | 템플릿 레이어로 넣음 |

→ **fal 계정 하나 + Gemini API 키 하나**로 전부 해결된다.

## LoRA를 API로 쓰는 법 (fal 기준)

```
① 상품 사진 10~30장을 ZIP으로 묶어 업로드
② 학습 API 호출 (fal-ai/flux-lora-fast-training)
   입력: 이미지 ZIP 주소, 트리거 단어(예: "PCFT_SKU123")
   → 작업이 큐에 들어가고, 끝나면 웹훅 (20~60분)
③ 결과 LoRA 파일 주소를 R2/S3에 보관하고 상품 ID와 연결
④ 생성 API 호출 (fal-ai/flux-lora): 프롬프트 + LoRA 파일 주소 + 강도
```

| 학습 서비스 | 비용 (1,000스텝) | 비고 |
|---|---|---|
| fal FLUX.1 fast | 약 $2 | 생성은 메가픽셀당 약 $0.035 |
| fal FLUX 3 Klein | 약 $4.3 | fal이 새 프로젝트에 추천, 생성 단가가 더 쌈 |
| fal FLUX.2 dev | 약 $6.4 | |
| Replicate | 비슷한 수준 | trainings API |

- LoRA는 **공개된 오픈 모델(FLUX 등)에만** 붙일 수 있다.
- 학습이 오래 걸리므로 비동기 작업 + 웹훅 + "학습 완료" 알림 화면이 필요하다.

## GPU 서버가 필요한가?

**필요 없다.** 학습과 생성 모두 fal/Replicate가 GPU를 돌리고 쓴 만큼만 과금한다. 내 서버는 GPU 없는 일반 서버면 된다(Vercel, Railway, Fly.io, 작은 VM).

GPU를 직접 운영해야 하는 시점:
1. **비용**: 생성량이 늘어서 API 비용이 GPU를 빌리는 비용보다 커질 때. 대략 월 수만 장 이상, 월 수백만 원대가 기준이니 그때 계산해 본다.
2. **API로는 안 되는 작업**: IC-Light와 ControlNet을 엮은 ComfyUI 워크플로처럼 API 엔드포인트가 없는 공정이 필요할 때

→ 그때도 먼저 **서버리스 GPU(Modal, RunPod Serverless)에 ComfyUI**를 올려 본다. GPU를 사거나 장기로 빌리는 건 그 다음이다.

## 원가 추정 (상세페이지 1건)

| 항목 | 추정 |
|---|---|
| Claude (Opus 5.5, 입력 약 3만, 출력 약 8천 토큰) | 약 $0.3 (캐싱을 적용하면 더 낮음) |
| 이미지 (섹션 6~10장, 재생성 포함) | $0.3~1 |
| **합계** | **건당 약 $1 안팎** |
| LoRA 옵션 | 상품당 $2~6, 한 번만 |

## 출처
- [fal.ai Train FLUX LoRA Fast](https://fal.ai/models/fal-ai/flux-lora-fast-training)
- [fal.ai - Fine-Tune FLUX: costs](https://fal.ai/learn/devs/how-to-fine-tune-flux-with-the-api)
- [AI Product Photography Fidelity Test - Dropship.io](https://www.dropship.io/blog/ai-product-photography)
- [Best AI image generator for product photography - CSuite](https://csuite.so/blog/best-ai-image-generator-product-photography)
