---
title: TCP Challenge ACK
draft: true
---

## 1. TCP Challenge ACK

**TCP Challenge ACK**는 의심스러운 RST, SYN, ACK Segment를 수신했을 때 Segment를 바로 처리하지 않고, 현재 Connection이 기대하는 Sequence Number 정보를 담은 ACK를 상대방에게 전송하여 정당한 상대방인지 확인하는 기법이다. RFC 5961에서 Blind In-Window 공격의 완화책으로 정의되었으며, Challenge ACK를 받은 정당한 상대방은 올바른 Sequence Number로 Segment를 다시 전송할 수 있지만, Connection의 상태를 모르는 공격자는 올바른 Segment를 만들 수 없다.

### 1.1. Blind In-Window 공격

Connection의 경로 밖에 있는 공격자도 Source IP를 위조하면 임의의 Segment를 Connection에 주입할 수 있다. 주입에 성공하려면 Connection의 IP와 Port 4-tuple, 그리고 수신자가 수락할 Sequence Number를 추측해야 하는데, 이렇게 Connection의 상태를 보지 못한 채 추측으로 수행하는 공격을 **Blind 공격**이라고 한다.

RFC 793의 수락 규칙은 Segment의 Sequence Number가 수신 Window 안에 있기만 하면 유효한 것으로 처리한다. 수신 Window의 크기는 수십 KB에서 수 MB에 이르기 때문에, 공격자는 전체 Sequence Number 공간을 추측할 필요 없이 Window 크기 단위로만 추측하면 된다. 이 규칙을 악용하여 위조한 RST로 Connection을 강제 종료하는 공격을 **Blind Reset 공격**이라고 하며, 위조한 SYN으로 같은 효과를 내거나 위조한 Data를 Stream에 주입하는 변형도 존재한다.

### 1.2. Challenge ACK 동작

RFC 5961은 ESTABLISHED 상태의 수락 규칙을 Segment 종류별로 다음과 같이 강화한다.

* **RST 수신** : Sequence Number가 기대하는 다음 값 (`RCV.NXT`) 과 정확히 일치하면 즉시 Connection을 종료한다. Window 안이지만 정확히 일치하지 않으면 Challenge ACK를 전송하고 RST를 무시한다. Window 밖이면 그대로 버린다. 정당한 상대방이 보낸 RST라면 Challenge ACK를 받은 후 올바른 Sequence Number로 RST를 다시 전송하여 Connection이 종료된다.
* **SYN 수신** : Sequence Number와 무관하게 Challenge ACK를 전송하고 SYN을 무시하며, Connection을 유지한다. RFC 793이 Window 안의 SYN을 오류로 보고 Connection을 종료하던 동작을 대체한다. 상대방이 재시작하여 보낸 정당한 SYN이라면, 상대방은 자신이 모르는 Connection의 Challenge ACK를 받았기 때문에 올바른 Sequence Number의 RST로 응답하고, 이 RST가 기존 Connection을 종료시킨 후 재전송된 SYN으로 새로운 Connection이 수립된다.
* **ACK 수신** : ACK Number가 허용 범위 (`SND.UNA - MAX.SND.WND` 이상, `SND.NXT` 이하) 를 벗어나면 Challenge ACK를 전송하고 Segment를 무시한다. 위조한 Data를 Stream에 주입하는 Blind Data Injection 공격을 어렵게 만든다.

세 경우 모두 Challenge ACK는 공격자에게는 응답 없는 벽이 되고, 정당한 상대방에게는 올바른 Segment를 다시 보낼 근거가 된다. 수신자는 의심스러운 Segment를 조용히 버리는 대신 확인 기회를 제공하기 때문에, 정당한 동작의 호환성을 유지하면서 공격 성공 확률만 낮춘다.

### 1.3. Rate Limit과 CVE-2016-5696

Challenge ACK가 무제한으로 전송되면 공격자가 위조 Segment로 Challenge ACK 전송을 유도하여 증폭 공격에 이용할 수 있기 때문에, Linux는 `/proc/sys/net/ipv4/tcp_challenge_ack_limit` 설정으로 초당 전송량을 제한한다.

그러나 이 제한이 전체 System에서 공유되는 하나의 Counter로 구현된 것이 Side Channel이 되었다. 공격자는 자신의 Connection으로 Challenge ACK를 한도까지 유도한 후, 위조 Segment를 보냈을 때 자신이 받는 Challenge ACK 개수가 줄어드는지 관찰하여 위조 Segment가 유효한 Connection에 도달했는지, 추측한 Sequence Number가 Window 안인지를 알아낼 수 있다. 이 취약점이 **CVE-2016-5696**이며, 경로 밖의 공격자가 임의 Connection을 종료하거나 Data를 주입할 수 있음이 증명되었다. Linux 4.7에서 Counter에 무작위성을 더하고 기본 한도를 상향하는 방식으로 완화되었다.

### 1.4. 실무에서의 관찰

Challenge ACK는 공격 상황이 아니어도 관찰된다. 대표적인 경우는 한쪽만 Connection을 기억하는 Half-Open 상태에서 같은 4-tuple로 새로운 연결을 시도할 때이다. Server가 기존 Connection을 유지한 상태에서 Client가 재시작 후 같은 Source Port로 SYN을 보내면, Server는 SYN-ACK 대신 기존 Connection 기준의 Challenge ACK로 응답한다. Client는 자신의 SYN과 맞지 않는 ACK를 받았기 때문에 RST를 전송하고, Server가 Connection을 제거한 후 Client의 SYN 재전송으로 연결이 수립된다. 이 과정에서 SYN 재전송 대기 시간만큼 연결 수립이 지연되며, Source Port를 재사용하는 NAT 환경이나 Connection 수가 많은 환경에서 발생 확률이 높아진다.

Packet Capture에서는 SYN에 대한 응답이 SYN-ACK가 아닌 일반 ACK로 보이는 형태로 나타나고, Linux에서는 `nstat` 명령어의 `TcpExtTCPChallengeACK`, `TcpExtTCPSYNChallenge` Counter로 전송 횟수를 확인할 수 있다.

## 2. 참조

* RFC 5961 Improving TCP's Robustness to Blind In-Window Attacks : [https://datatracker.ietf.org/doc/html/rfc5961](https://datatracker.ietf.org/doc/html/rfc5961)
* Linux ip-sysctl 문서 : [https://www.kernel.org/doc/Documentation/networking/ip-sysctl.txt](https://www.kernel.org/doc/Documentation/networking/ip-sysctl.txt)
* Off-Path TCP Exploits (USENIX Security 2016) : [https://www.usenix.org/conference/usenixsecurity16/technical-sessions/presentation/cao](https://www.usenix.org/conference/usenixsecurity16/technical-sessions/presentation/cao)
