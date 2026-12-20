# tcp-user-timeout 문서 작업 컨텍스트

TCP User Timeout (`TCP_USER_TIMEOUT` Socket Option)을 분석하는 문서. 재전송 기반 기본 장애 감지의 한계,
User Timeout의 동작, TCP Keepalive와의 관계(상호 보완 + Keepalive 실패 판단 재정의), 이용 사례(gRPC, HAProxy)를 다룬다.
TCP Keepalive 자체는 tcp-connection-state 글의 ESTABLISHED 절이 담당하므로 이 글에서는 비교 관점만 서술.

## 문서 구성 및 상태

- **2026-12-09 이론 초안 작성** (사용자 요청, Claude 작성, 사용자 검토 전, frontmatter `draft: true`). **실측 없음** — Shell 블록 없음
  (창작 금지 컨벤션). [File 1] setsockopt 예제는 코드 예시라 포함. Figure 미작성. index.en.md는 초안 확정 전이라 미작성
  (발행 시 함께 작성할 것).
- 1장 구성: 1. 개요(정의, RFC 5482, Linux 2.6.37, ETIMEDOUT) / 1.1 Retransmission 기반 장애 감지(tcp_retries2 15회 ≈ 924초,
  send() Buffer 성공 반환 문제) / 1.2 동작(재전송 Timer 만료 시점의 경과 시간 판단, 0 = 기본 동작, Synchronized 상태 한정,
  UTO Option 미구현) / 1.3 TCP Keepalive와의 관계(대비 개조식, 함께 설정 시 Keepalive 실패 판단 재정의, 병행 권장) /
  1.4 이용 사례(gRPC, HAProxy tcp-ut, 짧은 값 주의) / 2. 참조.

## 사실 검증 필요 목록 (2026-12-09 Claude 지식 기반, 웹 재확인 전)

- Linux 2.6.37 도입 (kernel commit dca43c75e7e5 "tcp: Add TCP_USER_TIMEOUT socket option") — 확신 높음.
- tcp_retries2 기본 15회 ≈ 924.6초 — ip-sysctl.txt의 "hypothetical timeout" 문구 기준. RTO 최대 120초(TCP_RTO_MAX).
- Synchronized 상태에서만 유효 (SYN-SENT 미적용) — man tcp(7) 문구 기반. connect() Timeout에 영향 없음.
- Keepalive 병용 시 User Timeout이 실패 판단 재정의 — man tcp(7) "will override keepalive to determine when to close".
- UTO Option(광고) Linux 미구현 — 확신 높음, 재확인 권장.
- gRPC가 Keepalive Timeout으로 TCP_USER_TIMEOUT 설정 — gRPC core 동작(v1.17경 도입). 문서/소스 재확인 권장.
- HAProxy `tcp-ut` (bind/server 옵션) — 확신 높음.
- Zero Window Probe 상태에도 User Timeout이 적용되는지(Cloudflare 글 사례)는 미확인이라 본문 미기재.
- 판단 시점이 재전송 Timer 만료 시점이라 실제 종료가 설정값보다 늦을 수 있음 — kernel retransmits_timed_out() 동작 기반, 소스 재확인 권장.

## Test 계획 (미수행)

- 실측 후보: ① iptables로 상대 방향 Packet DROP(Blackhole) 후 `ss -to`로 재전송 횟수와 timer 관찰, 기본 동작의 종료 시간 측정
  ② `TCP_USER_TIMEOUT` 설정 후 같은 시나리오에서 설정값 근처 종료와 `ETIMEDOUT` 확인 ③ `SO_KEEPALIVE` + `TCP_USER_TIMEOUT`
  병용 시 Probe 횟수 무시 확인. Python/C 간단 Client-Server로 재현 가능, 로컬 Linux VM이면 충분.
- 실측 완료 시 본문에 [Shell N] 실측 발췌 추가하고 재현 스크립트를 글 폴더에 남길 것 (repo 컨벤션).

## 폴더 구조

- `index.md` — 문서 본문 (ko 초안).
