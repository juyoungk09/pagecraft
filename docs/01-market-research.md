# 01. 시장 조사

## 문제 정의

망고보드 같은 기존 AI 상세페이지 서비스는 범용 모델 API를 그대로 쓴다. 그래서 흔하지 않은 상품일수록 결과 품질이 떨어진다. 원인은 세 가지이고 해결책도 각각 다르다.

| 원인 | 증상 | 해결 방향 |
|---|---|---|
| 상품 모양 왜곡 | 라벨 글자 깨짐, 형태와 색이 바뀜 | 원본 픽셀 합성 + 품질 검사, 필요하면 상품 LoRA |
| 상품 지식 부족 | 문구가 엉뚱하거나 너무 일반적임 | 상품 정보를 모아 넣어주는 방식(RAG) + 사용자 확인 단계 |
| 카테고리 구성 부재 | 섹션 구성이 상품에 안 맞음 | 카테고리별 기획 규칙 + 참고 자료 |

→ "학습"은 세 가지 수단 중 하나일 뿐이다.

## 경쟁 서비스: 사용자 상품 학습 가능 여부

| 구분 | 서비스 | 사용자 상품 학습 | 비고 |
|---|---|---|---|
| 국내 상세페이지 | 망고보드 | ❌ | 2026년 2월 AI 상세페이지 기능 출시 |
| | 제디터(가비아) | ❌ | 상품 사진 최대 3장 분석, 블록 조립형 |
| | 드랩아트 | ❌ | 자체 모델 사용. 쿠팡·CJ올리브영 등 B2B 고객에게만 따로 맞춰 공급 |
| | 카페24 에디봇 | ❌ | 카테고리 자동 인식 + 템플릿 |
| | 상세페이지연구소 | ❌ | 기획 중심, 피그마로 내보내기 |
| 해외 상품사진 | Flair.ai | ✅ | 상품 학습이 핵심 기능, 월 $8~26 |
| | Claid.ai | ✅ (Pro 요금제 이상) | 상품 라인별 학습 |
| | Photoroom / Pebblely | ❌ | 브랜드킷·템플릿으로만 일관성 유지 |
| | Everypixel Workroom | ✅ | 같은 상품 사진 15~30장, 학습 20~50분 |
| 범용 | Adobe Firefly Custom Models | 일부 | 2026년 3월 공개 베타. 스타일 학습 위주이고, Adobe는 특정 상품 학습을 권하지 않음 |
| 개발자용 API | fal.ai LoRA 학습 | ✅ | 1회 약 $2~6.4 |

**결론: "국내 셀러용 상세페이지 + 자기 상품 학습"을 합친 서비스는 없다.**

## 이미지 모델이 상품을 얼마나 정확히 유지하나

2026년 리뷰 블로그 출처라 참고용이다.

- Dropship.io 테스트에서 상품을 정확히 유지한 비율: Nano Banana 2는 29%, Nano Banana Pro는 28%, FLUX.2 Klein은 17%
- Nano Banana(Gemini) 계열은 라벨과 로고에 강하고, FLUX Kontext와 FLUX.2는 상품 형태를 유지한 채 장면을 바꾸는 데 강하다.
- 어떤 모델도 라벨 글자를 사람이 검수하지 않아도 될 수준은 아니다.
- → 생성 모델에 상품 표현을 통째로 맡기면 안 된다. **원본 합성과 자동 품질 검사가 필수**다.

## 출처
- [AI 상세페이지 툴 비교 - 원포인트 블로그](https://1point.kr/blog/business-insights/ai-detail-page-tools/)
- [상세페이지 AI 툴 10가지 비교 - draph](https://draph.ai/best_detail_page_ai_tools_comparison/)
- [제디터(가비아)](https://geditor.gabia.com/)
- [드랩아트 출시 기사 - ITWorld](https://www.itworld.co.kr/article/3548286/)
- [Pebblely vs Flair vs Claid vs Photoroom (2026)](https://www.aitoolbox.hk/articles/best-ai-product-photography-tools-2026-pebblely-vs-flair-vs-claid-vs-photoroom/)
- [7 Best AI Tools for Product Consistency (2026)](https://filmthreat.com/features/7-best-ai-tools-for-product-consistency-in-ad-creatives-2026/)
- [Everypixel Workroom - Train a product LoRA](https://workroom.everypixel.com/help/train-product)
- [Adobe Firefly Custom Models](https://business.adobe.com/products/firefly-business/custom-models)
- [Adobe - Best practices for training custom models](https://helpx.adobe.com/be_en/firefly/web/work-with-enterprise-features/train-custom-models/best-practices-to-effectively-prepare-and-create-custom-models.html)
- [AI Product Photography Fidelity Test - Dropship.io](https://www.dropship.io/blog/ai-product-photography)
- [Best AI image generator for product photography - CSuite](https://csuite.so/blog/best-ai-image-generator-product-photography)
- [ORALAB - Top AI image models for product photography](https://www.oralab.ai/blog/top-ai-image-models-product-photography)
