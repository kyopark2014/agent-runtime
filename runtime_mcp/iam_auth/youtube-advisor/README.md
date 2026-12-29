# youtube-advisor MCP (Streamable HTTP)

YouTube 자막 조회·스크립트 생성을 AgentCore Runtime(MCP, IAM SigV4)으로 배포합니다.  
로컬 Bash/`scripts/get_transcript.py` 호출 대신 MCP tools를 쓰고, SEP-2640 **Skills over MCP**로 워크플로 지침을 게시합니다.  
채팅 호스트가 MCP Apps를 지원하면 스크립트 뷰어 UI가 함께 렌더됩니다.

패턴 참조: [`korea-weather`](../korea-weather) (Skills over MCP + MCP Apps + iam_auth 배포).  
엔진 소스: [`agent-skills/.../skills/youtube-advisor/scripts/get_transcript.py`](../../../../agent-skills/application/skills/youtube-advisor/scripts/get_transcript.py).

## Skills over MCP

- 본문: [`skills/my-youtube-advisor/SKILL.md`](skills/my-youtube-advisor/SKILL.md)
- 구현: [`youtube_advisor_skills.py`](youtube_advisor_skills.py) — `Skills(Extension)` + `skills/list` · `skills/get` · `skill://…`
- 등록: `mcp_server_youtube_advisor.py` → `extensions=[apps, skills]`

호스트(agent-skills 등)는 `server/discover`로 `io.modelcontextprotocol/skills`를 확인한 뒤 `skills/list`만 호출하고, 필요 시 `resources/read`로 SKILL.md를 lazy load합니다.

## MCP Apps

- UI: `ui://youtube-advisor/transcript.html`
- 스크립트 뷰어는 `get_transcript` 첫 결과에만 붙습니다. `show_translation_blocks`와 `render_transcript`는 뷰어를 다시 띄우지 않습니다.
- **호스트 측 필수:** MCP Apps 뷰어와 별도로, 완성된 `markdown`을 `write_file` → `upload_file_to_s3`로 `.md` 파일을 명시 생성·첨부하고 답변에 스크립트 링크를 넣어야 합니다. 뷰어만으로 첨부를 대체하지 마세요.

## Tools (스크립트 대체)

| Tool | 대체 대상 | 설명 |
|------|-----------|------|
| `get_transcript` | `python scripts/get_transcript.py URL --md …` | 자막·메타·블록 조회 |
| `show_translation_blocks` | `… --show blocks.json --range 0-39` | 번역용 원문 구간 |
| `render_transcript` | `… --render … --translations …` | 빠진 영어·한국어 번역 적용 후 Markdown 완성 |

## Layout

```text
youtube-advisor/
├── mcp_server_youtube_advisor.py
├── youtube_advisor_engine.py
├── youtube_advisor_skills.py
├── youtube_advisor_ui.py
├── skills/my-youtube-advisor/SKILL.md
├── installer.py / uninstaller.py
├── Dockerfile
└── config.json
```

## Local

```bash
cd agent-runtime/runtime_mcp/iam_auth/youtube-advisor
pip install -r requirements.txt
python -m mcp_server_youtube_advisor
# → http://0.0.0.0:8000/mcp
python test_youtube_advisor.py --local
```

자막은 한국어와 영어 트랙을 모두 가져옵니다. 클라우드 IP에서 YouTube가 막히면 `YT_PROXY_URL` / `WEBSHARE_PROXY_USERNAME`+`PASSWORD` 또는 `SUPADATA_API_KEY`를 환경변수로 넣습니다. 프로세스 env가 비어 있으면 Secrets Manager `ytproxyurl` / `webshareproxy` / `supadataapikey`를 읽습니다. 키 값은 로그에 남기지 않습니다.

### Supadata 키 여러 개 (순차 사용 + 한도 초과 시 전환)

Supadata 월 한도가 있으므로 키를 여러 개 등록할 수 있습니다. 등록한 순서대로 첫 키를 쓰고, HTTP 402/429 응답이 오면 같은 요청을 다음 키로 재시도합니다. 소진된 키는 프로세스가 살아 있는 동안 건너뛰며, 모든 키가 소진되면 Supadata 경로가 실패로 기록됩니다.

```bash
aws secretsmanager put-secret-value --secret-id supadataapikey --region us-west-2 \
  --secret-string '{"keys":["sd_...","sd_...","sd_..."]}'
```

환경변수는 쉼표 구분(`SUPADATA_API_KEY=sd_a,sd_b`)이며 환경변수가 Secrets Manager보다 우선합니다. 기존 단일 키 형식(`supadata_api_key` 필드 또는 일반 문자열)도 그대로 동작합니다. 시크릿을 바꾼 뒤에는 런타임을 재배포하거나 재시작해야 반영됩니다.

## AgentCore 배포 / 삭제

```bash
cd agent-runtime/runtime_mcp/iam_auth/youtube-advisor
python installer.py            # IAM → Docker/ECR(arm64) → AgentCore Runtime
python uninstaller.py --yes    # Runtime → ECR (공유 IAM은 유지)
```

배포 후 `mcp_url` / `youtube_advisor_mcp_url`이 config에 기록됩니다.
