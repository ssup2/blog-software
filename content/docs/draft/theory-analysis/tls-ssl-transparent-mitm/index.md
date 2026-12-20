---
title: TLS, SSL Transparent MITM
draft: true
---

SSL/TLS 트래픽을 Client 설정 없이 중간에서 복호화하고 조작하는 Transparent MITM (Man-in-the-Middle) 기법을 분석한다.

## 1. SSL/TLS MITM

**MITM** (Man-in-the-Middle)은 Client와 Server의 통신 경로 중간에 위치하여 양쪽의 Traffic을 가로채고 열람하거나 조작하는 기법을 의미한다. SSL/TLS는 Server 인증서 검증을 통해서 MITM을 방지하도록 설계되어 있다. Client는 Handshake 과정에서 받은 Server 인증서가 신뢰하는 CA (Certificate Authority)로부터 서명되었는지 검증하기 때문에, 중간자가 Traffic을 가로채더라도 올바른 인증서를 제시하지 못하면 Client가 연결을 거부한다.

{{< figure caption="[Figure 1] SSL/TLS MITM Proxy의 TLS Session 분리" src="images/tls-mitm-session.png" width="900px" >}}

따라서 SSL/TLS MITM Proxy는 하나의 TLS Session을 중간에서 훔쳐보는 방식이 아니라, [Figure 1]처럼 **TLS Session을 두 개로 분리**하는 방식으로 동작한다. Proxy는 Client와의 TLS Session에서는 Server 역할을 수행하고, 실제 Server와의 TLS Session에서는 Client 역할을 수행한다. 두 Session 모두 Proxy가 종단이기 때문에 Proxy는 두 Session 사이에서 평문 Traffic을 열람하거나 조작할 수 있다.

Client와의 TLS Session을 맺기 위해서 Proxy는 실제 Server의 인증서를 모방한 **가짜 인증서를 동적으로 발급**한다. Proxy는 Client Hello Message의 SNI (Server Name Indication) 또는 실제 Server 인증서의 CN/SAN을 통해 대상 Domain을 파악하고, 해당 Domain의 인증서를 자신의 CA Private Key로 서명하여 Client에게 제시한다. 발급된 인증서는 일반적으로 Caching되어 동일 Domain의 이후 연결에 재사용된다.

이 방식이 성립하려면 **Proxy의 CA 인증서가 Client의 신뢰 저장소에 설치**되어 있어야 한다. Client가 Proxy의 CA를 신뢰하지 않으면 가짜 인증서의 서명 검증이 실패하여 연결이 거부된다. 즉 SSL/TLS MITM은 Client 환경을 제어할 수 있는 주체(기업 보안 관리자, Sandbox 운영자, 개발자 본인)만 수행할 수 있는 기법이다.

## 2. Explicit Proxy vs Transparent Proxy

MITM Proxy가 Traffic을 가로채는 방식은 Client가 Proxy의 존재를 알고 있는지에 따라서 Explicit 방식과 Transparent 방식으로 분류된다.

* **Explicit Proxy** : Client에 Proxy의 주소를 명시적으로 설정하는 방식이다. `HTTP_PROXY` 환경변수, Browser Proxy 설정, PAC (Proxy Auto-Config) 파일 등을 이용하며, HTTPS Traffic은 `HTTP CONNECT` Method로 Proxy에게 Tunnel 생성을 요청한다. Client는 Proxy의 존재와 대상 Server의 주소를 모두 알고 통신한다.
* **Transparent Proxy** : Client 설정 없이 **네트워크 경로에서 Traffic을 Proxy로 우회**시키는 방식이다. Client는 자신이 실제 Server와 직접 통신한다고 인식하며, Proxy의 존재를 알 수 없다. Traffic 우회는 iptables/nftables의 REDIRECT/TPROXY Target, Routing 조작, ARP Spoofing 등 네트워크 계층에서 이루어진다.

Transparent 방식에서는 Client가 Proxy에게 대상 Server의 주소를 알려주지 않기 때문에, Proxy가 직접 대상 Server를 식별해야 한다. Proxy는 Linux의 `SO_ORIGINAL_DST` Socket Option으로 Redirect되기 전의 원래 목적지 IP와 Port를 얻고, Client Hello Message의 SNI로 대상 Domain을 얻는다.

## 3. Transparent MITM 동작 과정

{{< figure caption="[Figure 2] Transparent MITM 동작 과정" src="images/tls-transparent-mitm-flow.png" width="900px" >}}

[Figure 2]는 iptables Redirect 기반 Transparent MITM의 동작 과정을 나타내고 있다.

