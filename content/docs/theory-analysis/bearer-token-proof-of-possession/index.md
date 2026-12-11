---
title: Bearer Token, Proof-of-Possession Token
draft: true
---

## 1. Bearer Token, Proof-of-Possession Token

**Bearer Token**은 소지자 (Bearer) 가 곧 권한자인 토큰이다. 서버는 토큰을 제시한 주체가 누구인지 따지지 않고 토큰 자체의 유효성만 검증하기 때문에, 토큰을 가진 쪽은 누구든 토큰에 담긴 권한을 행사할 수 있다. 이와 대립되는 **Proof-of-Possession Token** (PoP Token) 은 토큰을 특정 Key에 묶어 두고, 토큰을 제시할 때마다 그 Key의 소유를 증명하도록 요구하는 토큰이다. 토큰만 탈취해서는 Key가 없기 때문에 이용할 수 없으며, Sender-Constrained Token 또는 Holder-of-Key Token이라고도 부른다.

### 1.1. Bearer Token

```text {caption="[Text 1] Bearer Token을 이용하는 HTTP 요청"}
GET /api/resource HTTP/1.1
Host: api.example.com
Authorization: Bearer eyJhbGciOiJSUzI1NiIs...
```

[Text 1]은 RFC 6750이 정의하는 Bearer Token 요청 형식을 나타내고 있다. 서버는 `Authorization` Header의 토큰에 대해서 서명, 만료 시각, 권한 범위 같은 토큰 자체의 속성만 검증하며, 요청을 보낸 주체에 대한 추가 확인은 수행하지 않는다. OAuth 2.0의 Access Token, Kubernetes의 ServiceAccount Token, 대부분의 API Key가 Bearer Token에 해당한다.

Bearer Token이 널리 이용되는 이유는 단순함에 있다. Client는 어떤 언어나 환경이든 Header 하나만 붙이면 되고, 서버는 토큰 검증만으로 Stateless하게 요청을 처리할 수 있다. 대신 소지가 곧 권한이기 때문에 현금처럼 탈취되면 그대로 악용된다. 네트워크 도청, 로그 유출, Client 저장소 침해 등 어떤 경로로든 토큰이 노출되면 공격자는 정당한 사용자와 구별되지 않는다.

이러한 특성 때문에 Bearer Token의 안전성은 토큰 자체가 아니라 운영 전제에 의존한다. 전송 구간은 TLS로 보호해야 하고, 토큰의 수명은 짧게 유지하면서 Refresh Token으로 갱신해야 하며, 토큰이 URL이나 로그에 남지 않도록 관리해야 한다.

### 1.2. 신원 주장과 소유 증명

토큰 기반 인증에서 서버가 확인해야 하는 질문은 두 가지로 나뉜다.

* **신원 주장** : "요청자가 누구이고 무엇을 할 수 있는가"에 대한 답이다. 토큰 안의 Claim (사용자 ID, 권한 범위 등) 이 담고 있으며, Bearer Token과 PoP Token 모두 이 부분은 동일하다.
* **소유 증명** : "토큰을 제시한 주체가 토큰을 발급받은 당사자와 동일한가"에 대한 답이다. Bearer Token은 이 질문을 확인하지 않고 소지 자체를 증명으로 간주하며, PoP Token은 Key 소유 증명으로 이 공백을 메운다.

여권에 비유하면 토큰의 Claim은 여권의 기재 내용이고, 소유 증명은 사진 대조이다. 사진 대조가 여권 주인이 누구인지를 새로 말해주지는 않지만, 여권을 내민 사람이 기재 내용의 당사자인지를 확인한다. Bearer Token은 사진이 없는 여권과 같아서 주운 사람도 그대로 이용할 수 있다.

### 1.3. Proof-of-Possession Token

PoP Token은 발급 시점에 토큰을 Client의 공개키에 바인딩하고, 이용 시점에 대응하는 개인키의 소유 증명을 함께 요구한다. 토큰 안에 바인딩된 Key 정보가 `cnf` (Confirmation) Claim으로 담기며, 서버는 토큰 검증에 더해서 소유 증명이 `cnf`의 Key와 일치하는지 확인한다. 대표적인 구현은 다음과 같다.

