# tavily-search MCP (Streamable HTTP, IAM SigV4)

Tavily 웹 검색을 AgentCore Runtime(MCP)으로 배포합니다. 패턴은 [`youtube-advisor`](../youtube-advisor)를 따릅니다.

## Tools

| Tool | 설명 |
|------|------|
| `tavily_web_search` | 일반 웹 검색 (`search_depth` basic/advanced) |
| `tavily_answer_search` | 검색 + 요약 답변 |
| `tavily_news_search` | 최근 N일 뉴스 검색 |

공통 인자: `query`, `max_results`(1-19), `include_domains`, `exclude_domains`.

## API 키

`TAVILY_API_KEY` 환경변수가 있으면 우선 사용하고, 없으면 Secrets Manager `tavilyapikey`(`{"tavily_api_key": "..."}`)를 읽습니다. 키는 로그와 config.json에 남기지 않습니다. 시크릿을 바꾼 뒤에는 런타임을 재배포해야 반영됩니다.

## Layout

```text
tavily-search/
├── mcp_server_tavily.py   # MCP 서버
├── tavily_engine.py       # 키 로딩, 결과 포맷
├── installer.py / uninstaller.py
├── test_tavily_search.py  # 원격(SigV4) 스모크 테스트
├── Dockerfile / requirements.txt
└── config.json
```

## 배포 / 삭제 / 테스트

```bash
cd agent-runtime/runtime_mcp/iam_auth/tavily-search
python installer.py            # IAM → Docker/ECR(arm64) → AgentCore Runtime
python test_tavily_search.py   # 도구 목록 + 실제 검색 호출
python uninstaller.py --yes    # Runtime → ECR (공유 IAM은 유지)
```

배포 후 `mcp_url` / `tavily_search_mcp_url`이 config.json에 기록됩니다.
