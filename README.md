<p align="center">
  <img src="docs/assets/banner.svg" alt="resilient-multiarea-ospf-bfd-vrrp banner" width="100%">
</p>

<p align="center">
  <a href="https://github.com/angelol2003l-glitch/resilient-multiarea-ospf-bfd-vrrp/actions/workflows/validate.yml">
    <img src="https://github.com/angelol2003l-glitch/resilient-multiarea-ospf-bfd-vrrp/actions/workflows/validate.yml/badge.svg" alt="Validate Lab Configs">
  </a>
  <img src="https://img.shields.io/badge/FRRouting-10.2.6-22c55e?style=for-the-badge" alt="FRRouting 10.2.6">
  <img src="https://img.shields.io/badge/GNS3-2.2.61-2563eb?style=for-the-badge" alt="GNS3 2.2.61">
  <img src="https://img.shields.io/badge/Prometheus-2.45.3-e6522c?style=for-the-badge&logo=prometheus&logoColor=white" alt="Prometheus">
  <img src="https://img.shields.io/badge/Grafana-13.4.1-f46800?style=for-the-badge&logo=grafana&logoColor=white" alt="Grafana">
  <img src="https://img.shields.io/badge/License-MIT-64748b?style=for-the-badge" alt="MIT License">
</p>

Laboratorio de red empresarial en GNS3 con 8 routers FRRouting 10.2.6 organizados en OSPF multi-área (`Area 0` backbone con autenticación MD5, ECMP y BFD a 300 ms, más dos áreas `stub` con sumarización y VRRP vía `keepalived`). El monitoreo corre de forma nativa (`systemd`) en una VM Ubuntu 24.04 Server conectada a una red OOB aislada, con pruebas de caos medidas sobre enlaces, nodos core, gateways virtuales y alertas reales.

## Resultados de pruebas de caos

Se midió el impacto de cuatro fallas controladas con `iptables DROP` (simulando cortes de fibra sin caída física de interfaz) y detención directa de `keepalived`.

| Escenario | Mecanismo probado | Tasa | Perdidos | Resultado medido |
| :--- | :--- | :---: | :---: | :--- |
| Corte `R1-R2` sin BFD | OSPF Dead Timer (`40 s`) | 1 pps | 32 / 60 (53.0%) | Corte de ~32 s (`seq=6..37`) |
| Corte `R1-R2` con BFD | BFD `100 ms x 3` | 1 pps | 0 / 25 (0.0%) | Convergencia menor a 1 s |
| Corte `R1-R2` con BFD (zoom) | BFD `100 ms x 3` | 10 pps | 3 / 80 (3.75%) | Corte de ~300 ms (`icmp_seq=21..23`) |
| Aislamiento de Core/ABR (`R2`) | OSPF Multi-Área + ECMP + BFD | 1 pps | 0 / 25 (0.0%) | Desvío automático por `R4` (RTT medio 3.04 ms) |
| Caída de Master VRRP (`EDGE-W1`) | `keepalived` (`unicast_peer`) | 1 pps | 0 / 25 (0.0%) | `EDGE-W2` tomó `172.16.10.1` y hubo *preempt* al volver |
| Ciclo de alertas en vivo | Prometheus + Alertmanager | `for: 4s` | n/a | `[]` -> `OSPFNeighborLost` (`R1`, `R2`) -> `[]` |

<p align="center">
  <img src="docs/assets/failover-bfd.gif" alt="Comparativa de failover OSPF puro frente a OSPF con BFD" width="95%">
</p>

El desglose de cada corrida y los enlaces a los logs crudos están en [docs/chaos-testing.md](docs/chaos-testing.md).

## Capturas del laboratorio

<table>
  <tr>
    <td colspan="2" align="center">
      <b>Grafana (dashboard en vivo con caída y recuperación de R1-R2)</b><br><br>
      <img src="docs/assets/grafana-dashboard.png" alt="Dashboard de Grafana FRR Multi-Area Fabric" width="100%">
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>Prometheus targets (18/18 UP)</b><br><br>
      <img src="docs/assets/prometheus-targets.png" alt="Prometheus targets 18/18 UP" width="100%">
    </td>
    <td width="50%" align="center">
      <b>Alerta OSPFNeighborLost en firing (R1 y R2)</b><br><br>
      <img src="docs/assets/alertmanager-firing.png" alt="Alerta OSPFNeighborLost firing en Prometheus" width="100%">
    </td>
  </tr>
</table>

## Topología

