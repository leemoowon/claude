# scripts

작업공간 전체에서 쓰는 유틸 스크립트 모음.

## claude-token-usage.py

Claude Code CLI 의 로컬 대화 기록(`~/.claude/projects/**/*.jsonl`)을 읽어
**월별 토큰 사용량 추이**를 집계한다. 외부 의존성 없음(Python 3 표준 라이브러리만 사용).

```bash
python3 scripts/claude-token-usage.py            # 올해 월별 추이 (표 + 막대그래프)
python3 scripts/claude-token-usage.py --year 2025
python3 scripts/claude-token-usage.py --all       # 전체 기간
python3 scripts/claude-token-usage.py --by-model  # 모델별 분리
python3 scripts/claude-token-usage.py --json      # JSON 출력
python3 scripts/claude-token-usage.py --dir /path/to/projects
```

집계 항목: `input` / `output` / `cache_w`(cache write) / `cache_r`(cache read) 토큰과 메시지 수.

> ⚠️ **Claude Code on the web(원격 환경)에서는 의미 있는 결과가 안 나온다.**
> 원격 컨테이너는 세션마다 새로 생성되어 과거 기록이 없고 현재 세션 하나만 존재한다.
> 누적 기록이 쌓여 있는 **본인 로컬 PC** 에서 실행해야 실제 월별 추이를 볼 수 있다.
>
> 구독(Pro/Max) 사용량은 claude.ai → Settings → Usage, API 사용량은
> console.anthropic.com → Usage 에서도 확인할 수 있다.