* 1 : Client는 실제 Server의 IP로 TCP 연결을 시도한다. Client는 Proxy의 존재를 모르기 때문에 일반적인 HTTPS 요청과 동일하게 동작한다.
* 2 : 네트워크 경로의 iptables/nftables Rule이 해당 Packet을 Proxy의 Listen Port로 Redirect한다. Client가 보낸 Packet의 목적지가 Proxy로 변경되지만 Client는 이를 인지하지 못한다.
* 3 : Proxy는 `SO_ORIGINAL_DST`를 통해서 Redirect되기 전의 원래 목적지(실제 Server의 IP, Port)를 얻는다.
* 4 : Proxy는 Client Hello Message를 수신하고 SNI Field에서 대상 Domain을 확인한다.
* 5 : Proxy는 원래 목적지의 실제 Server와 TLS Handshake를 수행하고 Server의 인증서를 검증한다. 이 Session에서 Proxy는 Client 역할을 수행한다.
* 6 : Proxy는 실제 Server의 인증서를 모방한 가짜 인증서를 자신의 CA로 서명하여 발급하고, 이 인증서로 Client와 TLS Handshake를 수행한다. 이 Session에서 Proxy는 Server 역할을 수행한다.
* 7 : 두 TLS Session이 수립된 이후 Proxy는 Client의 요청을 복호화하여 열람하거나 조작한 뒤, 실제 Server와의 Session으로 재암호화하여 전달한다. Server의 응답도 동일한 방식으로 Client에게 전달된다.

## 4. 한계

Transparent MITM은 Client가 Proxy의 CA를 신뢰한다는 전제 위에서 동작하기 때문에, 이 전제를 강화하거나 우회를 차단하는 기법 앞에서는 동작하지 않는다.

* **Certificate Pinning** : Client가 신뢰 저장소의 CA 검증 대신 특정 인증서 또는 Public Key의 Hash를 Code에 고정하여 검증하는 기법이다. Proxy가 발급한 가짜 인증서는 고정된 Hash와 일치하지 않기 때문에 연결이 거부된다. Mobile App에서 주로 이용된다.
* **mTLS** (Mutual TLS) : Server가 Client 인증서를 요구하는 경우, Proxy는 Client의 Private Key를 갖고 있지 않기 때문에 Client를 대신하여 Client 인증서 검증을 통과할 수 없다.
* **ECH** (Encrypted Client Hello) : Client Hello의 SNI Field를 암호화하는 TLS 확장이다. ECH가 적용되면 Proxy는 SNI로 대상 Domain을 식별할 수 없으며, 원래 목적지 IP에만 의존해야 한다.

## 5. 활용 사례

Transparent MITM은 공격 기법으로 알려져 있지만, Client 환경을 제어할 수 있는 운영 주체가 보안과 관측을 위해서 이용하는 경우가 많다.

* **기업 보안 장비** : 기업 네트워크의 Outbound HTTPS Traffic을 복호화하여 Malware 검사, DLP (Data Loss Prevention), 접근 제어를 수행한다. 기업이 관리하는 단말에 기업 CA를 설치하는 방식으로 전제 조건을 충족한다.
* **디버깅 도구** : mitmproxy, Burp Suite, Charles Proxy 같은 도구가 개발 과정에서 HTTPS API Traffic을 열람하고 조작하기 위해서 이용된다.
* **Sandbox Egress 제어** : AI Agent가 생성한 Code를 실행하는 Sandbox 환경에서, Egress Sidecar가 Transparent MITM으로 나가는 요청을 복호화하여 Credential을 주입하거나 요청을 검사한다. 진짜 Credential을 Sandbox 내부에 두지 않고 외부 API 인증을 처리할 수 있어 Prompt Injection에 의한 Secret 유출을 방지한다.

## 6. 참조

* How mitmproxy works : [https://docs.mitmproxy.org/stable/concepts-howmitmproxyworks/](https://docs.mitmproxy.org/stable/concepts-howmitmproxyworks/)
* mitmproxy Transparent Proxy Mode : [https://docs.mitmproxy.org/stable/concepts-modes/#transparent-proxy](https://docs.mitmproxy.org/stable/concepts-modes/#transparent-proxy)
* The Transport Layer Security (TLS) Protocol Version 1.3 : [https://www.rfc-editor.org/rfc/rfc8446](https://www.rfc-editor.org/rfc/rfc8446)
* Encrypted Client Hello - Cloudflare Blog : [https://blog.cloudflare.com/encrypted-client-hello/](https://blog.cloudflare.com/encrypted-client-hello/)