```mermaid
graph TB
    subgraph WEST ["Area 10 (Stub) - Sede Oeste"]
        HW["H-WEST<br/>172.16.10.10/24"] --- SWW["SW-WEST"]
        SWW --- EW1["EDGE-W1 (.2)<br/>MASTER prio 150"]
        SWW --- EW2["EDGE-W2 (.3)<br/>BACKUP prio 100"]
        EW1 --- EW2
    end

    subgraph CORE ["Area 0 (Backbone) - MD5 + ECMP + BFD"]
        R1["R1 (ABR)<br/>10.255.0.1/32"] --- R2["R2 (ABR)<br/>10.255.0.2/32"]
        R2 --- R3["R3 (ABR)<br/>10.255.0.3/32"]
        R3 --- R4["R4 (ABR)<br/>10.255.0.4/32"]
        R4 --- R1
    end

    subgraph EAST ["Area 20 (Stub) - Sede Este"]
        EE1["EDGE-E1 (.2)<br/>MASTER prio 150"] --- EE2["EDGE-E2 (.3)<br/>BACKUP prio 100"]
        EE1 --- SWE["SW-EAST"]
        EE2 --- SWE
        SWE --- HE["H-EAST<br/>172.16.20.10/24"]
    end

    EW1 --- R1
    EW2 --- R4
    R2 --- EE1
    R3 --- EE2

    MON["Ubuntu-Monitor (192.168.100.20)<br/>Prometheus / Blackbox / Alertmanager / Grafana"]
    CORE -. "OOB eth3 (192.168.100.0/24)" .- MON
```

El plan de direccionamiento completo y las seis decisiones de diseño (ADR, incluido el cambio de FRR `vrrpd` a `keepalived` y la agrupación `sum by (router, role)` para evitar falsos positivos en Alertmanager) están en [docs/architecture.md](docs/architecture.md).

## Verificación por CLI

<details>
<summary>Ver salida real de OSPF, BFD, ECMP, MD5, VRRP y traceroute en R1 y H-WEST</summary>

```text
$ vtysh -c 'show ip ospf neighbor'  # R1 (Core ABR Oeste-1)
Neighbor ID     Pri State           Up Time         Dead Time Address         Interface
10.255.0.2        1 Full/-          29.275s           36.333s 10.0.12.2       eth0:10.0.12.1
10.255.0.4        1 Full/-          29.273s           36.634s 10.0.41.1       eth1:10.0.41.2
10.255.10.1       1 Full/-          29.273s           36.756s 10.10.1.2       eth2:10.10.1.1

$ vtysh -c 'show bfd peers brief'  # R1
Session count: 3  (10.0.12.2 up, 10.0.41.1 up, 10.10.1.2 up)

$ vtysh -c 'show ip route ospf'  # extracto ECMP y sumarizacion
O>* 10.20.0.0/16 [110/40] via 10.0.12.2, eth0, weight 1
O>* 10.255.0.3/32 [110/20] via 10.0.12.2, eth0, weight 1
  *                        via 10.0.41.1, eth1, weight 1
O>* 172.16.20.0/24 [110/30] via 10.0.12.2, eth0, weight 1

$ traceroute -n 172.16.20.10  # H-WEST -> H-EAST (0% perdida, avg 1.90 ms)
 1  172.16.10.2  0.006 ms
 2  10.10.1.1    0.730 ms
 3  10.0.12.2    0.420 ms
 4  10.20.1.2    0.533 ms
 5  172.16.20.10 1.563 ms
```

Salida completa sin recortar en [evidence/cli-verification.txt](evidence/cli-verification.txt).
</details>

<details>
<summary>Reproducir y validar este repositorio localmente</summary>

1. Construir la imagen Docker de los routers en la GNS3 VM:
   ```bash
   docker build -t frr-lab:latest docker/frr-lab/
   ```
2. Importar la plantilla en GNS3 con 4 adaptadores (`eth0` a `eth3`) y comando `/usr/local/bin/start-frr-lab.sh`.
3. Aplicar las configuraciones de [configs/frr](configs/frr) y [configs/keepalived](configs/keepalived) en los ocho nodos, más [configs/monitoring](configs/monitoring) en la VM Ubuntu 24.04 de monitoreo.
4. Ejecutar la validación estática de este repositorio (la misma que corre en GitHub Actions):
   ```bash
   python scripts/validate_configs.py --strict
   ```
5. Regenerar el GIF comparativo desde los logs medidos:
   ```bash
   python scripts/generate_failover_gif.py
   ```
</details>

## Estructura del repositorio

```text
resilient-multiarea-ospf-bfd-vrrp/
├── .github/workflows/validate.yml    # CI en GitHub Actions (YAML, JSON, FRR, keepalived, Python)
├── configs/
│   ├── frr/                          # Running-configs limpias de R1-R4 y EDGE-W1/W2/E1/E2
│   ├── keepalived/                   # Configs VRRP unicast de los 4 routers de borde
│   └── monitoring/                   # prometheus.yml, alerts.yml y dashboard Grafana JSON
├── docker/frr-lab/                   # Dockerfile (FRR 10.2.6 + frr_exporter + OpenSSH + keepalived)
├── docs/
│   ├── architecture.md               # Plan de IPs y decisiones técnicas (ADR)
│   ├── chaos-testing.md              # Metodología y resultados de los 4 escenarios
│   └── assets/                       # Banner SVG, GIF animado y capturas reales
├── evidence/                         # Logs crudos de ping, caos, Alertmanager y CLI
├── scripts/
│   ├── generate_failover_gif.py      # Genera docs/assets/failover-bfd.gif desde evidence/
│   └── validate_configs.py           # Validador usado en CI
└── LICENSE                           # Licencia MIT
```

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