* **mTLS Certificate-Bound Access Token** (RFC 8705) : 토큰 발급 시 Client 인증서의 지문을 `cnf` Claim에 기록하고, 이후 같은 인증서로 수립된 mTLS 연결에서 제시된 경우에만 토큰을 인정한다. 소유 증명을 TLS Handshake가 대신하기 때문에 App 계층의 추가 서명이 필요 없다.
* **DPoP** (RFC 9449) : Client가 요청마다 자신의 개인키로 서명한 DPoP Proof JWT를 별도 Header로 동봉하는 OAuth 2.0 확장이다. Proof에는 요청의 HTTP Method, URI, 시각이 담겨 있어 다른 요청으로의 재사용도 차단되며, mTLS를 이용할 수 없는 환경에서 App 계층만으로 소유 증명을 구현할 수 있다.
* **요청 서명** : AWS Signature V4처럼 Secret을 전송하지 않고 요청 내용 전체를 서명해서 보내는 방식이다. 토큰 바인딩 규격은 아니지만, 네트워크에서 가로채도 재사용할 비밀이 없다는 점에서 같은 축의 설계이다.

```text {caption="[Text 2] DPoP를 이용하는 HTTP 요청"}
GET /api/resource HTTP/1.1
Host: api.example.com
Authorization: DPoP eyJhbGciOiJFUzI1NiIs...
DPoP: eyJ0eXAiOiJkcG9wK2p3dCIs...
```

[Text 2]는 DPoP 요청의 형식을 나타내고 있다. `Authorization` Header의 Access Token에 더해서 `DPoP` Header의 Proof JWT가 함께 전달되며, 서버는 Proof의 서명을 토큰의 `cnf` Claim에 담긴 공개키로 검증한다. 공격자가 Access Token을 탈취해도 Proof를 만들 개인키가 없기 때문에 토큰을 이용할 수 없다.

### 1.4. 선택 기준

{{< table caption="[Table 1] Bearer Token과 PoP Token 비교" >}}
| | Bearer Token | PoP Token |
|---|---|---|
| 검증 대상 | 토큰 자체 | 토큰 + Key 소유 증명 |
| 토큰 탈취 시 | 즉시 악용 가능 | Key가 없으면 이용 불가 |
| Client 요구사항 | Header 하나 | Key 관리, 서명 또는 mTLS |
| 대표 예 | OAuth 2.0 Access Token, API Key | mTLS-Bound Token, DPoP |
{{< /table >}}

[Table 1]은 두 방식의 차이를 나타내고 있다. OAuth 2.0 Security Best Current Practice (RFC 9700) 는 높은 보안이 필요한 환경에서 Sender-Constrained Token의 이용을 권고하지만, 모든 Client에 Key 관리와 서명 구현을 요구하는 비용이 있기 때문에 생태계 대부분은 여전히 Bearer Token 위에서 동작한다. 실무에서는 토큰 수명 단축과 TLS 강제 같은 운영 통제로 Bearer Token의 위험을 줄이는 것이 먼저이고, 금융 API처럼 탈취 내성 자체가 요구사항인 영역에서 PoP Token이 선택된다.

## 2. 참조

* RFC 6750 Bearer Token Usage : [https://datatracker.ietf.org/doc/html/rfc6750](https://datatracker.ietf.org/doc/html/rfc6750)
* RFC 8705 OAuth 2.0 Mutual-TLS Client Authentication and Certificate-Bound Access Tokens : [https://datatracker.ietf.org/doc/html/rfc8705](https://datatracker.ietf.org/doc/html/rfc8705)
* RFC 9449 OAuth 2.0 Demonstrating Proof of Possession (DPoP) : [https://datatracker.ietf.org/doc/html/rfc9449](https://datatracker.ietf.org/doc/html/rfc9449)
* RFC 9700 Best Current Practice for OAuth 2.0 Security : [https://datatracker.ietf.org/doc/html/rfc9700](https://datatracker.ietf.org/doc/html/rfc9700)
* AWS Signature Version 4 : [https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_sigv.html](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_sigv.html)
