#!/usr/bin/env bash
set -u
printf 'Kernel: '; uname -r
printf 'Operating system: '; . /etc/os-release; printf '%s\n' "$PRETTY_NAME"
printf '\nTool availability:\n'
for cmd in docker containerd kubeadm kubelet kubectl helm; do command -v "$cmd" || true; done
printf '\nSwap:\n'; swapon --show
printf '\nSCTP module:\n'; lsmod | awk '$1 == "sctp" {print}'
printf '\nHost network:\n'; ip -brief address; ip route show
printf '\nDocker networks:\n'; docker network ls
printf '\nNon-interactive sudo: '; if sudo -n true 2>/dev/null; then echo available; else echo unavailable; fi
printf '\nThis inspection makes no changes. Review CIDRs, cgroups, firewall and other workloads before installation.\n'
