# Arquitectura y decisiones de diseño

Este documento describe la segmentación OSPF, el esquema de direccionamiento y las decisiones técnicas tomadas al construir la topología de 8 routers FRR en GNS3.

## Diagrama lógico

```mermaid
graph TB
    subgraph WEST ["Area 10 (Stub) - Sede Oeste"]
        HW["H-WEST (Alpine)<br/>172.16.10.10/24<br/>GW VIP: 172.16.10.1"] --- SWW["SW-WEST"]
        SWW --- EW1["EDGE-W1 (.2)<br/>VRRP MASTER (prio 150)"]
        SWW --- EW2["EDGE-W2 (.3)<br/>VRRP BACKUP (prio 100)"]
        EW1 -- "10.10.12.0/30" --- EW2
    end

    subgraph CORE ["Area 0 (Backbone) - MD5 + ECMP + BFD"]
        R1["R1 (ABR-W1)<br/>10.255.0.1/32"] -- "10.0.12.0/30" --- R2["R2 (ABR-E1)<br/>10.255.0.2/32"]
        R2 -- "10.0.23.0/30" --- R3["R3 (ABR-E2)<br/>10.255.0.3/32"]
        R3 -- "10.0.34.0/30" --- R4["R4 (ABR-W2)<br/>10.255.0.4/32"]
        R4 -- "10.0.41.0/30" --- R1
    end

    subgraph EAST ["Area 20 (Stub) - Sede Este"]
        EE1["EDGE-E1 (.2)<br/>VRRP MASTER (prio 150)"] -- "10.20.12.0/30" --- EE2["EDGE-E2 (.3)<br/>VRRP BACKUP (prio 100)"]
        EE1 --- SWE["SW-EAST"]
        EE2 --- SWE
        SWE --- HE["H-EAST (Alpine)<br/>172.16.20.10/24<br/>GW VIP: 172.16.20.1"]
    end

    EW1 -- "10.10.1.0/30" --- R1
    EW2 -- "10.10.2.0/30" --- R4
    R2 -- "10.20.1.0/30" --- EE1
    R3 -- "10.20.2.0/30" --- EE2

    subgraph OOB ["Red de gestion OOB (192.168.100.0/24)"]
        MON["Ubuntu-Monitor (Ubuntu 24.04)<br/>192.168.100.20<br/>Prometheus :9090 / Blackbox :9115<br/>Alertmanager :9093 / Grafana :3000"]
    end
```

## Plan de direccionamiento

| Nodo | Rol | Area OSPF | Loopback | Gestion OOB (`eth3`) | LAN / VIP VRRP (`eth2`) |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `R1` | Core / ABR Oeste-1 | `0`, `10` | `10.255.0.1/32` | `192.168.100.11/24` | `10.10.1.1/30` (uplink) |
| `R2` | Core / ABR Este-1 | `0`, `20` | `10.255.0.2/32` | `192.168.100.12/24` | `10.20.1.1/30` (uplink) |
| `R3` | Core / ABR Este-2 | `0`, `20` | `10.255.0.3/32` | `192.168.100.13/24` | `10.20.2.1/30` (uplink) |
| `R4` | Core / ABR Oeste-2 | `0`, `10` | `10.255.0.4/32` | `192.168.100.14/24` | `10.10.2.1/30` (uplink) |
| `EDGE-W1` | Edge Oeste (Master) | `10` | `10.255.10.1/32` | `192.168.100.15/24` | `172.16.10.2/24`, VIP `172.16.10.1/24` |
| `EDGE-W2` | Edge Oeste (Backup) | `10` | `10.255.10.2/32` | `192.168.100.16/24` | `172.16.10.3/24`, VIP `172.16.10.1/24` |
| `EDGE-E1` | Edge Este (Master) | `20` | `10.255.20.1/32` | `192.168.100.17/24` | `172.16.20.2/24`, VIP `172.16.20.1/24` |
| `EDGE-E2` | Edge Este (Backup) | `20` | `10.255.20.2/32` | `192.168.100.18/24` | `172.16.20.3/24`, VIP `172.16.20.1/24` |
| `H-WEST` | Host extremo Oeste | n/a | n/a | n/a | `172.16.10.10/24` (GW `172.16.10.1`) |
| `H-EAST` | Host extremo Este | n/a | n/a | n/a | `172.16.20.10/24` (GW `172.16.20.1`) |
| `Ubuntu-Monitor` | Monitoreo nativo | n/a | n/a | `192.168.100.20/24` | n/a |

