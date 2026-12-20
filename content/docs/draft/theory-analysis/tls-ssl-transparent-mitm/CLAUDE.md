# tls-ssl-transparent-mitm 문서 작업 컨텍스트

TLS, SSL Transparent MITM의 동작 원리(TLS Session 분리, 동적 인증서 발급, 네트워크 계층 Redirect)를 분석하는 문서.
programming/python-opensandbox-sdk 문서의 Credential Vault 섹션에서 언급한 "Transparent MITM"의 배경 글.
tls-ssl / tls-sni / tls-alpn / tls-ssl-certificate / proxy-server 문서와 같은 시리즈.

## 문서 구성 및 상태

- **2026-12-02 이론 초안 작성** (Claude 작성, 사용자 검토 전, frontmatter `draft: true`). **실측 없음** — Shell 블록 없음.
  index.en.md는 초안 확정 전이라 미작성.
- 장 구성: 1. SSL/TLS MITM(Session 분리, 동적 인증서 발급, CA 신뢰 전제) / 2. Explicit vs Transparent Proxy /
  3. Transparent MITM 동작 과정(Figure 2, 7단계) / 4. 한계(Certificate Pinning, mTLS, ECH) /
  5. 활용 사례(보안 장비, 디버깅 도구, Sandbox Egress) / 6. 참조.
- **사실 검증 필요 목록** (기억 기반 초안):
  - `SO_ORIGINAL_DST`는 iptables REDIRECT(NAT) 기반일 때의 방식 — TPROXY 방식은 NAT 없이 동작하여
    `IP_TRANSPARENT` + `getsockname()`으로 원래 목적지를 얻음. 본문은 REDIRECT 중심으로 단순화하여 서술함.
  - mitmproxy의 upstream cert 모방 동작(실제 Server 인증서의 CN/SAN을 복제하여 재서명) 세부 확인.
  - ECH 설명: SNI를 포함한 ClientHelloInner 전체를 암호화하는 구조 — "SNI Field를 암호화"는 단순화된 표현.
  - mTLS 한계 서술: Proxy가 자체 Client 인증서를 갖고 있으면 통과 가능한 경우(기업 환경에서 Proxy에 인증서 배포)도
    있음 — 일반론으로 "통과할 수 없다"고 서술함, 보강 여부 검토.
- Figure 1~2 (tls-mitm-session.png, tls-transparent-mitm-flow.png)는 2026-12-02에 matplotlib로 생성한 **초안** —
  사용자가 pptx 스타일로 다시 그릴 예정 (파일명 유지한 채 교체). images/images.pptx는 아직 없음.
  생성 스크립트는 /tmp/draw_mitm_figures.py (휘발성, repo 미포함).

## Test 계획 (미수행)

- mitmproxy transparent mode로 실측 가능: pf/iptables Redirect 설정, CA 설치 전/후 curl 동작 비교,
  가짜 인증서의 Issuer 확인(`openssl s_client`), Certificate Pinning 실패 재현 등.
- 실측 완료 시 본문에 [Shell N] 블록을 실측 발췌로 추가할 것 (repo 컨벤션).

## 폴더 구조

- `index.md` — 문서 본문 (ko 초안).
- `images/` — matplotlib 초안 Figure 2종.
