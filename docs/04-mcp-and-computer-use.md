# 04. MCP와 computer use

## MCP로 이미지 생성이 가능한가?

**가능하지만 그림을 그리는 건 Claude가 아니다.** MCP는 Claude가 다른 프로그램의 기능을 호출하는 통로다. 실제로 그리는 건 연결된 모델(FLUX, Gemini, Canva AI 등)이다. 결국 이미지 API를 한 단계 거쳐서 부르는 것과 같다.

### Affinity MCP (Canva 공식, 2026년 4월)
- **내 PC에서만 돌아간다.** Affinity 데스크톱 앱과 Claude Desktop이 둘 다 켜져 있어야 하고, 인증도 앱에 로그인한 계정으로 한다.
- 주로 하는 일은 레이어 이름 정리, 일괄 편집, 스크립트 자동화다. 이미지 생성은 Canva AI를 따로 허용해야 하고, 그것도 내 Canva 사용량에서 빠진다.
- → 개인 작업 자동화용이라 **서비스 엔진으로는 쓸 수 없다**(약관 문제도 있음).

### 서버에서 쓸 수 있는 MCP
- fal(`mcp.fal.ai`)과 Replicate(`mcp.replicate.com`)가 공식 원격 MCP 서버를 운영한다.
- 그래도 서비스 백엔드에서는 **이미지 API를 직접 호출하는 게 낫다.**

| | MCP 경유 | API 직접 호출 |
|---|---|---|
| 비용 | 도구를 호출할 때마다 Claude 토큰이 추가로 듦 | 이미지 생성 비용만 |
| 병렬 처리 | Claude가 하나씩 호출 | 코드에서 동시에 요청 |
| 제어 | Claude가 파라미터를 정함 (결과가 들쭉날쭉) | 시드, LoRA 강도, 마스크를 코드로 고정 |
| 재시도·품질 검사 | 만들기 까다로움 | 작업 큐에서 간단히 처리 |

### MCP가 쓸모 있는 곳
1. **개발과 프로토타이핑**: Claude Code나 Desktop에 fal MCP를 붙여서 프롬프트와 모델 조합을 실험한다.
2. **유통 채널로 쓰기**: 나중에 PageCraft를 MCP 서버로 공개하면, Claude를 쓰는 셀러가 대화 한 마디로 내 서비스를 부를 수 있다.

## computer use로 디자인 툴을 조작해 합성시키기

Claude의 computer use는 스크린샷을 보고 마우스와 키보드를 조작해 포토샵이나 Affinity를 쓸 수 있다. **기술적으로는 가능하지만 서비스 엔진으로는 비추천이다.**

| 문제 | 내용 |
|---|---|
| 느림 | 합성 한 장에 수 분, 페이지 하나면 수십 분 |
| 비쌈 | 스크린샷이 매번 이미지 토큰으로 들어가서 코드 처리보다 수십 배 비쌈 |
| 불안정 | 메뉴 위치가 바뀌거나 팝업, 업데이트가 생기면 흐름이 깨짐 |
| 확장 | 동시 요청 수만큼 프로그램이 설치된 VM이 필요함 |
| 라이선스 | 데스크톱 프로그램을 서버에서 남의 작업용으로 자동 실행하면 약관 위반 소지 |
| 품질 | 조명·그림자 품질은 결국 툴 안의 AI(Firefly 등)가 결정함 |

### 대안 (추천 순)
1. **코드로 합성 (추천)**: Claude가 배치·크기·그림자를 JSON으로 결정하고, 코드가 누끼 → 배치(sharp/Pillow) → 그림자 → 배경 생성을 실행한다. 몇 초면 끝나고 결과가 항상 같다.
2. **디자인 툴의 API·스크립트**: Adobe Photoshop API(Firefly Services, 상업 계약 필요), Affinity 스크립팅 SDK
3. **computer use**: API가 없는 프로그램을 쓸 수밖에 없을 때만

**핵심: Claude에게 툴을 조작시키지 말고, 무엇을 어떻게 합성할지 결정만 시킨다.**

computer use가 쓸모 있는 경우: 검증 단계에서 본인 PC로 직접 대행할 때(이것도 Affinity MCP가 더 안정적), 그리고 API가 없는 웹 화면을 다루는 내부 운영 자동화(각 플랫폼 약관 확인 필요).

## 출처
- [Affinity connector - Claude marketplace](https://claude.com/marketplace/connectors/affinity-106b90)
- [Affinity by Canva: Is It Free? Catch, AI and Setup](https://better-design.com/blog/affinity-by-canva)
- [aboalrejalai/affinity-mcp - GitHub](https://github.com/aboalrejalai/affinity-mcp)
- [Replicate MCP: AI Image Generation for Claude](https://modelslab.com/blog/api/replicate-mcp-ai-image-generation-claude-vs-code)
- [Best MCP Servers for AI Image and Video Generation (2026)](https://cnaps.ai/blog/mcp-servers-image-video-generation)
- [MCP Servers for AI Image and Video (2026)](https://techyorker.com/mcp-servers-for-ai-image-and-video/)
