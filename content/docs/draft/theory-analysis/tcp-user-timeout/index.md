---
title: TCP User Timeout
draft: true
---

## 1. TCP User Timeout

**TCP User Timeout**은 전송한 Data가 상대방의 ACK를 받지 못한 상태로 머무를 수 있는 최대 시간을 제한하여, 응답이 없는 TCP Connection을 빠르게 종료하는 기법이다. RFC 5482에서 정의된 개념이며, Linux에서는 2.6.37 버전부터 `TCP_USER_TIMEOUT` Socket Option으로 밀리초 단위의 제한 시간을 설정할 수 있다. 제한 시간을 초과하면 Kernel은 Connection을 종료하고, 이후 App은 Socket 호출에서 `ETIMEDOUT` 오류를 받는다.

### 1.1. Retransmission 기반 장애 감지

TCP는 전송한 Data가 ACK되지 않으면 RTO (Retransmission Timeout) 간격으로 재전송을 반복하며, RTO는 재전송마다 2배씩 증가하여 최대 120초까지 커진다. Linux는 `/proc/sys/net/ipv4/tcp_retries2` 값의 횟수만큼 재전송을 시도한 후에야 Connection을 종료하는데, 기본값인 15회를 기준으로 약 924초가 소요된다.

재전송 횟수 기반의 장애 감지는 상대방의 장애나 네트워크 단절을 App이 15분 넘게 인지하지 못하는 문제를 만든다. `send()`는 Data를 Socket Buffer에 넣는 것만으로 성공을 반환하기 때문에, App이 Response Timeout 같은 자체 Timeout을 관리하지 않으면 전송이 실제로 전달되지 않고 있다는 사실을 알 수 없다.

### 1.2. TCP User Timeout 동작

`TCP_USER_TIMEOUT`을 설정하면 Kernel은 재전송 횟수 대신 경과 시간으로 Connection 종료를 판단한다. 재전송 Timer가 만료될 때마다 ACK되지 않은 Data가 처음 전송된 시점부터의 경과 시간을 확인하고, 제한 시간을 초과했으면 재전송을 멈추고 Connection을 종료한다. 판단이 재전송 Timer 만료 시점에 이루어지기 때문에, 실제 종료 시점은 설정값보다 조금 늦을 수 있다. 값을 `0`으로 설정하면 기본 동작인 `tcp_retries2` 기반 판단으로 돌아간다.

`TCP_USER_TIMEOUT`은 ESTABLISHED를 포함한 Synchronized 상태에서만 동작한다. SYN-SENT 상태에는 적용되지 않기 때문에 `connect()`의 연결 수립 Timeout은 줄여주지 못하며, 연결 수립의 Timeout은 `/proc/sys/net/ipv4/tcp_syn_retries` 설정이나 App의 Non-blocking `connect()`로 관리해야 한다.

RFC 5482는 설정한 User Timeout 값을 TCP Option으로 상대방에게 광고하는 UTO Option도 함께 정의하지만, Linux는 UTO Option의 광고와 수신을 구현하지 않는다. 따라서 `TCP_USER_TIMEOUT`은 설정한 쪽의 종료 판단에만 이용되며, 양쪽 모두 빠른 감지가 필요하면 양쪽 모두 설정해야 한다.

```c {caption="[File 1] TCP_USER_TIMEOUT 설정 예제", linenos=table}
unsigned int timeout = 10000; // 10 seconds in milliseconds
setsockopt(fd, IPPROTO_TCP, TCP_USER_TIMEOUT, &timeout, sizeof(timeout));
```

[File 1]은 Socket에 10초의 User Timeout을 설정하는 예제를 나타내고 있다. 설정 이후 전송한 Data가 10초 동안 ACK되지 않으면 Kernel은 해당 Connection을 종료한다.

### 1.3. TCP Keepalive와의 관계

TCP User Timeout은 TCP Keepalive와 감지하는 장애의 범위가 다르다.

* **TCP Keepalive** : 주고받는 Data가 없는 Idle 상태의 Connection이 유효한지 Probe Packet을 주기적으로 전송하여 확인한다. 전송 중인 Data가 없을 때 동작한다.
* **TCP User Timeout** : 전송한 Data가 ACK되지 않는 상태의 지속 시간을 제한한다. 전송 중인 Data가 있을 때 동작한다.

두 Option을 함께 설정하면 Keepalive의 실패 판단도 User Timeout이 재정의한다. Probe Packet의 최대 전송 횟수인 `/proc/sys/net/ipv4/tcp_keepalive_probes` 값과 무관하게, Probe Packet이 응답받지 못한 시간이 User Timeout을 초과하면 Connection이 종료된다.

TCP User Timeout은 전송한 Data가 없으면 판단할 계기 자체가 없기 때문에, 단독으로는 Idle Connection의 장애를 감지할 수 없다. 따라서 Idle 상태와 전송 중 상태의 장애를 모두 빠르게 감지하려면 TCP Keepalive와 TCP User Timeout을 함께 설정해야 한다.

### 1.4. 이용 사례

* **gRPC** : Keepalive를 활성화하면 Keepalive Timeout 값으로 `TCP_USER_TIMEOUT`을 함께 설정하여, Idle 상태뿐만 아니라 전송 중인 상태의 장애도 같은 시간 안에 감지한다.
* **HAProxy** : `tcp-ut` 옵션으로 Frontend와 Backend Socket에 `TCP_USER_TIMEOUT`을 설정할 수 있다.

제한 시간을 너무 짧게 설정하면 일시적인 네트워크 혼잡이나 상대방의 짧은 지연에도 정상 Connection이 종료될 수 있다. 최소한 RTT와 몇 번의 재전송을 수용할 수 있는 값으로 설정해야 하며, App의 요청 처리 시간 상한과 함께 고려하는 것이 안전하다.

## 2. 참조

* TCP man page : [https://man7.org/linux/man-pages/man7/tcp.7.html](https://man7.org/linux/man-pages/man7/tcp.7.html)
* RFC 5482 TCP User Timeout Option : [https://datatracker.ietf.org/doc/html/rfc5482](https://datatracker.ietf.org/doc/html/rfc5482)
* Linux ip-sysctl 문서 : [https://www.kernel.org/doc/Documentation/networking/ip-sysctl.txt](https://www.kernel.org/doc/Documentation/networking/ip-sysctl.txt)
* When TCP sockets refuse to die : [https://blog.cloudflare.com/when-tcp-sockets-refuse-to-die/](https://blog.cloudflare.com/when-tcp-sockets-refuse-to-die/)
* gRPC Keepalive 가이드 : [https://grpc.io/docs/guides/keepalive/](https://grpc.io/docs/guides/keepalive/)
