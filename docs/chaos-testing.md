# Pruebas de caos y validación

Las pruebas se corrieron sobre el laboratorio vivo en GNS3 (`proto12`, 8 routers FRR 10.2.6, `keepalived` 2.3.1 y `Ubuntu-Monitor` con Prometheus 2.45.3, Blackbox 0.24.0 y Alertmanager 0.26.0). Para simular cortes de fibra reales sin que el kernel Linux detecte caída física de portadora, se usó `iptables -I ... -j DROP` en la interfaz afectada.

## Resumen de resultados

| Escenario | Falla inyectada | Tasa / ventana | Enviados | Recibidos | Perdidos | Pérdida | Resultado medido |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 1a. Sin BFD | Drop en `R2 eth0` | 1 pps / 60 s | 60 | 28 | 32 | 53.0% | Corte de ~32 s (`seq=6..37`) por OSPF Dead Timer |
| 1b. Con BFD | Drop en `R2 eth0` | 1 pps / 25 s | 25 | 25 | 0 | 0.0% | Failover menor a 1 s |
| 1c. Con BFD (zoom) | Drop en `R2 eth0` | 10 pps / 8 s | 80 | 77 | 3 | 3.75% | Corte exacto de ~300 ms (`icmp_seq=21..23`) |
| 2. Caída de Core/ABR | Drop en `R2 eth0`, `eth1`, `eth2` | 1 pps / 25 s | 25 | 25 | 0 | 0.0% | `R1` desvió a `10.0.41.1` (`eth1`, métrica 40), RTT medio 3.04 ms |
| 3. Caída de VRRP Master | `killall keepalived` y `eth2 down` en `EDGE-W1` | 1 pps / 25 s | 25 | 25 | 0 | 0.0% | `EDGE-W2` tomó `172.16.10.1/24` y `EDGE-W1` recuperó la VIP al volver |
| 4. Alertmanager | Drop en `R2 eth0` por 12 s y restauración | `for: 4s`, scrape `2s` | n/a | n/a | n/a | n/a | `[]` inicial, `firing` en `R1` y `R2`, `[]` al restaurar |

## Comparativa visual (Escenario 1)

![Failover OSPF sin BFD contra OSPF con BFD](assets/failover-bfd.gif)

## Evidencias y logs

### Escenario 1: OSPF puro contra OSPF + BFD
La prueba base (1 pps durante 60 s) dejó sin respuesta los paquetes `seq=6` hasta `seq=37` mientras `R1` esperaba que expirara el *Dead Timer* de 40 s. Con el perfil BFD `fast-ring` (`100 ms` TX/RX, multiplicador `3`), la misma prueba a 1 pps no perdió paquetes. En la corrida a 10 pps (`ping -i 0.1`) solo se perdieron `icmp_seq=21`, `22` y `23`, lo que confirma una detección cercana a 300 ms.

Archivos: [ping_no_bfd.log](../evidence/ping_no_bfd.log), [ping_with_bfd.log](../evidence/ping_with_bfd.log), [ping_with_bfd_10pps.log](../evidence/ping_with_bfd_10pps.log).

### Escenario 2: Aislamiento de un router ABR (`R2`)
Con `eth0`, `eth1` y `eth2` bloqueados simultáneamente en `R2`, el tráfico entre `H-WEST` (`172.16.10.10`) y `H-EAST` (`172.16.20.10`) no registró pérdida a 1 pps. `R1` actualizó su tabla hacia `172.16.20.0/24` por `10.0.41.1` (`eth1`, hacia `R4`, métrica 40).

Archivos: [chaos2_core_abr_failure.log](../evidence/chaos2_core_abr_failure.log), [chaos2_route_during.txt](../evidence/chaos2_route_during.txt).

### Escenario 3: Failover de gateway VRRP (`EDGE-W1` hacia `EDGE-W2`)
Al detener `keepalived` y bajar `eth2` en `EDGE-W1`, `EDGE-W2` asumió la dirección virtual `172.16.10.1/24` como IP secundaria en `eth2`. Cuando `EDGE-W1` volvió a arrancar con prioridad 150, recuperó la VIP por *preempt*.

Archivos: [chaos3_vrrp_failover.log](../evidence/chaos3_vrrp_failover.log), [chaos3_vip_during.txt](../evidence/chaos3_vip_during.txt).

### Escenario 4: Ciclo de alertas en Prometheus y Alertmanager
En operación normal `/api/v1/alerts` devuelve `{"alerts":[]}`. Al cortar `R1-R2` durante 12 s se dispararon exactamente dos alertas críticas `OSPFNeighborLost` (`R1` y `R2`, ambas reportando 2 vecinos en lugar de 3). Catorce segundos después de restaurar el enlace, la lista volvió a estar vacía.

Archivos: [alerts-firing.json](../evidence/alerts-firing.json), [alerts-resolved.json](../evidence/alerts-resolved.json).
