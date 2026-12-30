# 06. 로드맵

| 단계 | 범위 | 필요한 외부 서비스 |
|---|---|---|
| 0. 검증 | 분야 하나를 정하고, 셀러 10~20명에게 수작업 대행(유료). 참고 자료 데이터 수집 | 지금 있는 툴, Claude, (선택) Affinity MCP |
| MVP 1 | 상품 카드(+사용자 확인) → 기획·문구 → 템플릿 렌더링 → 860px 내보내기. 이미지는 **1단계 원본 합성**만 (누끼 + FLUX 배경) | Claude API, fal |
| MVP 2 | 자동 품질 검사(유사도, OCR, AI 대조) + 2단계 참조 편집(Nano Banana) + 섹션 단위 재생성 편집기 | + Gemini API |
| MVP 3 | 3단계 상품 LoRA 학습(비동기, 유료 요금제) + 브랜드 프로필 + 학습 루프 | fal 학습 API |
| 이후 | 서버리스 GPU에 ComfyUI(IC-Light 등), PageCraft MCP 서버 공개, 물량이 늘면 GPU 직접 운영 검토 | Modal / RunPod |

## 기술 결정 요약
- 형태: **웹** (Next.js) + PWA
- LLM: **Claude API** (기본 Opus 5.5, 반복 작업은 Haiku 5.5를 검토)
- 이미지: **fal (FLUX, BiRefNet, LoRA) + Gemini Image**, 공급사를 바꿔 끼울 수 있게 추상화
- GPU 서버: **없음** (외부 API로 시작)
- 데이터: Postgres + pgvector, R2/S3
- 작업 처리: 작업 큐 + 웹훅 + SSE
