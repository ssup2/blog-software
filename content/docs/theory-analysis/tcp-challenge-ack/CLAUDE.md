# tcp-challenge-ack 문서 작업 컨텍스트

TCP Challenge ACK (RFC 5961)를 분석하는 문서. Blind In-Window 공격 배경, Segment 종류별(RST/SYN/ACK) Challenge ACK 동작,
Rate Limit과 CVE-2016-5696 Side Channel, 실무 관찰(Half-Open 재연결 지연, nstat Counter)을 다룬다.
TCP 상태 전이 자체는 tcp-connection-state 글이 담당.

## 문서 구성 및 상태

- **2026-12-09 이론 초안 작성** (사용자 요청, Claude 작성, 사용자 검토 전, frontmatter `draft: true`). **실측 없음** — Shell 블록 없음
  (창작 금지 컨벤션). Figure 미작성 (후보: RST/SYN/ACK 3종 처리 흐름도, Half-Open 재연결 Sequence Diagram).
  index.en.md는 초안 확정 전이라 미작성 (발행 시 함께 작성할 것).
- 1장 구성: 1. 개요(정의, RFC 5961, 정당한 상대만 재전송 가능) / 1.1 Blind In-Window 공격(off-path Source IP 위조,
  RFC 793 Window 수락 규칙의 문제, Blind Reset) / 1.2 동작(RST: RCV.NXT 일치 즉시 종료·in-window는 Challenge ACK,
  SYN: 무조건 Challenge ACK 후 유지·정당한 재시작은 RST 응답으로 해소, ACK: 허용 범위 밖 Challenge ACK) /
  1.3 Rate Limit과 CVE-2016-5696(전역 Counter Side Channel, Linux 4.7 완화) / 1.4 실무 관찰(Half-Open + 같은 4-tuple SYN →
  Challenge ACK → Client RST → SYN 재전송 지연, nstat Counter) / 2. 참조.

## 사실 검증 필요 목록 (2026-12-09 Claude 지식 기반, 웹 재확인 전)

- RFC 5961 규칙 세부 — RST: seq == RCV.NXT 즉시 수락 / in-window는 Challenge ACK, SYN: Challenge ACK 후 drop,
  ACK 허용 범위 `[SND.UNA - MAX.SND.WND, SND.NXT]` — RFC 원문 재확인 권장 (특히 ACK 범위 식과 MAX.SND.WND 정의).
- `tcp_challenge_ack_limit` 기본값 변천 — 과거 100/s, CVE-2016-5696 이후 1000/s 상향 + Counter 무작위화(Linux 4.7,
  commit 75ff39ccc1bd "tcp: make challenge acks less predictable"). **최신 Kernel에서 전역 Counter가 per-net/소켓 단위로
  변경되었는지와 현재 기본값은 미확인** — 본문은 "Linux 4.7에서 완화" 까지만 서술했으나 재확인 필요.
- CVE-2016-5696 공격 논문 — USENIX Security 2016 "Off-Path TCP Exploits: Global Rate Limit Considered Dangerous"
  (Cao et al., UC Riverside). 참조 URL 패턴 재확인 권장.
- nstat Counter 이름 — `TcpExtTCPChallengeACK`, `TcpExtTCPSYNChallenge`. Kernel 소스(net/ipv4/proc.c) 재확인 권장.
- Half-Open 시나리오의 Client RST 동작 — Challenge ACK의 ack 값과 Client SYN의 seq 불일치 시 RST 전송은 RFC 793 RESET
  생성 규칙 기반. 실측으로 확인 권장.

## Test 계획 (미수행)

- 실측 후보 (로컬 Linux VM 2대 또는 netns로 재현 가능):
  ① scapy로 ESTABLISHED Connection에 in-window지만 RCV.NXT와 다른 seq의 위조 RST 주입 → Connection 유지와
  Challenge ACK 전송을 tcpdump로 확인, `nstat`의 TCPChallengeACK 증가 확인
  ② ESTABLISHED 상태에서 위조 SYN 주입 → Challenge ACK 응답과 Connection 유지 확인 (TCPSYNChallenge Counter)
  ③ Half-Open 재현: Server만 Connection 유지(Client를 iptables DROP 상태로 강제 종료) 후 같은 Source Port로 재연결 →
  SYN에 대한 Challenge ACK, Client RST, SYN 재전송 지연을 tcpdump로 캡처
  ④ `tcp_challenge_ack_limit`을 낮춘 후 한도 초과 시 Challenge ACK 미전송 확인.
- 실측 완료 시 본문에 [Shell N] 실측 발췌 추가하고 재현 스크립트(scapy)를 글 폴더에 남길 것 (repo 컨벤션).

## 폴더 구조

- `index.md` — 문서 본문 (ko 초안).
