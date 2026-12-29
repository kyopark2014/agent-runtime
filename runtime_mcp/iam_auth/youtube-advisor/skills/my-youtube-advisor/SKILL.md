---
name: my-youtube-advisor
version: "1.0.0-mcp"
description: >
  YouTube 링크의 자막(script)을 가져와 영어와 한국어 Markdown 스크립트를 항상 만들고 내용을 요약·설명·분석하며, 영상에 나오는 새로운 용어나 중요한
  최근 뉴스는 웹 검색으로 보충 설명합니다. MCP Apps로 스크립트 뷰어 UI를 렌더합니다. 사용자가 youtube.com / youtu.be 링크를 주면서
  "요약해줘", "설명해줘", "무슨 내용이야", "분석해줘", "핵심만 정리", "스크립트 뽑아줘", "자막", "이 영상 어때?" 등을
  요청하거나, 링크만 붙여넣고 내용을 물을 때 사용하세요.
---

# my-youtube-advisor (Skills over MCP)

YouTube 영상의 자막을 가져와 **영어·한국어 스크립트 Markdown 생성 → 요약 → 용어·뉴스 보충 검색 → 설명**까지 수행합니다.
완성된 스크립트는 Markdown 파일이며, 호스트의 Markdown viewer로 확인할 수 있어야 합니다.

로컬 Bash/`scripts/*.py`를 실행하지 마세요. 이 MCP 도구를 사용하세요.

## When to Use

- youtube.com / youtu.be 링크와 함께 요약·설명·분석·스크립트 요청
- 링크만 붙여넣고 내용을 물을 때
- "스크립트 보여줘/열어줘", "자막", "이 영상 어때?"

## MCP Tools (use these — never Bash scripts)

| Tool | Purpose |
| --- | --- |
| `get_transcript` | 기본 조회. `url` 필수. MCP Apps 스크립트 뷰어는 이 첫 결과에만 표시. |
| `show_translation_blocks` | `pending_translation`일 때 번역할 원문 블록을 구간(`range`, 예: `0-39`)으로 반환. |
| `render_transcript` | 빠진 언어의 번역을 적용해 영어+한국어 Markdown 스크립트를 완성. |

**Do not** invent `python skills/youtube-advisor/scripts/...` paths. 엔진은 MCP 서버 안에서 실행됩니다.

## Critical Rules

1. YouTube 링크가 있으면 **먼저** `get_transcript(url=...)`를 호출하세요. 자막을 지어내지 마세요.
2. 결과 JSON의 `pending_translation`, `missing_langs`, `translate_to`, `transcripts.ko`·`transcripts.en`, `markdown`, `markdown_filename`, `title`, `channel`, `duration_sec`, `route`를 읽습니다. 최종 스크립트에는 영어와 한국어가 모두 있어야 합니다. `ok: false`면 "오류 처리"를 따르세요.
3. **`pending_translation: true`이면** 빠진 언어를 당신이 번역합니다(YouTube 자동 번역은 클라우드 IP에서 막혀서 쓰지 않습니다).
   - `show_translation_blocks(url, range="0-39")`로 40블록씩 읽습니다.
   - `translate_to`가 `ko`이면 `translations`에 한국어를, `en`이면 `translations`에 영어를 넣습니다. `en,ko`이면 `translations`는 한국어, `translations_en`은 영어입니다.
   - 번역 문자열을 블록 순서·개수 그대로 모아 `render_transcript`를 호출합니다.
   - 번역 원칙: 의미를 살린 자연스러운 번역, 고유명사·제품명·코드는 원문 유지, 자동 자막의 명백한 오타는 문맥으로 교정, 블록 개수는 반드시 일치.
4. **스크립트 파일 첨부(필수·생략 금지):** 영어·한국어가 모두 들어간 `markdown`을 `write_file`로 `{ARTIFACTS_DIR}/<markdown_filename>`에 **명시적으로** 저장하고, `upload_file_to_s3`로 올린 뒤 **View URL**(또는 호스트가 요구하는 Download/presigned URL)을 답변의 `스크립트:` 링크에 넣습니다. `.md` View URL은 Markdown viewer로 열립니다. 사용자에게 열지 묻지 않습니다.
   - MCP Apps 뷰어가 떠 있어도 **파일 저장·업로드를 대체하지 않습니다.** 뷰어만으로 끝내거나 요약만 하고 `.md`를 생략하지 마세요.
   - `markdown`이 비어 있거나 없으면 요약을 시작하지 말고 `render_transcript`까지 끝낸 뒤 저장하세요.
   - `write_file`에 `markdown` 전체 내용을 전달하세요(빈 파일·경로만 만들지 않음).
5. 채팅에 스크립트 전문을 붙이지 말고, 요약과 Markdown viewer(또는 Download) 링크만 보여 주세요. MCP Apps 뷰어는 `get_transcript` 첫 결과만 표시합니다. `show_translation_blocks`나 `render_transcript` 뒤에 뷰어를 다시 띄우려고 `get_transcript`를 반복 호출하지 마세요. 사용자가 일부 구간을 요청하면 그 구간만 인용합니다. 후속 질문에는 이미 가져온 자막과 Markdown을 재사용합니다.

## Mandatory Progress (스크립트 첨부)

```
Task Progress:
- [ ] 1. get_transcript(url=…)
- [ ] 2. pending_translation이면 show_translation_blocks → 번역 → render_transcript
- [ ] 3. markdown(영어+한국어) 비어 있지 않은지 확인
- [ ] 4. write_file → {ARTIFACTS_DIR}/<markdown_filename>
- [ ] 5. upload_file_to_s3 → View/Download URL
- [ ] 6. 답변에 `스크립트: […](URL)` 포함 후 요약
```

