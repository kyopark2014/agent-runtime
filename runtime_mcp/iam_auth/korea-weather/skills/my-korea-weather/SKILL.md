---
name: my-korea-weather
version: "3.0.0-mcp"
description: 기상청 날씨누리 동네예보·현재날씨·단기예보 종합과 에어코리아 대기질로 한국 날씨를 조회합니다. MCP Apps로 시간별 기온 차트 UI를 렌더합니다. 사용자가 "날씨", "오늘 날씨", "우산", "미세먼지", "기온", "비 오나요", "현재 위치 날씨" 등을 묻거나 특정 지역(동/구/시) 날씨를 요청할 때 사용합니다. API 키 불필요.
---

# Korea Weather (Skills over MCP)

기상청 날씨누리(weather.go.kr) 행정동 단위 동네예보·현재날씨·단기예보 종합과 에어코리아 대기질을 조회합니다.
채팅 호스트가 MCP Apps를 지원하면 `get_weather` / `get_short_term_forecast` 결과에 시간별 기온 차트 UI가 함께 렌더됩니다.

로컬 Bash/`scripts/*.py`를 실행하지 마세요. 이 MCP 도구를 사용하세요.

## When to Use

- 한국 날씨 / 기온 / 강수 / 습도 / 바람 문의
- 미세먼지·초미세먼지 등 대기질 문의
- 지역명을 주지 않은 "날씨 알려줘", "우산 필요해?" 류 요청
- 특정 동·구·시 날씨 (예: 반포3동, 서초구, 부산 해운대)
- 권역 단기예보 종합 (전국 / 서울·인천·경기 / 부산·울산·경남 등)

## MCP Tools (use these — never Bash scripts)

| Tool | Purpose |
| --- | --- |
| `get_weather` | 기본 조회. `location`(동·구·시) 또는 `region`/`stnid`. MCP Apps 차트 포함. |
| `get_short_term_forecast` | 기상청 단기예보 종합 + 권역 대표지점 시간별 차트 (`region`). |
| `get_metropolitan_weather` | 수도권(stnId=109) 호환 별칭. |
| `recall_home_location` | 지역명 미지정 시 memory에서 집/거주 주소 조회. |

**Do not** invent `python skills/my-korea-weather/scripts/...` paths. 엔진은 MCP 서버 안에서 실행됩니다.

## Critical Rules

1. 지역명이 없으면 **먼저** `recall_home_location`을 호출하세요.
   - `status=ok`이고 `location`이 있으면 그 값으로 `get_weather(location=...)`를 호출하세요.
   - `LOCATION_NOT_FOUND` / `not_found` / `error`이면 `get_weather(location="")` 또는 `location="현재위치"`로 IP 폴백을 시도하세요.
   - 먼저 사용자에게 지역을 묻지 마세요.
2. 위치 해석 순서: memory(집 주소) → 공인 IP 대략 위치 → `LOCATION_NEEDED`
3. 결과가 `LOCATION_NEEDED`로 시작하거나 `code=LOCATION_NEEDED`이면 그때만 지역명을 물어보세요. 도시를 임의로 지어내지 마세요.
4. 사용자 답변에서 기온·강수확률·습도 등에 `**` / `*` 마크다운 강조를 쓰지 마세요. 예: `최고 30℃`, `강수확률 60%`.
5. tool `summary`의 기상청 날씨 아이콘 마크다운(`![설명](https://www.weather.go.kr/...)`)은 그대로 답변에 포함하세요. HTML `<img>`로 바꾸지 마세요.
6. MCP Apps UI가 차트를 보여줄 때는 같은 수치를 길게 반복하지 말고, 핵심 요약 + 필요 시 아이콘만 남기세요.

## Dispatch

### 지역명 없음

1. `recall_home_location`
2. 주소가 있으면 `get_weather(location="<주소>")`
3. 없으면 `get_weather(location="현재위치")` (내부 memory→IP)

### 지역명 / 동·구·시

```json
{"name": "get_weather", "arguments": {"location": "서울 서초구 반포3동"}}
```

```json
{"name": "get_weather", "arguments": {"location": "부산 해운대"}}
```

### 권역 단기예보 종합 (차트 중심)

```json
{"name": "get_weather", "arguments": {"region": "서울"}}
```

```json
{"name": "get_short_term_forecast", "arguments": {"region": "부산"}}
```

```json
{"name": "get_weather", "arguments": {"stnid": 109}}
```

| stnId | 대표 지역 |
| --- | --- |
| 108 / 109 | 서울·인천·경기 |
| 105 | 강원 |
| 131 | 충북 |
| 133 | 대전·세종·충남 |
| 146 | 전북 |
| 156 | 광주·전남 |
| 143 | 대구·경북 |
| 159 | 부산·울산·경남 |
| 184 | 제주 |

`location`과 `region`/`stnid`가 함께 오면 **location(동네예보)** 을 우선합니다.

## Response Contents

도구 JSON에 다음이 포함됩니다.

- `summary`: 모델이 읽을 마크다운 요약 (행정동명, 아이콘, 현재/오늘·내일, 표, 대기질, 링크)
- `current` / `daily` / `hourly`: MCP Apps 차트·패널용 구조화 데이터
- 단기예보 모드: `summary_lines`, `days`, `rows`, 권역 대표지점 `hourly`
- 출처 링크(날씨누리·에어코리아)

## Troubleshooting

### 지역을 찾을 수 없음

동·구·시까지 구체적으로 다시 조회하세요. 예: `서울 서초구`, `반포3동`.

### LOCATION_NOT_FOUND (memory)

저장된 집 주소가 없습니다. `get_weather(location="현재위치")`로 IP 폴백을 시도하거나, 사용자에게 지역명을 요청하세요.

### LOCATION_NEEDED

memory·IP 모두 실패했습니다. 사용자에게 지역명을 요청하세요.

### 네트워크 오류

날씨누리/에어코리아 일시 장애일 수 있습니다. 잠시 후 재시도하세요.