Enlaces punto a punto del core (`Area 0`, costo 10, `point-to-point`, MD5): `R1-R2` (`10.0.12.0/30`), `R2-R3` (`10.0.23.0/30`), `R3-R4` (`10.0.34.0/30`) y `R4-R1` (`10.0.41.0/30`). Enlaces entre bordes: `EDGE-W1-EDGE-W2` (`10.10.12.0/30`) y `EDGE-E1-EDGE-E2` (`10.20.12.0/30`).

## Decisiones técnicas (ADR)

### ADR 01: OSPF multi-área con áreas stub y sumarización en ABR
Las sedes Oeste (`Area 10`) y Este (`Area 20`) se configuraron como áreas `stub` para bloquear LSA tipo 4 y 5 en los routers de borde. En los cuatro ABR (`R1` a `R4`) se aplicó `area range` sobre `10.10.0.0/16`, `172.16.10.0/24`, `10.20.0.0/16` y `172.16.20.0/24`. Si cae un enlace en una sede, el backbone recibe menos ruido LSA y las tablas de los otros extremos se mantienen cortas.

### ADR 02: Autenticación MD5 en Area 0
Todos los enlaces del backbone usan `area 0 authentication message-digest` con clave compartida (`NetOps2026`). Un router nuevo sin la clave no puede formar adyacencia en Area 0 ni inyectar prefijos en el anillo central.

### ADR 03: ECMP y BFD con perfil `fast-ring`
Al dejar el costo OSPF por defecto (10) en los cuatro enlaces del core, `R1` instala dos rutas equivalentes hacia `10.255.0.3/32` (`R3`) por `R2` y `R4`. Sobre esa base, BFD (`transmit-interval 100`, `receive-interval 100`, `detect-multiplier 3`) detecta caídas silenciosas en ~300 ms, frente a los 40 s del *Dead Timer* estándar de OSPF.

### ADR 04: `keepalived` con `unicast_peer` para VRRP
La primera prueba usó `vrrpd` nativo de FRR 10.2.6 sobre interfaces `macvlan` (`vrrp4-10-1`, `vrrp4-20-1`). Dentro de contenedores Docker en la GNS3 VM, el demonio dejó las instancias en estado `Initialize` sin detectar la IP primaria de `eth2` (deshabilitar `addrgenmode random` tampoco resolvió el bloqueo). Se cambió a `keepalived 2.3.1` usando `unicast_peer`, lo que funcionó en la primera prueba con elección `MASTER`/`BACKUP`, failover y *preempt* sin depender de multicast en los switches virtuales.

### ADR 05: Red OOB separada y VM Ubuntu 24.04 dedicada al monitoreo
Las interfaces `eth3` quedaron fuera de OSPF en `192.168.100.0/24` (a través de `Switch1` y `SW-OOB-2`). Así Prometheus y Blackbox mantienen telemetría de los ocho routers aunque se corte el anillo de datos. Prometheus, Blackbox Exporter, Alertmanager y Grafana corren como servicios `systemd` en `Ubuntu-Monitor` (QEMU/KVM, 1.5 GB RAM, 2 vCPUs) con almacenamiento persistente en disco, en lugar de contenedores Docker efímeros.

### ADR 06: Corrección de `OSPFNeighborLost` por interfaz
La métrica `frr_ospf_neighbors` de `frr_exporter` viene desglosada por interfaz (por ejemplo `lo` reporta `0` y cada enlace `/30` reporta `1`). La primera versión de la regla comparaba directamente contra `3` o `2` y disparó falsos positivos en las interfaces loopback. Al agrupar con `sum by (router, role) (frr_ospf_neighbors{job="frr-fabric", ...})`, la alerta queda en silencio en estado sano y se dispara únicamente cuando un router pierde un vecino real.