## Dispatch

### 기본 조회

```json
{"name": "get_transcript", "arguments": {"url": "https://www.youtube.com/watch?v=VIDEO_ID"}}
```

### 번역이 필요한 영상

```json
{"name": "show_translation_blocks", "arguments": {"url": "https://youtu.be/VIDEO_ID", "range": "0-39"}}
```

```json
{"name": "render_transcript", "arguments": {"url": "https://youtu.be/VIDEO_ID", "translations": ["...", "..."]}}
```

영상의 자막과 결과:

| 영상의 자막 | 결과 Markdown |
| --- | --- |
| 영어 + 한국어 | 영어와 한국어 둘 다 (시간대별 정렬) |
| 한국어만 | 한국어 원문 + 영어 번역 |
| 영어만 | 영어 원문 + 한국어 번역 |
| 그 외 언어만 | 영어 번역 + 한국어 번역 |

## 내용 파악

자막을 끝까지 읽고 다음을 정리합니다.
- 영상의 주제·화자·핵심 주장과 흐름(챕터 단위, 타임스탬프 포함)
- 자동 생성 자막은 고유명사·기술 용어가 틀리게 전사되는 일이 많습니다. 문맥으로 교정하고, 확신이 없으면 "자막상 ~로 표기됨"이라고 밝힙니다.

## 검색으로 보충 (필수 판단 단계)

다음에 해당하면 **검색 도구로 확인한 뒤** 설명에 추가합니다. 도구 우선순위: 호스트의 웹 검색 MCP(`tavily`, `websearch`) → 사용 가능한 다른 웹 검색 도구.
- **새로운/낯선 용어·제품·모델·논문·프로젝트 이름** (자막 지식만으로 정의가 불확실한 것)
- **최근 뉴스·발표·출시·수치**가 언급되었거나 영상의 주장이 최신 사실에 좌우되는 경우
- 영상의 게시 시점 이후 **상황이 바뀌었을 가능성**(버전, 가격, 정책 등)

규칙:
- 검색은 용어/뉴스 **3~5개 이내**로 선별합니다(핵심 위주). 질의에는 영상 제목이나 사용자 개인정보를 넣지 않고 용어만 넣습니다.
- 검색으로 확인한 내용은 영상 내용과 **구분**해서 표시하고 출처 URL을 답니다. 확인하지 못한 것은 "확인 못 함"이라고 씁니다.
- 영상의 주장이 검색 결과와 어긋나면 그 점을 지적합니다.

## 답변 형식

사용자가 특별히 요청하지 않으면 다음 구조로 한국어로 답합니다. 요약 근거는 `get_transcript`의 `transcript`입니다.
**`스크립트:` 링크 줄은 답변 형식과 무관하게 항상 포함**합니다(짧은 요약 요청이어도 동일).

```
## <영상 제목> — <채널>
(길이, 자막 언어/자동생성 여부)
스크립트: [Markdown viewer로 보기](View URL)

### 한 줄 요약
### 핵심 내용        ← 흐름 순서, [m:ss] 타임스탬프
### 용어·배경 보충   ← 용어: 설명 (출처)
### 최근 소식        ← 관련 최신 뉴스 (출처, 날짜)
### 생각해볼 점      ← 한계, 주장의 검증 필요 부분 (필요할 때만)
```

사용자가 "짧게", "3줄로", "이 부분만" 등을 요청하면 요약 본문만 줄이고, `write_file`·`upload_file_to_s3`·스크립트 링크는 생략하지 않습니다.

## AWS 환경 설정 (차단 회피)

YouTube는 AWS/GCP 등 데이터센터 IP를 자주 차단합니다(`RequestBlocked`, `IpBlocked`). 서버는 설정된 경로를 순서대로 시도합니다.

| 순서 | 경로 | 설정 | 비고 |
| --- | --- | --- | --- |
| 1 | 직접 요청 | 없음 | 로컬·일부 IP에서만 성공 |
| 2 | 주거용(residential) 프록시 | `WEBSHARE_PROXY_USERNAME` + `WEBSHARE_PROXY_PASSWORD` 또는 `YT_PROXY_URL` | 클라우드에서 가장 안정적. **데이터센터 프록시는 같이 차단됨 — residential 사용** |
| 3 | Supadata 호스팅 API | `SUPADATA_API_KEY` | 프록시 운영 없이 쓰는 대안 |

- 비밀값은 환경변수 또는 Secrets Manager(`supadataapikey`, `ytproxyurl`, `webshareproxy`)로만 주입합니다. 코드·SKILL.md·로그에 쓰지 않습니다.
- 어떤 경로가 성공했는지 결과의 `route` 필드에 나옵니다.

## 오류 처리

- `ok: false` + 차단 의심: 위 설정이 됐는지 확인하고, 사용자에게 어떤 설정이 필요한지 알립니다. 자막 내용을 추측해서 요약하지 않습니다.
- 자막 없음/비활성: 자막이 없는 영상은 이 MCP로 처리할 수 없다고 알립니다(음성 전사는 별도 서비스 필요).
- 비공개·삭제·연령 제한 영상: 접근 불가라고 보고합니다.
- `TRANSLATION_COUNT_MISMATCH`: 번역 리스트 길이를 `block_count`와 맞춘 뒤 `render_transcript`를 다시 호출합니다.
