FROM ghcr.io/tynany/frr_exporter:latest AS exporter

FROM quay.io/frrouting/frr:10.2.6

RUN apk add --no-cache \
    bash \
    curl \
    iproute2 \
    iptables \
    iputils \
    keepalived \
    openssh \
    sudo \
    tcpdump \
    tcptraceroute

COPY --from=exporter /app/frr_exporter /usr/local/bin/frr_exporter

# Habilitar demonios OSPF, BGP, BFD y VRRP en FRR
RUN sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons \
 && sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons \
 && sed -i 's/^bfdd=no/bfdd=yes/' /etc/frr/daemons \
 && sed -i 's/^vrrpd=no/vrrpd=yes/' /etc/frr/daemons

RUN ssh-keygen -A \
 && adduser -D -s /bin/bash netops \
 && echo "netops:netops" | chpasswd \
 && addgroup netops frr \
 && addgroup netops frrvty \
 && echo "netops ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/netops \
 && sed -i 's/^#PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config \
 && sed -i 's/^#PermitRootLogin.*/PermitRootLogin yes/' /etc/ssh/sshd_config

COPY start-frr-lab.sh /usr/local/bin/start-frr-lab.sh
RUN chmod +x /usr/local/bin/start-frr-lab.sh

EXPOSE 22 9342
CMD ["/usr/local/bin/start-frr-lab.sh"]
