---
name: gpu-device-workloads
description: Use when local GPU, CUDA, Isaac Sim, or graphics rendering is required and sandbox device isolation prevents the workload.
---

# GPU Device Workloads

Use the host GPU for authorized local compute and simulation workloads when the sandbox cannot access the required device.

## Workflow

- First confirm the task actually needs a host GPU, CUDA, Isaac Sim, or graphics rendering. Keep ordinary source edits and CPU-only checks in the sandbox.
- For an NVIDIA device, check `nvidia-smi` inside the sandbox; if it fails, repeat it through the supported elevated execution path to distinguish sandbox isolation from host failure. For this host, a successful check on 2026-11-20 reported an NVIDIA GeForce RTX 5070 Laptop GPU with driver 580.178.04. Recheck rather than assuming this state is current.
- When a required device is unavailable in the sandbox, use the execution tool's supported elevated mode (`sandbox_permissions: "require_escalated"`) with a concise justification describing the exact local GPU/simulation operation. The user has granted standing authorization for these GPU-related workloads; do not ask for that authorization again.
- Respect the tool's approval reviewer and environment policy. If elevated access is denied, report the actual rejection and reason, then continue only with safe work that does not need the device. Never claim that GPU access or a simulation run succeeded unless command output confirms it. Do not bypass a rejection by changing execution tools or disabling the sandbox.
- Keep the elevated operation limited to the task's GPU, CUDA, rendering, or Isaac Sim needs. This authorization does not extend to unrelated host access, network access, or external side effects.
- For Isaac Sim measurement campaigns, reuse one suitable long-lived process across cases to avoid repeated startup and shutdown overhead. If no safe resident session exists, start one isolated process and keep it alive for the campaign. Do not stop an existing user session just to simplify testing. Use the application's supported scripting or REPL interface when available.
- Record the command, process/session identity, application version, and measured outputs needed to distinguish observed device availability from actual simulation correctness and performance.
