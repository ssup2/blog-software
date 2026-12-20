# bearer-token-proof-of-possession 문서 작업 컨텍스트

Bearer Token과 대립 개념인 Proof-of-Possession Token(Sender-Constrained / Holder-of-Key)을 비교 분석하는 문서.
"신원 주장(토큰 Claim)과 소유 증명(Key)의 분리"를 축으로 서술.

## 문서 구성 및 상태

- **2026-12-11 이론 초안 작성** (사용자 요청 — 대화에서 Bearer/PoP, Key의 의미 논의 후 초안화. Claude 작성, 사용자 검토 전,
  frontmatter `draft: true`). **실측 없음** — [Text 1~2]는 RFC의 요청 형식 예시(서명 값은 축약 placeholder), Shell 블록 없음.
  Figure 미작성. index.en.md는 초안 확정 전이라 미작성 (발행 시 함께 작성할 것).
- 1장 구성: 1. 개요(Bearer = 소지자가 곧 권한자, PoP = Key 바인딩 + 소유 증명) / 1.1 Bearer Token([Text 1] RFC 6750 형식,
  단순함의 가치, 현금 비유, 운영 전제 — TLS, 짧은 수명, 로그 노출 주의) / 1.2 신원 주장과 소유 증명(두 질문의 분리, 여권-사진 비유)
  / 1.3 PoP Token(cnf Claim, 구현 3종 개조식 — mTLS-Bound RFC 8705, DPoP RFC 9449 [Text 2], 요청 서명 SigV4) /
  1.4 선택 기준([Table 1] 비교, RFC 9700 권고와 현실의 Bearer 우세) / 2. 참조.

## 사실 검증 필요 목록 (2026-12-11 Claude 지식 기반, 웹 재확인 전)

- RFC 번호: 6750(Bearer), 8705(mTLS-Bound), 9449(DPoP) — 확신 높음. **9700(OAuth 2.0 Security BCP, 2025-01 발행)** — 번호 재확인 권장.
- RFC 8705의 `cnf` Claim에 인증서 지문 기록 — 필드 이름은 `cnf.x5t#S256` (본문에는 "인증서의 지문"으로만 서술).
- DPoP Proof JWT 내용: htm(Method), htu(URI), iat(시각) + 토큰 바인딩은 `cnf.jkt`(공개키 thumbprint) — 본문은 풀어서 서술.
  "다른 요청으로의 재사용 차단"은 htm/htu 포함에 근거.
- DPoP의 Authorization scheme이 `DPoP`(Bearer 아님)인 것 — RFC 9449 기준, [Text 2]에 반영.
- Kubernetes ServiceAccount Token = Bearer — 확실 (TokenRequest JWT를 Authorization: Bearer로 전달).
- SigV4 참조 URL 경로(reference_sigv.html) — 재확인 권장 (AWS 문서 URL 변동 잦음).

## 폴더 구조

- `index.md` — 문서 본문 (ko 초안).
