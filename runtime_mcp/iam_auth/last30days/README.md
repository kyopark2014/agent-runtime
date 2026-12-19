# last30days MCP (Streamable HTTP)

last30days 멀티소스 리서치 엔진을 AgentCore Runtime(MCP, IAM SigV4)으로 배포합니다.  
로컬 Bash/`scripts/last30days.py` 호출 대신 MCP tools를 쓰고, SEP-2640 **Skills over MCP**로 워크플로 지침을 게시합니다.

패턴 참조: [`ob-note/MCP/use-vault`](../../../../ob-note/MCP/use-vault) (Skills 확장) · [`korea-weather`](../korea-weather) (iam_auth 배포).  
엔진 소스: [`agent-skills/.../skills/last30days/scripts`](../../../../agent-skills/application/skills/last30days/scripts) (없으면 agentic-work 사본).

## Skills over MCP

- 본문: [`skills/mylast30days/SKILL.md`](skills/mylast30days/SKILL.md)
- 구현: [`last30days_skills.py`](last30days_skills.py) — `Skills(Extension)` + `skills/list` · `skills/get` · `skill://…`
- 등록: `mcp_server_last30days.py` → `extensions=[skills]`

호스트(agentic-work 등)는 `server/discover`로 `io.modelcontextprotocol/skills`를 확인한 뒤 `skills/list`만 호출하고, 필요 시 `resources/read`로 SKILL.md를 lazy load합니다.

## Tools (스크립트 대체)

| Tool | 대체 대상 | 설명 |
|------|-----------|------|
| `research` | `python scripts/last30days.py <topic> --emit=compact` | 메인 리서치 |
| `doctor` | `… doctor --json` | 소스 헬스/복구 |
| `diagnose` | `… --diagnose` | 가용 소스 목록 |
| `preflight` | `… --preflight` | 읽기/쓰기/네트워크 요약 (실연구 없음) |

서버는 vendored `engine/last30days.py`를 subprocess로 실행합니다 (`--no-browser-cookies`, `--auto-resolve`).

## Layout

```text
last30days/
├── mcp_server_last30days.py   # MCP entry
├── last30days_engine.py       # engine subprocess wrapper
├── last30days_skills.py       # SEP-2640 Skills extension
├── skills/mylast30days/SKILL.md
├── engine/                    # vendored Python engine (sync_engine.py)
├── installer.py / uninstaller.py
├── sync_engine.py
├── Dockerfile
└── config.json
```

## Local

```bash
cd agent-runtime/runtime_mcp/iam_auth/last30days
python sync_engine.py          # refresh engine from agent-skills (optional)
pip install -r requirements.txt
python -m mcp_server_last30days
# → http://0.0.0.0:8000/mcp
```

선택 API 키는 환경변수로 주입할 수 있습니다 (`SCRAPECREATORS_API_KEY`, `X_BEARER_TOKEN`, …). 키 값은 로그에 남기지 않습니다.

- Reddit/TikTok/Instagram/YouTube 보강: 호스트가 `scrapecreatorsapikey`를 로드해 `SCRAPECREATORS_API_KEY` env로 두고, MCP 호출 시 `X-Amzn-Bedrock-AgentCore-Runtime-Custom-Scrapecreators-Api-Key` 헤더로 전달합니다. 서버는 그 값을 엔진 subprocess env에 넣습니다.
- X/Twitter: `MONID_API_KEY` ← secret `monidapikey` (`{"monid_api_key":"..."}`)
- 호스트 헤더가 없으면 Runtime env 또는 Secrets Manager `scrapecreatorsapikey`를 fallback으로 씁니다.

키가 있으면 `INCLUDE_SOURCES`를 호스트 스킬과 같게 채우고, AgentCore datacenter IP에서 막히는 public Reddit 대신 `LAST30DAYS_REDDIT_BACKEND=scrapecreators`를 기본으로 씁니다. MCP Runtime role에는 `monidapikey*`와 `scrapecreatorsapikey*` GetSecretValue가 필요합니다. `config.json`의 `runtime_env`에 키를 평문으로 넣지 마세요.

## AgentCore 배포 / 삭제

```bash
cd agent-runtime/runtime_mcp/iam_auth/last30days
python installer.py            # IAM → Docker/ECR(arm64) → AgentCore Runtime
python uninstaller.py --yes    # Runtime → ECR (공유 IAM은 유지)
# 공유 IAM까지 삭제(다른 iam_auth MCP에 영향): python uninstaller.py --yes --delete-iam
```

`config.json`의 `runtime_env`는 비밀이 아닌 튜닝 값만 넣습니다. API 키는 Secrets Manager를 사용합니다.

배포 후 `mcp_url` / `last30days_mcp_url`이 config에 기록됩니다. agentic-work `mcp.list`에는 `type: remote_mcp` + SigV4로 등록하면 됩니다.
