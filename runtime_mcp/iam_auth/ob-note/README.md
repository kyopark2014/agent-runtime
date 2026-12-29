# ob-note MCP (Streamable HTTP, IAM SigV4)

`ob-note/MCP/use-vault`와 같은 vault 도구, MCP App, Skills over MCP를 IAM 인증 AgentCore Runtime으로 제공합니다. JWT 없이 Cursor 같은 로컬 클라이언트에서 사용할 수 있습니다.

## Tools

| 구분 | Tool |
|------|------|
| 조회 | `vault_health`, `vault_tree`, `vault_list`, `vault_read`, `vault_search`, `vault_graph`, `vault_backlinks` |
| 쓰기 | `vault_write`, `vault_append`, `vault_str_replace`, `vault_upload`, `vault_mkdir`, `vault_rename`, `vault_delete`, `vault_rebuild` |
| 뷰어 전용 | `vault_render`, `vault_asset` |

`actor_id`는 생략합니다. `vault_write`는 기존 노트를 통째로 덮어씁니다.

## 인증 구조

```text
Cursor → mcp-proxy-for-aws ──SigV4──▶ AgentCore Runtime ob_note
                                         │ KMS로 서명한 5분짜리 토큰
                                         ▼
                               ob-note API (VaultService)
```

- **호출 제한**: runtime 리소스 정책이 `config.json`의 `allowed_principals`(기본값은 설치한 IAM 사용자)만 호출을 허용하고 나머지는 명시적으로 거부합니다.
- **서명 키**: KMS 키 `alias/agent-runtime-ob-note-mcp`(ECC P-256)는 전용 실행 역할만 서명할 수 있습니다. 이 역할은 `ob_note` runtime만 맡을 수 있습니다.
- **서버 검증**: `ob-note/application/mcp_service_auth.py`가 공개키로 토큰을 검증하고, `ob-note/config.json`의 `mcp_service_auth.user_id` 한 계정으로만 인증합니다. 위 도구가 쓰는 15개 API 경로에서만 유효합니다.
- 같은 IAM 자격 증명으로 이 컴퓨터에서 실행되는 다른 프로그램도 이 runtime을 호출할 수 있습니다.

기본 계정은 `kyopark2014@gmail.com`입니다. 바꾸려면 `config.json`의 `vault_user_id`를 수정합니다.

## 배포 / 삭제 / 테스트

```bash
cd agent-runtime/runtime_mcp/iam_auth/ob-note
python -m pytest test_ob_note_auth.py   # 단위 테스트
python installer.py --register-cursor   # KMS → IAM → ECR → Runtime → 워크스페이스 .cursor/mcp.json
python test_mcp_remote.py               # 읽기 전용 원격 테스트
python uninstaller.py                   # 리소스 삭제 (노트는 유지)
```

installer가 `mcp_service_auth in .../ob-note/config.json`을 갱신했다고 알리면 ob-note를 재배포해야 합니다(`cd ob-note && python installer.py --skip-use-vault`). 접근을 즉시 끊으려면 `uninstaller.py`로 KMS 키와 역할을 제거합니다.

수동 등록 예시:

```json
"ob-note": {
  "type": "stdio",
  "command": "uvx",
  "args": ["mcp-proxy-for-aws@latest", "<mcp_url>", "--service", "bedrock-agentcore", "--region", "us-west-2", "--profile", "default"]
}
```

`mcp_server_ob_note.py`, `vault_client.py`, `vault_apps.py`, `vault_skills.py`, `ui/`, `skills/`는 use-vault에서 복사해 수정한 독립 사본입니다. use-vault 변경 사항은 자동으로 반영되지 않습니다.
